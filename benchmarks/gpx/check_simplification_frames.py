"""Compare gpxpy's 10 m simplification with GEOS on short synthetic tracks."""

import argparse
import json
import math

from gpxpy.gpx import GPXTrackPoint, GPXTrackSegment
from pyproj import CRS, Transformer
from shapely.geometry import LineString


def measure():
    # In metres, a 12.3 m side excursion and a 7.8 m overshoot compete as
    # interior vertices. Douglas-Peucker should keep only the side excursion.
    points = [(0, 0), (250, 12.3), (507.8, 0), (500, 0)]
    tolerance = 10
    cases = 0
    disagreements = []
    largest_distance = 0.0
    for latitude in (-75, -60, -30, 0, 30, 60, 75):
        for longitude in (-179.9995, 0, 179.9995):
            local = CRS.from_proj4(
                f"+proj=aeqd +lat_0={latitude} +lon_0={longitude} +datum=WGS84 +units=m"
            )
            to_geographic = Transformer.from_crs(local, "EPSG:4326", always_xy=True)
            for angle in range(0, 360, 45):
                cosine = math.cos(math.radians(angle))
                sine = math.sin(math.radians(angle))
                xy = [(x * cosine - y * sine, x * sine + y * cosine) for x, y in points]
                geographic = [to_geographic.transform(x, y) for x, y in xy]
                track = [GPXTrackPoint(lat, lon) for lon, lat in geographic]
                segment = GPXTrackSegment(track[:])
                segment.simplify(max_distance=tolerance)

                original = LineString(xy)
                expected = original.simplify(tolerance, preserve_topology=False)
                kept = [xy[track.index(point)] for point in segment.points]
                if list(expected.coords) != [xy[0], xy[1], xy[-1]]:
                    raise ValueError("The projected control no longer distinguishes the two excursions.")
                if kept != list(expected.coords):
                    disagreements.append({"latitude": latitude, "longitude": longitude, "rotation_deg": angle})
                largest_distance = max(largest_distance, original.hausdorff_distance(LineString(kept)))
                cases += 1
    return {"cases": cases, "tolerance_m": tolerance, "largest_hausdorff_m": largest_distance,
            "different_vertices": len(disagreements), "disagreements": disagreements}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if vertices differ or the tolerance is exceeded")
    args = parser.parse_args()
    report = measure()
    print(json.dumps(report, indent=2))
    if args.check and (report["different_vertices"] or report["largest_hausdorff_m"] > report["tolerance_m"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
