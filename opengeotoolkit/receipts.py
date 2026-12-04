"""Reproducible route comparisons tied to the exact bytes of two UTF-8 files."""

import hashlib
import json
import math
import re

from . import __version__
from .routes import compare_with_alignment


SCHEMA = "opengeotoolkit/planar-dtw-v1"


def _route(data, label):
    try:
        points = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Route {label} must be a UTF-8 JSON file.") from exc
    if not isinstance(points, list) or any(not isinstance(p, list) for p in points):
        raise ValueError(f"Route {label} must be an array of [x, y] points.")
    return points


def _settings(samples, allow_reverse):
    if type(samples) is not int or not 2 <= samples <= 256:
        raise ValueError("Samples per route must be an integer from 2 to 256.")
    if type(allow_reverse) is not bool:
        raise ValueError("The reversal setting must be true or false.")


def _hashes(first, second):
    return {"first": hashlib.sha256(first).hexdigest(), "second": hashlib.sha256(second).hexdigest()}


def analyze(first, second, samples=32, allow_reverse=False):
    """Compute a portable receipt and produce the exact geometry shown in the viewer."""
    _settings(samples, allow_reverse)
    routes = [_route(first, "A"), _route(second, "B")]
    try:
        result, aligned = compare_with_alignment(*routes, samples, allow_reverse)
    except OverflowError as exc:
        raise ValueError("Coordinates exceed the supported numeric range.") from exc
    receipt = {
        "schema": SCHEMA,
        "tool_version": __version__,
        "sha256": _hashes(first, second),
        "settings": {"samples": samples, "allow_reverse": allow_reverse},
        "result": result,
    }
    return {"original": routes, "aligned": aligned, "receipt": receipt}


def replay(receipt, first, second):
    """Check the input hashes, then recompute scores with the recorded settings."""
    if not isinstance(receipt, dict) or receipt.get("schema") != SCHEMA:
        raise ValueError("Unsupported comparison receipt.")
    if not isinstance(receipt.get("tool_version"), str) or not receipt["tool_version"]:
        raise ValueError("The receipt needs a toolkit version.")
    settings = receipt.get("settings")
    recorded = receipt.get("result")
    hashes = receipt.get("sha256")
    if not all(isinstance(item, dict) for item in (settings, recorded, hashes)):
        raise ValueError("The receipt needs settings, results, and SHA-256 hashes.")
    if set(settings) != {"samples", "allow_reverse"} or set(hashes) != {"first", "second"}:
        raise ValueError("Unexpected settings or input keys in the comparison receipt.")
    samples, reverse = settings.get("samples"), settings.get("allow_reverse")
    _settings(samples, reverse)
    checked = {}
    for key, digest in _hashes(first, second).items():
        expected = hashes.get(key)
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError(f"The {key} input needs a SHA-256 hash.")
        checked[key] = expected == digest
    if not all(checked.values()):
        return {"ok": False, "inputs_match": checked, "result_matches": None}

    computed = analyze(first, second, samples, reverse)["receipt"]["result"]
    matches = recorded.keys() == computed.keys()
    for key, value in computed.items():
        saved = recorded.get(key)
        if isinstance(value, float):
            try:
                matches = matches and type(saved) in (int, float) and math.isclose(
                    saved, value, rel_tol=1e-12, abs_tol=1e-15
                )
            except OverflowError:
                matches = False
        else:
            matches = matches and type(saved) is type(value) and saved == value
    return {"ok": matches, "inputs_match": checked, "result_matches": matches}
