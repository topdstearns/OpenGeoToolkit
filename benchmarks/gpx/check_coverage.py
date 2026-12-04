"""Cross-check continuous coverage against independent PROJ and GEOS operations."""

import math
import random
from itertools import pairwise

from pyproj import Transformer
from shapely import LineString, union_all

from opengeotoolkit.coverage import planar_coverage
from opengeotoolkit.geographic import project_pair


def check_projection():
    for lon, lat, points in (
        (180, 0, [(179.9, 0), (-179.9, 0)]),
        (-40, 78, [(-40, 77.8), (-40, 78.2)]),
        (120, -80, [(120, -80.2), (120, -79.8)]),
        (0, 0, [(-0.1, -0.1), (0.1, 0.1)]),
    ):
        proj = Transformer.from_pipeline(
            "+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad "
            "+step +proj=cart +ellps=WGS84 +step +proj=topocentric +ellps=WGS84 "
            f"+lon_0={lon} +lat_0={lat} +h_0=0"
        )
        first, _ = project_pair([points], [points[::-1]])
        for point, output in zip(points, first[0]):
            expected = proj.transform(*point, 0)[:2]
            if math.dist(output, expected) > 1e-6:
                raise ValueError(f"PROJ mismatch at {point}: {output}, expected {expected}")


def check_direction(parts, other, radius, report):
    # GEOS round caps are inscribed polygons. Inflating by the secant of half
    # an arc step gives a second polygon that encloses the circular buffer.
    quadrants = 64
    outer = radius / math.cos(math.pi / (4 * quadrants))
    target = union_all([LineString(p) for p in other])
    target_edges = [LineString((a, b)) for part in other for a, b in pairwise(part)]
    corridors = [union_all([edge.buffer(r, quad_segs=quadrants) for edge in target_edges])
                 for r in (radius, outer)]
    edges = [LineString((a, b)) for part in parts for a, b in pairwise(part)]
    low, high = (math.fsum(edge.intersection(c).length for edge in edges) for c in corridors)
    if not low - 1e-7 <= report["covered_m"] <= high + 1e-7:
        raise ValueError(f"Covered length {report['covered_m']} outside GEOS bounds [{low}, {high}]")
    for number, part in enumerate(parts, 1):
        source = LineString(part)
        gaps = [g for g in report["gaps"] if g["part"] == number]
        boundaries = [0, *(s for g in gaps for s in (g["start_m"], g["end_m"])), source.length]
        for index, (start, end) in enumerate(pairwise(boundaries)):
            if end - start < 1e-7:
                continue
            distance = source.interpolate((start + end) / 2).distance(target)
            if (index % 2 and distance < radius - 1e-7) or (index % 2 == 0 and distance > radius + 1e-7):
                raise ValueError("Reported gap offsets disagree with GEOS point-to-line distance")


def main():
    check_projection()
    rng = random.Random(20261204)

    def route():
        return [[(rng.uniform(-80, 80), rng.uniform(-80, 80)) for _ in range(rng.randint(2, 6))]
                for _ in range(rng.randint(1, 3))]

    for _ in range(64):
        a, b, radius = route(), route(), rng.uniform(1, 18)
        result = planar_coverage(a, b, radius_m=radius)
        check_direction(a, b, radius, result["first"])
        check_direction(b, a, radius, result["second"])
    print("4 regional frames verified against PROJ. 128 directional lengths and gap ranges checked with GEOS.")


if __name__ == "__main__":
    main()
