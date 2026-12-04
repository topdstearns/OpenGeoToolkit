"""Check the fixture answers with a WGS84 local projection and GEOS distances."""

import argparse
import csv
import hashlib
import math
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from pyproj import CRS, Transformer
from shapely import LineString, STRtree, box, distance, line_interpolate_point, transform

from .generate import FIXTURES, GPX


def read_lines(directory):
    """Read the two GPX encodings present in these trusted test inputs."""
    paths = sorted(directory.glob("*.gpx"))
    lines = {}
    digests = set()
    for path in paths:
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in digests:
            raise ValueError(f"Identical file bytes in the corpus: {path.name}")
        digests.add(digest)
        root = ET.fromstring(data)
        ns = {"g": GPX}
        paths_to_points = ("g:trk/g:trkseg/g:trkpt", "g:rte/g:rtept")
        points = [pt for pattern in paths_to_points for pt in root.findall(pattern, ns)]
        coordinates = [(float(pt.attrib["lon"]), float(pt.attrib["lat"])) for pt in points]
        lines[path.name] = LineString(coordinates)
    return lines


def project(lines):
    """Use one ellipsoidal azimuthal equidistant projection per comparison area."""
    west, south, east, north = zip(*(line.bounds for line in lines))
    lat = (min(south) + max(north)) / 2
    lon = (min(west) + max(east)) / 2
    crs = CRS.from_proj4(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +ellps=WGS84 +units=m")
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    return [transform(line, transformer.transform, interleaved=False) for line in lines]


def coverage(line, other, radius, spacing):
    intervals = math.ceil(line.length / spacing)
    positions = np.linspace(0, line.length, intervals + 1)
    samples = line_interpolate_point(line, positions)
    return float(np.mean(distance(samples, other) <= radius))


def check_cases():
    lines = read_lines(FIXTURES / "routes")
    with (FIXTURES / "cases.csv").open(encoding="utf-8", newline="") as handle:
        cases = list(csv.DictReader(handle))
    referenced = {case[key] for case in cases for key in ("first", "second")}
    if referenced != lines.keys():
        raise ValueError("Fixture filenames and CSV references differ")
    for case in cases:
        first, second = project([lines[case["first"]], lines[case["second"]]])
        radius = float(case["radius_m"])
        minimum = float(case["min_fraction"])
        expected = {"true": True, "false": False}[case["expected_similar"]]
        for spacing in (10, 25, 50):
            ab = coverage(first, second, radius, spacing)
            ba = coverage(second, first, radius, spacing)
            if (min(ab, ba) >= minimum) != expected:
                raise ValueError(
                    f"{case['case']} at {spacing} m: {ab=:.3f}, {ba=:.3f}, expected {expected}"
                )
            if spacing == 25:
                print(f"{case['case']:26} {ab:7.2%} {ba:7.2%}  {case['expected_similar']}")
    print(f"{len(cases)} expected verdicts verified at 10, 25 and 50 m sampling intervals.")


def check_workload(directory):
    inputs = read_lines(directory)
    names = list(inputs)
    if len(names) != 1000:
        raise ValueError(f"Expected 1000 GPX files, found {len(names)}")
    lines = project(list(inputs.values()))
    tree = STRtree(lines)
    pairs = set()
    for i, line in enumerate(lines):
        west, south, east, north = line.bounds
        window = box(west - 25, south - 25, east + 25, north + 25)
        for j in tree.query(window):
            if j <= i:
                continue
            other = lines[j]
            if min(coverage(line, other, 25, 25), coverage(other, line, 25, 25)) < 0.90:
                raise ValueError(f"Unexpected non-matching bounding-box candidate: {names[i]}, {names[j]}")
            pairs.add(frozenset((names[i], names[j])))
    expected = {
        frozenset((f"cell-{i:03d}.gpx", f"cell-{i:03d}-reverse.gpx"))
        for i in range(0, 990, 99)
    }
    if pairs != expected:
        raise ValueError(f"The actual and expected sets differ by {len(pairs ^ expected)} pairs")
    possible = math.comb(len(names), 2)
    print(
        f"{len(names)} files, {possible:,} possible pairs, "
        f"{len(pairs)} bounding-box candidates, all similar."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load-dir", type=Path, help="also validate a generated 1,000-route directory")
    args = parser.parse_args()
    check_cases()
    if args.load_dir:
        check_workload(args.load_dir)


if __name__ == "__main__":
    main()
