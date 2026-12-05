"""Continuous, two-way length coverage of regional routes."""

import math
from dataclasses import dataclass
from itertools import pairwise
from numbers import Real

from .geographic import project_pair, read_parts


@dataclass(slots=True)
class _Segment:
    start: tuple
    end: tuple
    unit: tuple
    length: float
    bounds: tuple
    part: int
    offset: float


def _points(part):
    for point in part:
        try:
            x, y = point
        except (TypeError, ValueError) as exc:
            raise ValueError("Expected a pair of planar coordinates in metres") from exc
        if any(not isinstance(v, Real) or isinstance(v, bool) or not math.isfinite(v) for v in (x, y)):
            raise ValueError("Planar coordinates must be finite numeric pairs in metres")
        yield float(x), float(y)


def _segments(parts):
    segments = []
    for number, part in enumerate(parts, 1):
        offset = 0.0
        for a, b in pairwise(_points(part)):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if not length:
                continue
            if not math.isfinite(offset + length):
                raise ValueError("Route length exceeds the supported numeric range")
            bounds = ((min(a[0], b[0]), max(a[0], b[0])), (min(a[1], b[1]), max(a[1], b[1])))
            segments.append(_Segment(a, b, (dx / length, dy / length), length, bounds, number, offset))
            offset += length
    if not segments:
        raise ValueError("Each input needs at least one line of nonzero length")
    return segments


def _candidates(routes, radius):
    """Sweep the longer coordinate axis and visit each nearby pair once."""
    def span(axis):
        intervals = [s.bounds[axis] for segments in routes for s in segments]
        return max(hi for lo, hi in intervals) - min(lo for lo, hi in intervals)

    dimensions = range(len(routes[0][0].bounds))
    axis = max(dimensions, key=span)
    other_axes = tuple(i for i in dimensions if i != axis)
    events = []
    for side, segments in enumerate(routes):
        for i, segment in enumerate(segments):
            lo, hi = segment.bounds[axis]
            events.extend(((lo, 0, side, i), (hi + radius, 1, side, i)))
    active = [{}, {}]
    for _, ending, side, i in sorted(events):
        if ending:
            del active[side][i]
            continue
        bounds = routes[side][i].bounds
        for j, other in active[1 - side].items():
            if all(bounds[k][0] <= other[k][1] + radius and other[k][0] <= bounds[k][1] + radius
                   for k in other_axes):
                yield (i, j) if side == 0 else (j, i)
        active[side][i] = bounds


def _clip_band(bounds, value, slope, low, high):
    """Clip an along-source interval to low <= value + slope*s <= high."""
    if slope == 0:
        return bounds if low <= value <= high else None
    a, b = (low - value) / slope, (high - value) / slope
    lo, hi = max(bounds[0], min(a, b)), min(bounds[1], max(a, b))
    return (lo, hi) if lo <= hi else None


def _within_segment(source, target, radius):
    """Intersect the source with the target's rectangle and round end caps."""
    ux, uy = source.unit
    vx, vy = target.unit
    px, py = source.start[0] - target.start[0], source.start[1] - target.start[1]
    strip = _clip_band((0, source.length), px * vx + py * vy, ux * vx + uy * vy, 0, target.length)
    if strip is not None:
        strip = _clip_band(strip, vx * py - vy * px, vx * uy - vy * ux, -radius, radius)
    intervals = [] if strip is None else [strip]
    for point in (target.start, target.end):
        dx, dy = point[0] - source.start[0], point[1] - source.start[1]
        distance = abs(ux * dy - uy * dx)
        if distance <= radius:
            middle = ux * dx + uy * dy
            half = math.sqrt((radius - distance) * (radius + distance))
            lo, hi = max(0, middle - half), min(source.length, middle + half)
            if lo <= hi:
                intervals.append((lo, hi))
    if intervals:
        # A segment's round-ended buffer is convex. Its line intersection is one interval.
        return min(lo for lo, hi in intervals), max(hi for lo, hi in intervals)
    return None


def _summarize(segments, hits):
    gaps = []

    def add_gap(segment, lo, hi):
        if hi <= lo:
            return
        start, end = segment.offset + lo, segment.offset + hi
        if gaps and gaps[-1]["part"] == segment.part and gaps[-1]["end_m"] == start:
            gaps[-1]["end_m"] = end
        else:
            gaps.append({"part": segment.part, "start_m": start, "end_m": end})

    for segment, intervals in zip(segments, hits):
        cursor = 0.0
        for lo, hi in sorted(intervals):
            if hi <= lo:
                continue
            add_gap(segment, cursor, lo)
            cursor = max(cursor, hi)
        add_gap(segment, cursor, segment.length)
    length = math.fsum(segment.length for segment in segments)
    uncovered = math.fsum(gap["end_m"] - gap["start_m"] for gap in gaps)
    covered = min(length, max(0.0, length - uncovered))
    return {"length_m": length, "covered_m": covered, "fraction": covered / length, "gaps": gaps}


def _validate_settings(radius_m, min_fraction):
    if type(radius_m) not in (float, int) or not math.isfinite(radius_m) or radius_m <= 0:
        raise ValueError("Radius must be a finite positive distance in metres")
    if type(min_fraction) not in (float, int) or not 0 <= min_fraction <= 1:
        raise ValueError("Minimum fraction must be between 0 and 1")


def planar_coverage(first, second, *, radius_m=25.0, min_fraction=0.9):
    """Compare two sequences of polyline parts in the same planar metre CRS.

    Weight each traversal by length. A gap gives metre offsets from the start of
    its one-based part. Disconnected parts are never joined.
    """
    _validate_settings(radius_m, min_fraction)
    routes = _segments(first), _segments(second)
    hits = [[[] for _ in segments] for segments in routes]
    for i, j in _candidates(routes, radius_m):
        a, b = routes[0][i], routes[1][j]
        for source, target, intervals in ((a, b, hits[0][i]), (b, a, hits[1][j])):
            hit = _within_segment(source, target, radius_m)
            if hit is not None:
                intervals.append(hit)
    a, b = (_summarize(segments, intervals) for segments, intervals in zip(routes, hits))
    return {
        "schema": "opengeotoolkit/coverage-v1",
        "radius_m": radius_m,
        "min_fraction": min_fraction,
        "ok": min(a["fraction"], b["fraction"]) >= min_fraction,
        "first": a,
        "second": b,
    }


def compare_files(first, second, *, radius_m=25.0, min_fraction=0.9, ignore_points=False,
                  geodesic=False, chord_error_m=None):
    """Compare local GPX or GeoJSON files. Geodesic mode returns coverage bounds."""
    if chord_error_m is not None and not geodesic:
        raise ValueError("A chord error applies only to geodesic coverage")
    parts = read_parts(first, ignore_points=ignore_points), read_parts(second, ignore_points=ignore_points)
    if geodesic:
        from .geodesic import geodesic_coverage
        return geodesic_coverage(*parts, radius_m=radius_m, min_fraction=min_fraction,
                                 chord_error_m=0.05 if chord_error_m is None else chord_error_m)
    a, b = project_pair(*parts)
    return planar_coverage(a, b, radius_m=radius_m, min_fraction=min_fraction)
