"""Build the static browser demo with pinned public artifacts and synthetic routes."""

import argparse
import hashlib
import io
from pathlib import Path
import shutil
import tarfile
from urllib.request import urlopen
import zipfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PYODIDE = (
    "https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz",
    "9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb",
)
WHEELS = {
    "engine": (
        "https://github.com/topdstearns/OpenGeoToolkit/releases/download/v0.4.0/opengeotoolkit-0.4.0-py3-none-any.whl",
        "9539e46c6693319870170fa4fe88ae1d22c80088a4ba0e54425080311a74badb",
    ),
    "geodesy": (
        "https://files.pythonhosted.org/packages/31/b3/802576f2ea5dcb48501bb162e4c7b7b3ca5654a42b2c968ef98a797a4c79/geographiclib-2.1-py3-none-any.whl",
        "e2a873b9b9e7fc38721ad73d5f4e6c9ed140d428a339970f505c07056997d40b",
    ),
    "gpxpy": (
        "https://files.pythonhosted.org/packages/44/9f/62df6c1e52462bdd04275b36cec49efa9e8af7e7b834499eb288f73dcfbc/gpxpy-1.6.2-py3-none-any.whl",
        "289bc2d80f116c988d0a1e763fda22838f83005573ece2bbc6521817b26fb40a",
    ),
}
REVIEW_MODULES = {
    "gpxpy_proposal.py": (
        "https://raw.githubusercontent.com/tkrajina/gpxpy/211440a53097712ee6ccfaa4d4f052baaaf60421/gpxpy/geo.py",
        "1d2461b77f2e45bd06aa5e039826beb72ce1a543104cf5fe7ab2a0b71d06087e",
    ),
    "gpxpy_correction.py": (
        "https://raw.githubusercontent.com/topdstearns/gpxpy/f0e2a8d569d5938ce9b377f8d7dd9529a35a7ac6/gpxpy/geo.py",
        "1ea988d3255ec6e9edbe3d1d649b66943fbdf0f6b466eaae2dbc60bd8230aead",
    ),
}
NOTICES = {
    "Pyodide 314.0.8": (
        "https://raw.githubusercontent.com/pyodide/pyodide/314.0.8/LICENSE",
        "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5",
    ),
    "CPython 3.14.2": (
        "https://raw.githubusercontent.com/python/cpython/v3.14.2/LICENSE",
        "b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231",
    ),
    "Emscripten 5.0.3": (
        "https://raw.githubusercontent.com/emscripten-core/emscripten/5.0.3/LICENSE",
        "620a78084fc7ca97c0b5dea9abf891f3ffcadfdbf305276f099c9c4e12fc1d86",
    ),
}
EXAMPLES = (
    "fixtures/gpx-duplicates/routes/straight-1km.gpx", "examples/recording-gap.geojson",
    "examples/dateline-track.gpx", "examples/dateline-gap.geojson",
)


def download(url, digest):
    with urlopen(url, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {url}")
    return data


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Choose an empty output directory")
    runtime = output / "runtime"
    runtime.mkdir()
    for name in ("index.html", "style.css", "app.js", "worker.js", "compare.py"):
        shutil.copyfile(HERE / name, output / name)
    examples = output / "examples"
    examples.mkdir()
    for relative in EXAMPLES:
        shutil.copyfile(ROOT / relative, examples / Path(relative).name)
    with tarfile.open(fileobj=io.BytesIO(download(*PYODIDE))) as archive:
        for name in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
            (runtime / name).write_bytes(archive.extractfile("package/" + name).read())

    notices = ["OpenGeoToolkit browser demo\n"
               "Source: https://github.com/topdstearns/OpenGeoToolkit/tree/main/demo\n"
               "Runtime source: https://github.com/pyodide/pyodide/tree/314.0.8\n"
               "Python source and incorporated software: https://github.com/python/cpython/tree/v3.14.2\n"
               "https://docs.python.org/3.14/license.html\n"
               "Emscripten source: https://github.com/emscripten-core/emscripten/tree/5.0.3"]
    for name, spec in WHEELS.items():
        data = download(*spec)
        (runtime / (name + ".whl")).write_bytes(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in archive.namelist():
                if Path(member).stem.upper() in {"LICENSE", "NOTICE", "COPYING"}:
                    notices.append(f"{member}\n{spec[0]}\n\n" + archive.read(member).decode("utf-8"))
    for name, spec in REVIEW_MODULES.items():
        (runtime / name).write_bytes(download(*spec))
        notices.append(f"{name} is the unmodified gpxpy geo.py from {spec[0]}.\n"
                       "See the included gpxpy Apache License 2.0 and NOTICE above.")
    for title, spec in NOTICES.items():
        notices.append(f"{title}\n{spec[0]}\n\n" + download(*spec).decode("utf-8"))
    (output / "notices.txt").write_text("\n\n".join(notices), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="empty directory for the static site")
    build(parser.parse_args().output)
