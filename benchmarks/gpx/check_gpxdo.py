"""Check the on-disk output of Gpxity's published local-file editor."""

import argparse
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from gpxpy import geo
from opengeotoolkit.coverage import compare_files
from opengeotoolkit.geographic import read_parts


# Source digests distinguish the two pull-request revisions even when their
# distribution metadata uses the same version number.
GEO_SHA256 = {
    "release": "3ad7945488d5f41e5bf21429e79e45a0ec294411a8a6896598d4b0fc2bf82e74",
    "proposal": "1d2461b77f2e45bd06aa5e039826beb72ce1a543104cf5fe7ab2a0b71d06087e",
    "correction": "1ea988d3255ec6e9edbe3d1d649b66943fbdf0f6b466eaae2dbc60bd8230aead",
}
TRACKS = {
    "turnaround": [(0, 0), (.02, 0), (.001, 0)],
    "bend": [(0, 60), (.005, 60.00011), (.01014, 60), (.01, 60)],
    "straight": [(0, 0), (.001, 0), (.02, 0)],
}
KEPT = {
    "release": {"turnaround": [1, 3], "bend": [1, 2, 4], "straight": [1, 3]},
    "proposal": {"turnaround": [1, 2, 3], "bend": [1, 4], "straight": [1, 3]},
    "correction": {"turnaround": [1, 2, 3], "bend": [1, 2, 4], "straight": [1, 3]},
}


def write_track(path, points):
    root = ET.Element("gpx", xmlns="http://www.topografix.com/GPX/1/1", version="1.1", creator="OpenGeoToolkit")
    track = ET.SubElement(root, "trk")
    ET.SubElement(track, "name").text = "Synthetic"
    segment = ET.SubElement(track, "trkseg")
    for i, (lon, lat) in enumerate(points):
        vertex = ET.SubElement(segment, "trkpt", lon=str(lon), lat=str(lat))
        ET.SubElement(vertex, "time").text = f"2000-01-01T00:00:0{i}Z"
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def run_editor(script, points):
    with TemporaryDirectory(prefix="gpxdo-control-") as temporary:
        root = Path(temporary)
        original = root / "original.gpx"
        route = root / "tracks" / "ride.gpx"
        route.parent.mkdir()
        write_track(original, points)
        shutil.copyfile(original, route)
        # The only argument naming a file belongs to the disposable Directory backend.
        subprocess.run([sys.executable, "-I", str(script), "fix", "--nocolors", "--simplify", "10", "tracks/ride.gpx"],
                       cwd=root, check=True, timeout=60)
        saved, = read_parts(route)
        coverage = compare_files(original, route, radius_m=10, min_fraction=1)
        return {
            "retained_vertices": [points.index(p) + 1 for p in saved],
            "file_bytes_changed": route.read_bytes() != original.read_bytes(),
            "original_length_m": coverage["first"]["length_m"],
            "saved_length_m": coverage["second"]["length_m"],
            "original_covered_fraction": coverage["first"]["fraction"],
            "saved_covered_fraction": coverage["second"]["fraction"],
        }


def check(case, revision, result):
    expected = KEPT[revision][case]
    if result["retained_vertices"] != expected:
        raise ValueError(f"{revision} retained unexpected vertices on {case}")
    expect_rewrite = len(expected) < len(TRACKS[case])
    if result["file_bytes_changed"] != expect_rewrite:
        raise ValueError(f"Unexpected file rewrite behavior for {case}")
    fractions = {
        ("release", "turnaround"): (.030248, 1),
        ("proposal", "bend"): (.81916249, .81487684),
    }
    forward, reverse = fractions.get((revision, case), (1, 1))
    if not (math.isclose(result["original_covered_fraction"], forward, abs_tol=1e-6)
            and math.isclose(result["saved_covered_fraction"], reverse, abs_tol=1e-6)):
        raise ValueError(f"Saved route coverage differs from the reference for {case}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=GEO_SHA256, help="verify this pinned gpxpy revision and its results")
    args = parser.parse_args()
    installed = version("Gpxity")
    if installed != "1.7.2":
        parser.error("This experiment uses Gpxity 1.7.2.")
    script = Path(sysconfig.get_path("scripts")) / "gpxdo"
    if not script.is_file():
        parser.error("Install the Gpxity wheel in the same environment as this interpreter.")
    module = Path(geo.__file__).read_bytes().replace(b"\r\n", b"\n")
    fingerprint = hashlib.sha256(module).hexdigest()
    if args.expect and fingerprint != GEO_SHA256[args.expect]:
        parser.error("The installed gpxpy source differs from the requested revision.")
    results = {}
    for name, points in TRACKS.items():
        result = run_editor(script, points)
        if args.expect:
            check(name, args.expect, result)
        results[name] = result
    print(json.dumps({"gpxity": installed, "gpxpy_geo_sha256": fingerprint, "cases": results}, indent=2))


if __name__ == "__main__":
    main()
