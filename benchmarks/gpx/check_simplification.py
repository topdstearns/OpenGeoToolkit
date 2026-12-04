"""Compare a published gpxpy simplification report with two synthetic controls."""

import argparse
import math
import tempfile
from importlib.metadata import version
from pathlib import Path

from gpxpy.gpx import GPX, GPXTrack, GPXTrackPoint, GPXTrackSegment

from opengeotoolkit.coverage import compare_files


def make_recording(longitudes):
    result = GPX()
    track = GPXTrack()
    track.segments.append(GPXTrackSegment([GPXTrackPoint(0, lon) for lon in longitudes]))
    result.tracks.append(track)
    return result


def run(directory):
    before, after = (directory / name for name in ("before.gpx", "after.gpx"))
    for case, longitudes, replacement in (("reported turnaround", [0, 0.02, 0.001], None),
                                         ("straight control", [0, 0.001, 0.02], None),
                                         ("three passes vs one", [0, 0.02, 0, 0.02], [0, 0.02])):
        original = make_recording(longitudes)
        before.write_text(original.to_xml(), encoding="utf-8")
        if replacement is not None:
            # A separate control for repeated traversals, constructed without a simplifier.
            output = make_recording(replacement)
        else:
            output = original
            output.simplify(max_distance=10)
        after.write_text(output.to_xml(), encoding="utf-8")
        yield case, compare_files(before, after, radius_m=10, min_fraction=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the recorded results for gpxpy 1.6.2")
    args = parser.parse_args()
    installed = version("gpxpy")
    if args.check and installed != "1.6.2":
        parser.error("The recorded benchmark uses gpxpy 1.6.2. Omit --check to compare another version.")
    print(f"gpxpy {installed}, 10 m tolerance")
    expected = {"reported turnaround": (4341.46, 111.32, 0.030248),
                "straight control": (2226.39, 2226.39, 1.0),
                "three passes vs one": (6679.17, 2226.39, 1.0)}
    with tempfile.TemporaryDirectory() as temp:
        for name, report in run(Path(temp)):
            a, b = report["first"], report["second"]
            print(f"{name:20} {a['length_m']:8.2f} m -> {b['length_m']:7.2f} m    "
                  f"{a['fraction']:.2%} / {b['fraction']:.2%}")
            if args.check:
                length_a, length_b, fraction = expected[name]
                if not (math.isclose(a["length_m"], length_a, abs_tol=0.01)
                        and math.isclose(b["length_m"], length_b, abs_tol=0.01)
                        and math.isclose(a["fraction"], fraction, abs_tol=0.000001) and b["fraction"] == 1):
                    raise ValueError(f"{name} differs from the recorded result")


if __name__ == "__main__":
    main()
