"""Check WGS84 coverage bounds against PROJ and independent SciPy distance minimization."""

import argparse
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from pyproj import Geod, Transformer
from scipy.optimize import brentq, minimize_scalar

from benchmarks.rivers.prepare import read_features
from opengeotoolkit.geodesic import _capsule_interval, _certain_chord, geodesic_coverage


GEOD = Geod(ellps="WGS84")


def check_surface_bounds():
    to_xyz = Transformer.from_crs("EPSG:4979", "EPSG:4978", always_xy=True)
    rho = GEOD.a * (1 - GEOD.es)
    count = 0
    for lon, lat in ((0, 0), (179.99, 71), (-179.95, -65), (48, 89.9)):
        a = np.array(to_xyz.transform(lon, lat, 0))
        for bearing in (0, 35, 90, 145, 180):
            for distance in (.1, 25, 1000, 150_000, 6_000_000, 19_000_000, 20_003_000):
                lon2, lat2, _ = GEOD.fwd(lon, lat, bearing, distance)
                azimuth, _, length = GEOD.inv(lon, lat, lon2, lat2)
                b = np.array(to_xyz.transform(lon2, lat2, 0))
                chord = np.linalg.norm(a - b)
                if not _certain_chord(length) - 2e-6 <= chord <= length + 2e-6:
                    raise ValueError("Chord-to-surface distance bound failed")
                for t in (.25, .5, .75):
                    x, y, _ = GEOD.fwd(lon, lat, azimuth, t * length)
                    actual = to_xyz.transform(x, y, 0)
                    deviation = np.linalg.norm(actual - ((1-t) * a + t * b))
                    if deviation > length ** 2 / (8 * rho) + 2e-6:
                        raise ValueError("Geodesic interpolation bound failed")
                count += 1
    return count


def chord(a, b):
    length = np.linalg.norm(b - a)
    return SimpleNamespace(start=tuple(a), end=tuple(b), unit=tuple((b-a) / length),
                           chord_length=length, length=length)


def check_chord_intersections():
    rng = np.random.default_rng(72812)
    hits = 0
    for i in range(240):
        a, b = rng.normal(0, 50, (2, 3))
        c = a + rng.normal(0, 20, 3)
        d = c + (b - a if i % 4 == 0 else rng.normal(0, 70, 3))
        if i % 2:
            shift = np.array([6_000_000., -2_000_000., 3_000_000.])
            a, b, c, d = (p + shift for p in (a, b, c, d))
        radius = rng.uniform(3, 40)
        source, target = chord(a, b), chord(c, d)
        axis = d-c
        def residual(t):
            p = a + t * (b-a)
            nearest = c + np.clip(np.dot(p-c, axis) / np.dot(axis, axis), 0, 1) * axis
            return np.linalg.norm(p-nearest) - radius
        closest = minimize_scalar(residual, bounds=(0, 1), method="bounded").x
        middle = min((0., closest, 1.), key=residual)
        actual = _capsule_interval(source, target, radius)
        if residual(middle) > 0:
            if actual is not None:
                raise ValueError("Unexpected capsule intersection")
            continue
        left = 0.0 if residual(0) <= 0 else brentq(residual, 0, middle)
        right = 1.0 if residual(1) <= 0 else brentq(residual, middle, 1)
        if actual is None or not np.allclose(actual, np.array([left, right])*source.length, rtol=0, atol=1e-6):
            raise ValueError("Clipping disagrees with point-to-segment minimization")
        hits += 1
    if not 40 < hits < 210:
        raise ValueError("The reference failed to cover both hits and misses")
    return hits


def check_crossings():
    half = 65_000
    for lon, lat in ((0, 0), (179.99, 71), (-179.95, -65), (48, 89.9)):
        def point(azimuth, offset):
            return GEOD.fwd(lon, lat, azimuth, offset)[:2]
        directions = (18, 83)
        paths = [[point(az, -half), point(az, half)] for az in directions]
        report = geodesic_coverage([paths[0]], [paths[1]], radius_m=25)
        for source, target, name in ((18, 83, "first"), (83, 18, "second")):
            def residual(offset):
                x, y = point(source, offset)
                def distance(t):
                    return GEOD.inv(x, y, *point(target, t))[2]
                return minimize_scalar(distance, bounds=(-half, half), method="bounded",
                                       options={"xatol": 1e-6}).fun - 25
            start = half + brentq(residual, -100, 0)
            end = half + brentq(residual, 0, 100)
            low, high = report[name]["lower"], report[name]["upper"]
            if not (high["gaps"][0]["end_m"] <= start <= low["gaps"][0]["end_m"]
                    and low["gaps"][1]["start_m"] <= end <= high["gaps"][1]["start_m"]
                    and low["covered_m"] <= end-start <= high["covered_m"]):
                raise ValueError("Ellipsoidal crossing falls outside the reported bounds")


def check_danube(source_dir):
    layers = []
    for scale in ("50m", "10m"):
        parts = []
        for feature in read_features(scale, source_dir):
            props = feature["properties"]
            if props.get("name_en") == "Danube" and props.get("featurecla") == "River":
                geom = feature["geometry"]
                parts.extend([geom["coordinates"]] if geom["type"] == "LineString" else geom["coordinates"])
        if not parts:
            raise ValueError("No Danube river geometry in the pinned source")
        layers.append(parts)
    report = geodesic_coverage(*layers, radius_m=1000, min_fraction=.9)
    recorded = {"50m": (.506133, .506210), "10m": (.470054, .470128)}
    for name, scale, parts in zip(("first", "second"), ("50m", "10m"), layers):
        row = report[name]
        true_length = math.fsum(GEOD.line_length(*zip(*part)) for part in parts)
        if abs(row["length_m"] - true_length) > 1e-4:
            raise ValueError("Reported Danube length disagrees with PROJ")
        actual = row["lower"]["fraction"], row["upper"]["fraction"]
        if any(abs(x - y) > .0000005 for x, y in zip(actual, recorded[scale])):
            raise ValueError("Danube coverage bounds differ from the published figures")
        print(f"{scale} Danube: {true_length / 1000:.3f} km, "
              f"{row['lower']['fraction']:.4%} to {row['upper']['fraction']:.4%} within 1 km")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--danube", action="store_true", help="compare the pinned Natural Earth river layers")
    parser.add_argument("--source-dir", type=Path, help="directory with the two original Natural Earth GeoJSON files")
    args = parser.parse_args()
    pairs = check_surface_bounds()
    hits = check_chord_intersections()
    check_crossings()
    print(f"{pairs} surface pairs, 240 chord intersections ({hits} hits), and 8 ellipsoidal crossing directions passed.")
    if args.danube:
        check_danube(args.source_dir)


if __name__ == "__main__":
    main()
