"""Bound two-way coverage of piecewise shortest geodesics on the WGS84 ellipsoid."""

import math
from dataclasses import dataclass
from itertools import pairwise

from .coverage import _candidates, _clip_band, _summarize, _validate_settings
from .geographic import _E2, _F, _WGS84_A, _ecef, _normal, _position


_B = _WGS84_A * (1 - _F)
_MIN_CURVATURE_RADIUS = _WGS84_A * (1 - _E2)
_PADDING_M = 0.000002
_MAX_ADDED_POINTS = 250_000


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _minus(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


@dataclass(slots=True)
class _Chord:
    start: tuple
    end: tuple
    unit: tuple
    chord_length: float
    length: float          # distance along the ellipsoid
    error: float
    bounds: tuple
    part: int
    offset: float          # ellipsoidal distance from the start of this part


def _chords(parts, geod, chord_error):
    chords = []
    added = 0
    max_step = math.sqrt(8 * _MIN_CURVATURE_RADIUS) * math.sqrt(chord_error)
    for part_number, part in enumerate(parts, 1):
        offset = 0.0
        positions = (_position(lon, lat) for lon, lat in part)
        for (lon1, lat1), (lon2, lat2) in pairwise(positions):
            line = geod.InverseLine(lat1, lon1, lat2, lon2)
            if line.s13 == 0:
                continue
            if line.s13 / max_step > _MAX_ADDED_POINTS - added + 1:
                raise ValueError("The requested precision would add over 250,000 vertices to one input. "
                                 "Increase the chord error or split the route.")
            count = max(1, math.ceil(line.s13 / max_step))
            added += count - 1
            step = line.s13 / count
            error = step * step / (8 * _MIN_CURVATURE_RADIUS)
            start = _ecef(_normal(lon1, lat1))
            for index in range(1, count + 1):
                if index == count:
                    end = _ecef(_normal(lon2, lat2))
                else:
                    point = line.Position(index * step, geod.LATITUDE | geod.LONGITUDE)
                    end = _ecef(_normal(point["lon2"], point["lat2"]))
                delta = _minus(end, start)
                size = math.hypot(*delta)
                if size == 0:
                    raise ValueError("A nonzero leg is below Earth-centred coordinate precision")
                unit = tuple(d / size for d in delta)
                bounds = tuple((min(a, b), max(a, b)) for a, b in zip(start, end))
                chords.append(_Chord(start, end, unit, size, step, error, bounds, part_number, offset))
                start = end
                offset += step
    if not chords:
        raise ValueError("Each input needs at least one line of nonzero length")
    return chords


def _capsule_interval(source, target, radius):
    """Intersect an Earth-centred chord with another chord's solid capsule."""
    u, v = source.unit, target.unit
    delta = _minus(source.start, target.start)
    bounds = (0.0, source.chord_length)
    tube = _clip_band(bounds, _dot(delta, v), _dot(u, v), 0.0, target.chord_length)
    if tube is not None:
        # Distance from the target axis equals |(delta + t*u) cross v|.
        base, slope = _cross(delta, v), _cross(u, v)
        speed = math.hypot(*slope)
        if speed == 0.0:
            if math.hypot(*base) > radius:
                tube = None
        else:
            direction = tuple(x / speed for x in slope)
            minimum = math.hypot(*_cross(base, direction))
            if minimum > radius:
                tube = None
            else:
                half = math.sqrt((radius - minimum) * (radius + minimum))
                tube = _clip_band(tube, _dot(base, direction), speed, -half, half)
    intervals = [] if tube is None else [tube]
    for endpoint in (target.start, target.end):
        offset = _minus(endpoint, source.start)
        distance = math.hypot(*_cross(offset, u))
        if distance <= radius:
            half = math.sqrt((radius - distance) * (radius + distance))
            middle = _dot(offset, u)
            lo, hi = max(0.0, middle - half), min(source.chord_length, middle + half)
            if lo <= hi:
                intervals.append((lo, hi))
    if intervals:
        # The capsule is convex. Convert the chord parameters to ellipsoidal offsets.
        lo = min(a for a, b in intervals) / source.chord_length
        hi = max(b for a, b in intervals) / source.chord_length
        return lo * source.length, hi * source.length
    return None


def _certain_chord(radius):
    """Surface chord cutoff guaranteeing an ellipsoidal distance <= radius."""
    # Curvature gives the tighter result for short distances. The scaled
    # sphere also applies near antipodes. See docs/geodesic-coverage.md.
    rho = _MIN_CURVATURE_RADIUS
    return max(2 * _B * math.sin(radius / (2 * _WGS84_A)),
               2 * rho * math.sin(min(radius, math.pi * rho) / (2 * rho)))


def geodesic_coverage(first, second, *, radius_m=25.0, min_fraction=0.9, chord_error_m=0.05):
    """Measure conservative length and gap bounds for multipart WGS84 (lon, lat) inputs.

    Each original edge follows the shortest geodesic selected by GeographicLib.
    Reports retain ellipsoidal part offsets and omit input coordinates.
    """
    _validate_settings(radius_m, min_fraction)
    if type(chord_error_m) not in (int, float) or not math.isfinite(chord_error_m) or chord_error_m <= 0:
        raise ValueError("Chord error must be positive and finite")
    try:
        from geographiclib.geodesic import Geodesic
    except ModuleNotFoundError as exc:
        raise ValueError("Geodesic coverage requires the optional geographiclib package. "
                         "Install geographiclib>=2 or the opengeotoolkit geodesic extra.") from exc

    routes = [_chords(parts, Geodesic.WGS84, chord_error_m) for parts in (first, second)]
    lower_hits = [[[] for _ in route] for route in routes]
    upper_hits = [[[] for _ in route] for route in routes]
    if radius_m >= math.pi * _WGS84_A:
        # Every two surface points are connected by a mapped great-circle arc at most pi*a long.
        for side, route in enumerate(routes):
            for i, segment in enumerate(route):
                lower_hits[side][i] = upper_hits[side][i] = [(0, segment.length)]
    else:
        certain = _certain_chord(radius_m)
        max_error = sum(max(c.error for c in route) for route in routes) + _PADDING_M
        for i, j in _candidates(routes, radius_m + max_error):
            a, b = routes[0][i], routes[1][j]
            error = a.error + b.error + _PADDING_M
            for cutoff, hits in ((certain - error, lower_hits), (radius_m + error, upper_hits)):
                if cutoff >= 0:
                    for source, target, intervals in ((a, b, hits[0][i]), (b, a, hits[1][j])):
                        hit = _capsule_interval(source, target, cutoff)
                        if hit is not None:
                            intervals.append(hit)

    directions = []
    for route, lower, upper in zip(routes, lower_hits, upper_hits):
        low, high = _summarize(route, lower), _summarize(route, upper)
        length = low.pop("length_m")
        high.pop("length_m")
        directions.append({"length_m": length, "lower": low, "upper": high})
    if all(side["lower"]["fraction"] >= min_fraction for side in directions):
        decision, ok = "pass", True
    elif any(side["upper"]["fraction"] < min_fraction for side in directions):
        decision, ok = "fail", False
    else:
        decision, ok = "indeterminate", None
    return {"schema": "opengeotoolkit/geodesic-coverage-v1", "radius_m": radius_m, "min_fraction": min_fraction,
            "chord_error_m": chord_error_m, "numeric_padding_m": _PADDING_M, "decision": decision, "ok": ok,
            "first": directions[0], "second": directions[1]}
