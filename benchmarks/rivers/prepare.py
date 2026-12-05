"""Rebuild the projected corpus from two digest-pinned Natural Earth layers."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from .corpus import ROOT


REVISION = "f1890d9f152c896d250a77557a5751a93d494776"
SHA256 = {
    "50m": "f286e0ce978fde999ca2d7a78c764be08542e19b63cded52b05c12d5173ccc51",
    "10m": "bb854a900ecbd3b408df46d5e16e3e0f974ba55993f9d8b5c26e855273c0905a",
}
PROJECTION = "+proj=lcc +lat_1=33 +lat_2=45 +lat_0=37.5 +lon_0=-96 +x_0=0 +y_0=0 +datum=WGS84 +units=m +type=crs"


def select(lines):
    by_name = defaultdict(list)
    for feature in lines:
        props = feature["properties"]
        name = (props.get("name_en") or "").strip()
        if not name or props.get("featurecla") != "River":
            continue
        geometry = feature["geometry"]
        parts = geometry["coordinates"]
        if geometry["type"] == "LineString":
            parts = [parts]
        elif geometry["type"] != "MultiLineString":
            raise ValueError(f"Unexpected river geometry for {name}")
        if all(-125 <= x <= -66 and 24 <= y <= 50 for part in parts for x, y in part):
            by_name[name].append(parts)
    selected = {}
    for name, features in by_name.items():
        if len(features) == 1 and len(features[0]) == 1:
            line = features[0][0]
            if len({tuple(point) for point in line}) >= 2:
                selected[name] = line
    return selected


def read_features(scale, source_dir):
    filename = f"ne_{scale}_rivers_lake_centerlines.geojson"
    if source_dir is None:
        url = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{REVISION}/geojson/{filename}"
        with urlopen(url, timeout=45) as response:
            data = response.read()
    else:
        data = (source_dir / filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256[scale]:
        raise ValueError(f"Digest mismatch for {filename}")
    return json.loads(data)["features"]


def read_source(scale, source_dir):
    return select(read_features(scale, source_dir))


def rebuild(source_dir):
    from pyproj import Transformer

    layers = {scale: read_source(scale, source_dir) for scale in SHA256}
    project = Transformer.from_crs("OGC:CRS84", PROJECTION, always_xy=True)
    names = sorted(layers["50m"].keys() & layers["10m"].keys())
    records = []
    for name in names:
        for scale, layer in layers.items():
            projected = [[round(x), round(y)] for x, y in project.itransform(layer[name], errcheck=True)]
            record = {"river": name, "scale": scale, "xy_m": projected}
            records.append(json.dumps(record, separators=(",", ":"), ensure_ascii=False))
    return ("\n".join(records) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, help="read the original GeoJSON files here, offline")
    parser.add_argument("--check", action="store_true", help="verify the checked-in corpus without writing")
    args = parser.parse_args()
    output = ROOT / "river-lines.jsonl"
    data = rebuild(args.source_dir)
    if args.check:
        if output.read_bytes() != data:
            parser.exit(1, "Checked-in corpus differs from the pinned sources.\n")
    else:
        output.write_bytes(data)
    print(f"{len(data.splitlines())} projected lines. Corpus SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
