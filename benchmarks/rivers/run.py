"""Evaluate the published river corpus with the standard library and OpenGeoToolkit."""

import argparse
from collections import Counter
import csv
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from opengeotoolkit.receipts import analyze
from opengeotoolkit.routes import compare
from .corpus import ROOT, SAMPLES, load_corpus


FIELDS = ("query", "candidate", "forward_cost", "reverse_cost", "best_direction", "best_cost",
          "endpoint_km", "shape_rank", "shape_ties", "endpoint_rank", "endpoint_ties")


def ranks(values):
    """Competition rank and tie size at the protocol's reporting precision."""
    values = [round(v, 12) for v in values]
    counts = Counter(values)
    positions = {}
    rank = 1
    for value, count in sorted(counts.items()):
        positions[value] = (rank, count)
        rank += count
    return [positions[value] for value in values]


def evaluate(rivers):
    results = []
    for query, scales in sorted(rivers.items()):
        a = scales["50m"]
        group = []
        for candidate, other in sorted(rivers.items()):
            b = other["10m"]
            scores = compare(a, b, SAMPLES, allow_reverse=True)
            forward = math.dist(a[0], b[0]) + math.dist(a[-1], b[-1])
            reverse = math.dist(a[0], b[-1]) + math.dist(a[-1], b[0])
            group.append({
                "query": query, "candidate": candidate,
                "forward_cost": scores["forward_cost"], "reverse_cost": scores["reverse_cost"],
                "best_direction": scores["best_direction"], "best_cost": scores["best_cost"],
                "endpoint_km": min(forward, reverse) / 2000,
            })
        for prefix, key in (("shape", "best_cost"), ("endpoint", "endpoint_km")):
            for row, (rank, ties) in zip(group, ranks(r[key] for r in group), strict=True):
                row[prefix + "_rank"] = rank
                row[prefix + "_ties"] = ties
        results.extend(group)
    return results


def as_csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f"{v:.12f}" if isinstance(v, float) else v for k, v in row.items()})
    return buffer.getvalue().encode("utf-8")


def report(rows):
    expected = [row for row in rows if row["query"] == row["candidate"]]
    print(f"{len(expected)} rivers, {len(rows)} candidate pairs.")
    for method in ("shape", "endpoint"):
        for k in (1, 3):
            hits = sum(row[method + "_rank"] + row[method + "_ties"] - 1 <= k for row in expected)
            print(f"{method.title()} top {k}   {hits}/{len(expected)}")
        ties = {r["query"] for r in rows if r[method + "_rank"] == 1 and r[method + "_ties"] > 1}
        print(f"{method.title()} first-place ties   {len(ties)}")
    for row in expected:
        if row["shape_rank"] != 1 or row["shape_ties"] > 1:
            winners = [r["candidate"] for r in rows if r["query"] == row["query"] and r["shape_rank"] == 1]
            print(f"For {row['query']}, shape picked {', '.join(winners)}. The same-name candidate ranked {row['shape_rank']}.")


def export_pair(rivers, query, candidate, target):
    if query not in rivers or candidate not in rivers:
        raise ValueError("Choose two river names from: " + ", ".join(sorted(rivers)))
    if target.exists():
        raise ValueError("Choose a new output directory for the pair.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp)
        inputs = []
        for filename, points in (("coarse.json", rivers[query]["50m"]), ("fine.json", rivers[candidate]["10m"])):
            raw = (json.dumps(points, separators=(",", ":")) + "\n").encode()
            (staging / filename).write_bytes(raw)
            inputs.append(raw)
        receipt = analyze(*inputs, SAMPLES, allow_reverse=True)["receipt"]
        (staging / "comparison-receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
        staging.rename(target)
    print(f"Exported {query} (1:50m) and {candidate} (1:10m) with their comparison receipt.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="check scores and rankings against results.csv")
    action.add_argument("--write-results", action="store_true", help="regenerate results.csv")
    action.add_argument("--export", nargs=3, metavar=("QUERY", "CANDIDATE", "NEW_DIR"),
                        help="write two dashboard inputs and a replayable receipt")
    args = parser.parse_args()
    rivers = load_corpus()
    if args.export:
        try:
            export_pair(rivers, args.export[0], args.export[1], Path(args.export[2]))
        except (ValueError, OSError) as exc:
            parser.exit(2, f"{exc}\n")
        return
    rows = evaluate(rivers)
    output = ROOT / "results.csv"
    if args.check and output.read_bytes() != as_csv(rows):
        parser.exit(1, "Saved scores or rankings differ from the current evaluation.\n")
    if args.write_results:
        output.write_bytes(as_csv(rows))
    report(rows)


if __name__ == "__main__":
    main()
