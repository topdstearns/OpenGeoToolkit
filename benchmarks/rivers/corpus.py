"""Read the projected fixtures with no third-party packages."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SAMPLES = 32


def load_corpus():
    rivers = {}
    for line in (ROOT / "river-lines.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        versions = rivers.setdefault(record["river"], {})
        if record["scale"] in versions:
            raise ValueError(f"Duplicate record for {record['river']}")
        versions[record["scale"]] = record["xy_m"]
    if not rivers or any(set(scales) != {"10m", "50m"} for scales in rivers.values()):
        raise ValueError("The corpus needs both scales for every river.")
    return rivers
