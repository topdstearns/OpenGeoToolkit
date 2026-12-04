"""Generate deterministic GPX 1.1 fixtures from artificial metre offsets."""

import argparse
import math
from pathlib import Path
from xml.etree import ElementTree as ET


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "gpx-duplicates"
GPX = "http://www.topografix.com/GPX/1/1"
EQUATORIAL_RADIUS = 6378137.0
MERIDIONAL_RADIUS = EQUATORIAL_RADIUS * (1 - 6.6943799901413165e-3)


def document(name, origin_lon, points, *, route=False):
    """Write one line near the equator using WGS84's equatorial scale factors."""
    root = ET.Element("gpx", xmlns=GPX, version="1.1", creator="OpenGeoToolkit")
    line = ET.SubElement(root, "rte" if route else "trk")
    ET.SubElement(line, "name").text = name
    parent = line if route else ET.SubElement(line, "trkseg")
    for x, y in points:
        lon = origin_lon + math.degrees(x / EQUATORIAL_RADIUS)
        lat = math.degrees(y / MERIDIONAL_RADIUS)
        ET.SubElement(parent, "rtept" if route else "trkpt", lat=f"{lat:.8f}", lon=f"{lon:.8f}")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def line(length, step, y=0):
    return [(x, y) for x in range(0, length + 1, step)]


def examples():
    elbow = [(0, 0), (800, 0), (800, 800)]
    resampled = line(800, 100) + [(800, y) for y in range(100, 801, 100)]
    loop = [(0, 0), (700, 0), (900, 330), (250, 620), (0, 0)]
    return {
        "elbow-sparse": document("elbow-sparse", -149, elbow),
        "elbow-resampled": document("elbow-resampled", -149, resampled, route=True),
        "elbow-shifted": document("elbow-shifted", -149, [(x + 200, y + 200) for x, y in elbow]),
        "loop-forward": document("loop-forward", -147, loop),
        "loop-reverse": document("loop-reverse", -147, reversed(loop)),
        "short-100km": document("short-100km", -154, line(100_000, 10_000)),
        "long-200km": document("long-200km", -154, line(200_000, 10_000)),
        "straight-1km": document("straight-1km", -145, line(1000, 100)),
        "parallel-35m": document("parallel-35m", -145, line(1000, 100, y=35)),
        "straight-1.2km": document("straight-1.2km", -145, line(1200, 100)),
    }


def load_examples():
    """Emit 990 separated lines, with a second export in ten of the cells."""
    for index in range(990):
        row, column = divmod(index, 33)
        x, y = column * 1000, row * 1000
        points = [(x, y), (x + 110, y + 30), (x + 160, y + 115)]
        name = f"cell-{index:03d}"
        yield name, document(name, -151, points)
        if index % 99 == 0:
            copy = f"{name}-reverse"
            yield copy, document(copy, -151, reversed(points), route=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="compare the ten checked-in GPX files byte for byte"
    )
    mode.add_argument("--output", type=Path, help="write the ten named examples into a new directory")
    mode.add_argument("--load-dir", type=Path, help="write the 1,000-route workload into a new directory")
    args = parser.parse_args()
    if args.check:
        actual = {p.stem: p.read_bytes() for p in (FIXTURES / "routes").glob("*.gpx")}
        expected = examples()
        changed = [
            name for name in sorted(actual.keys() | expected.keys())
            if actual.get(name) != expected.get(name)
        ]
        if changed:
            raise SystemExit("GPX files differ: " + ", ".join(changed))
        print(f"{len(actual)} GPX fixtures reproduced byte for byte.")
        return

    directory = args.load_dir or args.output
    directory.mkdir(parents=True, exist_ok=False)
    inputs = load_examples() if args.load_dir else examples().items()
    for name, data in inputs:
        (directory / f"{name}.gpx").write_bytes(data)


if __name__ == "__main__":
    main()
