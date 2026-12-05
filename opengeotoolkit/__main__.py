import argparse
import json
from pathlib import Path

from .manifest import create, verify
from .receipts import analyze, replay


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(prog="opengeotoolkit")
    sub = parser.add_subparsers(dest="cmd", required=True)
    route = sub.add_parser("compare", help="compare two planar JSON arrays of [x,y] points")
    route.add_argument("first", type=Path)
    route.add_argument("second", type=Path)
    route.add_argument("--samples", type=int, default=32)
    route.add_argument("--allow-reverse", action="store_true")
    route.add_argument("--receipt", action="store_true", help="include input hashes and settings")
    coverage = sub.add_parser("coverage", help="measure shared ground between GPX or GeoJSON routes")
    coverage.add_argument("first", type=Path)
    coverage.add_argument("second", type=Path)
    coverage.add_argument("--radius-m", type=float, default=25.0, help="distance in metres (default: 25)")
    coverage.add_argument("--min-fraction", type=float, default=0.9, help="minimum in each direction (default: 0.9)")
    coverage.add_argument("--ignore-points", action="store_true",
                          help="skip GeoJSON Point and MultiPoint waypoints when comparing linework")
    coverage.add_argument("--geodesic", action="store_true",
                          help="measure coverage bounds on the WGS84 ellipsoid using GeographicLib")
    coverage.add_argument("--chord-error-m", type=float,
                          help="maximum geodesic-to-chord deviation in metres (geodesic default: 0.05)")
    check_result = sub.add_parser("replay", help="recompute a saved comparison from the original files")
    check_result.add_argument("receipt", type=Path)
    check_result.add_argument("first", type=Path)
    check_result.add_argument("second", type=Path)
    viewer = sub.add_parser("dashboard", help="open the offline route comparison dashboard")
    viewer.add_argument("--port", type=int, default=0, help="local port (default: choose a free port)")
    viewer.add_argument("--no-browser", action="store_true", help="print the URL without opening a browser")
    manifest = sub.add_parser("manifest", help="hash explicitly selected files")
    manifest.add_argument("root")
    manifest.add_argument("files", nargs="+")
    check = sub.add_parser("verify", help="verify a SHA-256 manifest")
    check.add_argument("root")
    check.add_argument("manifest")
    args = parser.parse_args()
    try:
        if args.cmd == "dashboard":
            from .dashboard import serve
            serve(args.port, open_browser=not args.no_browser)
            return 0
        if args.cmd == "compare":
            receipt = analyze(args.first.read_bytes(), args.second.read_bytes(),
                              args.samples, args.allow_reverse)["receipt"]
            result = receipt if args.receipt else receipt["result"]
        elif args.cmd == "coverage":
            from .coverage import compare_files
            result = compare_files(args.first, args.second, radius_m=args.radius_m, min_fraction=args.min_fraction,
                                   ignore_points=args.ignore_points, geodesic=args.geodesic,
                                   chord_error_m=args.chord_error_m)
        elif args.cmd == "replay":
            result = replay(read(args.receipt), args.first.read_bytes(), args.second.read_bytes())
        elif args.cmd == "manifest":
            result = create(args.root, args.files)
        else:
            result = verify(args.root, read(args.manifest))
        print(json.dumps(result, indent=2, allow_nan=False))
        if args.cmd == "coverage" and result.get("decision") == "indeterminate":
            return 3
        return 1 if result.get("ok") is False else 0
    except (ValueError, TypeError, AttributeError, OSError, OverflowError, RecursionError) as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
