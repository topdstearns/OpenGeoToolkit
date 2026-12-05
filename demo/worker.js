import { loadPyodide } from "./runtime/pyodide.mjs";

async function readAsset(path) {
  const response = await fetch(new URL(path, self.location.href));
  if (!response.ok) throw new Error("Could not load " + path);
  return new Uint8Array(await response.arrayBuffer());
}

const wheels = ["engine.whl", "geodesy.whl", "gpxpy.whl"];
const revisions = ["gpxpy_proposal.py", "gpxpy_correction.py"];
const examples = ["straight-1km.gpx", "recording-gap.geojson", "dateline-track.gpx", "dateline-gap.geojson"];
const assets = [...[...wheels, ...revisions].map(name => "runtime/" + name),
                ...examples.map(name => "examples/" + name), "compare.py"];

async function start() {
  const [py, files] = await Promise.all([
    loadPyodide({ indexURL: new URL("./runtime/", self.location.href).href }),
    Promise.all(assets.map(readAsset)),
  ]);
  py.FS.mkdir("/demo");
  for (const [i, name] of assets.entries()) {
    py.FS.writeFile("/demo/" + name.split("/").pop(), files[i]);
  }
  py.runPython(`import sys
sys.path[:0] = ["/demo", "/demo/engine.whl", "/demo/geodesy.whl", "/demo/gpxpy.whl"]
from compare import run_case`);
  const compare = py.globals.get("run_case");
  self.onmessage = ({ data }) => {
    const paths = [];
    try {
      for (const [i, file] of (data.files || []).entries()) {
        if (!["gpx", "geojson", "json"].includes(file.ext)) throw new Error("Unsupported file type");
        const path = "/demo/input-" + i + "." + file.ext;
        paths.push(path);
        py.FS.writeFile(path, new Uint8Array(file.bytes));
      }
      const result = compare(data.case, data.revision, paths[0] || "", paths[1] || "", data.radius, data.minimum,
                             data.geodesic, data.ignore);
      self.postMessage(JSON.parse(result));
    } catch {
      self.postMessage({ error: "The comparison could not finish. Try a smaller file or reset the reader." });
    } finally {
      for (const path of paths) {
        if (py.FS.analyzePath(path).exists) py.FS.unlink(path);
      }
    }
  };
  self.postMessage({ ready: true });
}

start().catch(error => {
  console.error("Route reader startup failed", error);
  self.postMessage({ startupError: true });
});
