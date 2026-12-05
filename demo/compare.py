"""Bridge the browser's in-memory files to the released Python API."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from gpxpy.gpx import GPX, GPXTrack, GPXTrackPoint, GPXTrackSegment
from opengeotoolkit.coverage import compare_files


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


def run_case(case, first, second, radius, minimum, geodesic, ignore_points):
    with TemporaryDirectory() as temporary:
        if case == "turnaround":
            paths = turnaround(Path(temporary))
        elif case == "custom":
            paths = first, second
        else:
            paths = [ROOT / name for name in EXAMPLES[case]]
        try:
            report = compare_files(*paths, radius_m=radius, min_fraction=minimum,
                                   geodesic=geodesic, ignore_points=ignore_points)
        except (ValueError, TypeError, OSError, OverflowError, RecursionError) as exc:
            return json.dumps({"error": str(exc)})
        return json.dumps({"report": report}, allow_nan=False)
