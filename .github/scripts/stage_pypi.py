"""Stage the wheel already attached to a public release. Run from an empty dist directory's parent."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen


def published_hash(version, filename):
    try:
        with urlopen(f"https://pypi.org/pypi/opengeotoolkit/{version}/json", timeout=30) as response:
            metadata = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    for asset in metadata["urls"]:
        if asset["filename"] == filename:
            return asset["digests"]["sha256"]
    return None


def stage(tag, release, destination):
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", tag):
        raise ValueError("Expected a final release tag such as v0.3.0")
    if release["tag_name"] != tag or release["draft"] or release["prerelease"]:
        raise ValueError("Expected a published final GitHub release for this tag")
    version = tag[1:]
    filename = f"opengeotoolkit-{version}-py3-none-any.whl"
    assets = {asset["name"]: asset for asset in release["assets"]}
    with urlopen(assets[filename]["browser_download_url"], timeout=60) as response:
        wheel = response.read()
    checksum = hashlib.sha256(wheel).hexdigest()
    if assets[filename]["digest"] != f"sha256:{checksum}":
        raise ValueError("Wheel differs from the GitHub release asset digest")
    with urlopen(assets["SHA256SUMS"]["browser_download_url"], timeout=30) as response:
        entries = response.read().decode("utf-8").splitlines()
    if f"{checksum}  {filename}" not in entries:
        raise ValueError("Wheel differs from the published SHA256SUMS")
    existing = published_hash(version, filename)
    if existing is not None and existing != checksum:
        raise ValueError("PyPI already has a different wheel under the same filename")
    destination.mkdir(exist_ok=False)
    (destination / filename).write_bytes(wheel)
    print(f"{checksum}  {filename}")
    return existing is None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("release", type=Path, help="GitHub release API response")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    missing = stage(args.tag, json.loads(args.release.read_bytes()), Path("dist"))
    print("PyPI needs this wheel" if missing else "PyPI already serves this exact wheel")
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as out:
            print(f"missing={str(missing).lower()}", file=out)
