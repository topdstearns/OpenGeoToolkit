"""Verify geographic coverage after two independent GPX-to-GeoJSON conversions."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import fiona

from opengeotoolkit.coverage import compare_files
from opengeotoolkit.geographic import read_parts


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples" / "recording-with-waypoint.gpx"
STRAIGHT = ROOT / "fixtures" / "gpx-duplicates" / "routes" / "straight-1km.gpx"
TO_GEOJSON = """
const fs = require("node:fs");
const { gpx } = require("@tmcw/togeojson");
const { DOMParser } = require("@xmldom/xmldom");
const xml = fs.readFileSync(process.argv[1], "utf8");
const parsed = new DOMParser().parseFromString(xml, "application/xml");
fs.writeFileSync(process.argv[2], JSON.stringify(gpx(parsed)));
"""


def gdal_export(destination):
    with fiona.open(destination, "w", driver="GeoJSON", crs="EPSG:4326",
                    schema={"geometry": "Unknown", "properties": {}}) as output:
        for layer in ("waypoints", "tracks"):
            with fiona.open(SOURCE, layer=layer) as features:
                for feature in features:
                    output.write({"geometry": feature["geometry"], "properties": {}})


def verify(path):
    kinds = sorted(item["geometry"]["type"] for item in json.loads(path.read_bytes())["features"])
    if kinds != ["MultiLineString", "Point"]:
        raise ValueError(f"{path.name} did not preserve the waypoint and track: {kinds}")
    if read_parts(path, ignore_points=True) != read_parts(SOURCE):
        raise ValueError(f"{path.name} changed the original track parts")
    same = compare_files(SOURCE, path, min_fraction=1, ignore_points=True)
    if not same["ok"]:
        raise ValueError(f"{path.name} lost coverage in the round trip")
    report = compare_files(STRAIGHT, path, ignore_points=True)
    if report != compare_files(STRAIGHT, SOURCE):
        raise ValueError(f"{path.name} changed the observed recording gap")
    gap, = report["first"]["gaps"]
    print(f"{path.stem} round trip 100% both ways, complete vs split "
          f"{report['first']['fraction']:.1%} / {report['second']['fraction']:.1%}, "
          f"gap {gap['start_m']:.1f} to {gap['end_m']:.1f} m")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("npm_project", type=Path, help="directory containing the two installed converter packages")
    project = parser.parse_args().npm_project.resolve(strict=True)
    meta = project / "node_modules" / "@tmcw" / "togeojson" / "package.json"
    print(f"toGeoJSON {json.loads(meta.read_bytes())['version']}, Fiona {fiona.__version__}, GDAL {fiona.__gdal_version__}")
    with tempfile.TemporaryDirectory() as tmp:
        js_output, gdal_output = (Path(tmp) / name for name in ("togeojson.geojson", "gdal.geojson"))
        subprocess.run(["node", "-e", TO_GEOJSON, str(SOURCE), str(js_output)], cwd=project, check=True)
        gdal_export(gdal_output)
        for path in (js_output, gdal_output):
            verify(path)


if __name__ == "__main__":
    main()
