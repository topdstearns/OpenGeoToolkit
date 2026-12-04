"use strict";

const byId = (id) => document.getElementById(id);
const canvas = byId("plot");
const files = [null, null];
let view = "original";
let analysis = null;
let generation = 0;
let pending = null;

function demoFile(name, points) {
  return new File([JSON.stringify(points) + "\n"], name, {type: "application/json"});
}

function loadExample() {
  const kind = byId("scenario").value;
  const baseline = [[0, 0], [2, 1], [3, 3], [6, 3], [7, 5], [9, 4], [10, 6]];
  let second;
  if (kind === "reverse") {
    second = baseline.slice().reverse();
  } else if (kind === "detour") {
    second = [...baseline.slice(0, 3), [4, 6], ...baseline.slice(3)];
  } else {
    second = baseline.map(([x, y]) => [2 * x + 9, 2 * y + 3]);
  }
  files[0] = demoFile("baseline.json", baseline);
  files[1] = demoFile(kind + ".json", second);
  byId("reverse").checked = kind === "reverse";
  refresh();
}

function encodeFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    reader.onerror = () => reject(new Error("The selected file could not be read."));
    reader.readAsDataURL(file);
  });
}

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function setStatus(message, error = false) {
  byId("status").textContent = message;
  byId("status").classList.toggle("error", error);
}

function showCost(value) {
  if (value === 0) return "0";
  return value < 0.0001 ? value.toExponential(2) : Number(value.toPrecision(5)).toString();
}

function render() {
  const result = analysis?.receipt.result;
  byId("save-receipt").disabled = !analysis;
  byId("cost").textContent = result ? showCost(result.best_cost) : "—";
  byId("direction").textContent = result ? (result.best_direction === "reverse" ? "Reverse" : "Forward") : "—";
  byId("sample-result").textContent = result?.samples ?? "—";
  byId("original").setAttribute("aria-pressed", String(view === "original"));
  byId("aligned").setAttribute("aria-pressed", String(view === "aligned"));
  byId("units").textContent = view === "original" ? "Input coordinates" : "Fraction of route length";
  byId("view-note").textContent = view === "original"
    ? "Both routes share one coordinate frame. A circle marks the start of each route."
    : "Each route starts at zero and is scaled by its length. The overlay uses the direction shown below.";
  draw();
}

async function refresh() {
  const request = ++generation;
  pending?.abort();
  const controller = new AbortController();
  pending = controller;
  analysis = null;
  byId("name-a").textContent = files[0].name;
  byId("name-b").textContent = files[1].name;
  render();
  setStatus("Comparing routes…");
  try {
    if (files.some((file) => file.size > 1024 * 1024)) {
      throw new Error("Each route file must be at most 1 MiB.");
    }
    const samples = byId("samples").valueAsNumber;
    if (!Number.isInteger(samples) || samples < 2 || samples > 256) {
      throw new Error("Samples per route must be an integer from 2 to 256.");
    }
    const allowReverse = byId("reverse").checked;
    const [first, second] = await Promise.all(files.map(encodeFile));
    if (request !== generation) return;
    const response = await fetch("/api/compare", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({first, second, samples, allow_reverse: allowReverse}),
      signal: controller.signal,
    });
    const data = await response.json();
    if (request !== generation) return;
    if (!response.ok) throw new Error(data.error || "Comparison failed.");
    analysis = data;
    render();
    setStatus("Compared " + data.original[0].length + " points in Route A and " + data.original[1].length + " in Route B.");
  } catch (error) {
    if (request !== generation) return;
    setStatus(error instanceof TypeError ? "Cannot reach the local dashboard. Check that it is still running." : error.message, true);
  }
}

function axisLabel(value) {
  if (!Number.isFinite(value)) return "";
  if (value === 0) return "0";
  if (Math.abs(value) >= 1e5 || Math.abs(value) < 0.001) return value.toExponential(1);
  return Number(value.toPrecision(3)).toString();
}

function draw() {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  if (!analysis) {
    canvas.setAttribute("aria-label", "Waiting for two valid routes");
    return;
  }
  const routes = analysis[view];
  let magnitude = 0;
  for (const route of routes) {
    for (const [x, y] of route) magnitude = Math.max(magnitude, Math.abs(x), Math.abs(y));
  }
  // Scale extreme values before subtracting bounds or converting to pixels.
  const factor = magnitude > 1e150 || (magnitude > 0 && magnitude < 1e-150) ? magnitude : 1;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const route of routes) {
    for (const [x, y] of route) {
      minX = Math.min(minX, x / factor); maxX = Math.max(maxX, x / factor);
      minY = Math.min(minY, y / factor); maxY = Math.max(maxY, y / factor);
    }
  }
  const left = 51, top = 18, innerW = width - left - 15, innerH = height - top - 29;
  const units = 1.12 * Math.max((maxX - minX) / innerW, (maxY - minY) / innerH) || 1;
  const cx = minX + (maxX - minX) / 2, cy = minY + (maxY - minY) / 2;
  const px = (x) => left + innerW / 2 + (x / factor - cx) / units;
  const py = (y) => top + innerH / 2 - (y / factor - cy) / units;
  const gridLine = (x1, y1, x2, y2) => {
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  };
  ctx.font = "12px Consolas, monospace";
  ctx.fillStyle = "#4c626c";
  ctx.strokeStyle = "#dce6ea";
  ctx.lineWidth = 1;
  const columns = innerW > 500 ? 6 : 3;
  ctx.textAlign = "center";
  for (let i = 0; i <= columns; i++) {
    const x = left + innerW * i / columns;
    gridLine(x, top, x, top + innerH);
    ctx.fillText(axisLabel((cx + (x - left - innerW / 2) * units) * factor), x, height - 8);
  }
  ctx.textAlign = "right";
  for (let i = 0; i <= 4; i++) {
    const y = top + innerH * i / 4;
    gridLine(left, y, left + innerW, y);
    ctx.fillText(axisLabel((cy - (y - top - innerH / 2) * units) * factor), left - 7, y + 4);
  }
  routes.forEach((points, index) => {
    ctx.strokeStyle = index === 0 ? "#006b70" : "#ad491a";
    ctx.lineWidth = index === 0 ? 4 : 3;
    ctx.lineJoin = "round";
    ctx.setLineDash(index === 0 ? [] : [8, 5]);
    ctx.beginPath();
    points.forEach(([x, y], n) => {
      if (n === 0) ctx.moveTo(px(x), py(y));
      else ctx.lineTo(px(x), py(y));
    });
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(px(points[0][0]), py(points[0][1]), index === 0 ? 6 : 3, 0, 2 * Math.PI);
    ctx.fillStyle = "#f8fbfc";
    ctx.fill(); ctx.stroke();
  });
  canvas.setAttribute("aria-label", byId("units").textContent + " overlay. " + byId("view-note").textContent +
    " Best shape cost " + byId("cost").textContent + ", direction " + byId("direction").textContent + ".");
}

for (const [index, id] of ["a", "b"].entries()) {
  const picker = byId("file-" + id);
  const slot = picker.closest(".file-slot");
  function choose(file) {
    if (!file) return;
    files[index] = file;
    byId("scenario").value = "custom";
    refresh();
  }
  picker.addEventListener("change", () => { choose(picker.files[0]); picker.value = ""; });
  slot.addEventListener("dragover", (event) => { event.preventDefault(); slot.classList.add("drag"); });
  slot.addEventListener("dragleave", () => slot.classList.remove("drag"));
  slot.addEventListener("drop", (event) => {
    event.preventDefault();
    slot.classList.remove("drag");
    choose(event.dataTransfer.files[0]);
  });
  byId("save-" + id).addEventListener("click", () => download(files[index], files[index].name));
}
for (const mode of ["original", "aligned"]) {
  byId(mode).addEventListener("click", () => { view = mode; render(); });
}
byId("save-receipt").addEventListener("click", () => {
  if (analysis) download(new Blob([JSON.stringify(analysis.receipt, null, 2) + "\n"],
    {type: "application/json"}), "comparison-receipt.json");
});
byId("scenario").addEventListener("change", loadExample);
byId("samples").addEventListener("input", refresh);
byId("reverse").addEventListener("change", refresh);
new ResizeObserver(draw).observe(canvas);
loadExample();
