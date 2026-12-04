"""Portable SHA-256 manifests for explicitly selected research files."""
import hashlib
import re
from pathlib import Path, PurePosixPath


def _file(root, name):
    if not isinstance(name,str) or not name or "\\" in name or ":" in name:
        raise ValueError("use relative POSIX paths")
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or ".." in p.parts or p.as_posix()!=name:
        raise ValueError("noncanonical or unsafe path")
    root = Path(root).resolve(strict=True)
    target = root
    for part in p.parts:
        target = target / part
        if target.is_symlink():
            raise ValueError("symlinks are not supported")
    if not target.resolve(strict=True).is_relative_to(root) or not target.is_file():
        raise ValueError("not a regular file inside root")
    return target


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def create(root, names):
    if not names or len(set(names)) != len(names):
        raise ValueError("select one or more unique paths")
    return {"version":1,"algorithm":"sha256","files":{name:digest(_file(root,name)) for name in sorted(names)}}


def verify(root, manifest):
    if manifest.get("version")!=1 or manifest.get("algorithm")!="sha256" or not isinstance(manifest.get("files"),dict) or not manifest["files"]:
        raise ValueError("unsupported or empty manifest")
    results = {}
    for name, expected in sorted(manifest["files"].items()):
        if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected):
            raise ValueError("invalid SHA-256 digest")
        try:
            results[name] = "ok" if digest(_file(root,name))==expected else "changed"
        except FileNotFoundError:
            results[name] = "missing"
        except (OSError,ValueError):
            results[name] = "unreadable_or_unsafe"
    return {"ok":all(v=="ok" for v in results.values()),"files":results}
