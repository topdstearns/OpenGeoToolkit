"""Bridge the browser's in-memory files to the released Python API."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gpxpy.gpx import GPX, GPXTrack, GPXTrackPoint, GPXTrackSegment
from opengeotoolkit.coverage import compare_files
import gpxpy_correction
import gpxpy_proposal


ROOT = Path("/demo")
EXAMPLES = {
    "gap": ("straight-1km.gpx", "recording-gap.geojson"),
    "dateline": ("dateline-track.gpx", "dateline-gap.geojson"),
}


def turnaround(directory):
    # Synthetic equatorial route from gpxpy issue 327, run through gpxpy 1.6.2.
    route = GPX()
    track = GPXTrack()
    route.tracks.append(track)
    track.segments.append(GPXTrackSegment([GPXTrackPoint(0, lon) for lon in (0, 0.02, 0.001)]))
    original, export = directory / "original.gpx", directory / "export.gpx"
    original.write_text(route.to_xml(), encoding="utf-8")
    route.simplify(max_distance=10)
    export.write_text(route.to_xml(), encoding="utf-8")
    return original, export


def bend(directory, revision):
    module = {"proposal": gpxpy_proposal, "correction": gpxpy_correction}[revision]
    points = [module.Location(lat, lon) for lat, lon in
              ((60, 0), (60.00011, .005), (60, .01014), (60, .01))]
    kept = module.simplify_polyline(points, 10)
    paths = directory / "original.geojson", directory / "simplified.geojson"
    for path, geometry in zip(paths, (points, kept)):
        path.write_text(json.dumps({"type": "LineString", "coordinates": [
            [point.longitude, point.latitude] for point in geometry]}), encoding="utf-8")
    return paths, [points.index(point) + 1 for point in kept]


def run_case(case, revision, first, second, radius, minimum, geodesic, ignore_points):
    kept = None
    with TemporaryDirectory() as temporary:
        if case == "turnaround":
            paths = turnaround(Path(temporary))
        elif case == "bend":
            paths, kept = bend(Path(temporary), revision)
        elif case == "custom":
            paths = first, second
        else:
            paths = [ROOT / name for name in EXAMPLES[case]]
        try:
            report = compare_files(*paths, radius_m=radius, min_fraction=minimum,
                                   geodesic=geodesic, ignore_points=ignore_points)
        except (ValueError, TypeError, OSError, OverflowError, RecursionError) as exc:
            return json.dumps({"error": str(exc)})
        return json.dumps({"report": report, "kept": kept}, allow_nan=False)
