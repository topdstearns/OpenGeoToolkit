const byId = id => document.getElementById(id);
const fields = byId("fields");
const scenario = byId("scenario");
const reset = byId("reset");
const inputs = [byId("first-file"), byId("second-file")];
const cases = {
  gap: { radius: 25, minimum: 90, model: "regional",
    text: "A continuous one-kilometre track and an export with its middle section missing." },
  turnaround: { radius: 10, minimum: 100, model: "regional",
    text: "gpxpy 1.6.2 simplifies a synthetic out-and-back track here using a 10 m tolerance." },
  bend: { radius: 10, minimum: 100, model: "regional",
    text: "Run two gpxpy revisions on four synthetic vertices. Vertex 2 bends 12.26 m to the side. Vertex 3 overshoots the end by 7.81 m. The simplifier uses a 10 m tolerance." },
  dateline: { radius: 25, minimum: 99, model: "geodesic",
    text: "A 2,004 km equatorial track and a two-part export that stops on each side of the dateline." },
  custom: { radius: 25, minimum: 90, model: "regional",
    text: "Use the worldwide model for long routes. Both files must use WGS84 longitude and latitude." },
};
let worker;
let ready = false;
let busy = false;
let report = null;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function say(message, decision = "") {
  const status = byId("status");
  status.textContent = message;
  status.dataset.decision = decision;
}

function clearResult() {
  report = null;
  byId("results").hidden = true;
}

function controls() {
  fields.disabled = !ready || busy;
  byId("compare").disabled = scenario.value === "custom" && inputs.some(input => !input.files.length);
  byId("report-panel").setAttribute("aria-busy", String(!ready || busy));
}

function selectCase() {
  const id = scenario.value;
  const sample = cases[id];
  byId("model").value = sample.model;
  byId("radius").value = sample.radius;
  byId("minimum").value = sample.minimum;
  byId("ignore").checked = false;
  byId("description").textContent = sample.text;
  byId("revision-field").hidden = id !== "bend";
  byId("revision").value = "proposal";
  if (id === "turnaround" || id === "bend") {
    const link = node("a", id === "turnaround" ? "Read the upstream report." : "Read the upstream review.");
    link.href = id === "turnaround" ? "https://github.com/tkrajina/gpxpy/issues/327"
                                    : "https://github.com/tkrajina/gpxpy/pull/328#issuecomment-7426938460";
    byId("description").append(" ", link);
  }
  byId("file-fields").hidden = id !== "custom";
  if (id !== "custom") inputs.forEach(input => { input.value = ""; });
  clearResult();
  controls();
}

const number = (n, digits = 2) => n.toLocaleString("en-US", { maximumFractionDigits: digits });

function direction(title, side) {
  const low = (side.lower || side).fraction * 100;
  const high = (side.upper || side).fraction * 100;
  const value = high === low ? number(low) + "%" : number(low, 4) + "–" + number(high, 4) + "%";
  const section = node("div");
  const heading = node("div", undefined, "row");
  heading.append(node("h4", title), node("span", value, "percent"));
  const bar = node("progress");
  bar.max = 100;
  bar.value = low;
  bar.setAttribute("aria-label", title + " minimum measured coverage");
  section.append(heading, bar, node("p", number(side.length_m) + " m total length", "length"));
  return section;
}

function showGaps(data) {
  const bounded = Boolean(data.first.upper);
  byId("gaps-title").textContent = bounded ? "Confirmed gaps" : "Gaps along each route";
  byId("gap-note").textContent = bounded
    ? "Distances start at the beginning of each part. The JSON also includes the widest possible gap intervals."
    : "Start and end are distances from the beginning of that part.";
  const area = byId("gaps");
  area.replaceChildren();
  let count = 0;
  const table = node("table");
  const header = table.createTHead().insertRow();
  for (const label of ["Route", "Part", "Start (m)", "End (m)"]) {
    const th = node("th", label);
    th.scope = "col";
    header.append(th);
  }
  const body = table.createTBody();
  for (const [title, side] of [["Original", data.first], ["Export", data.second]]) {
    for (const gap of (side.upper || side).gaps) {
      if (count++ >= 30) continue;
      const row = body.insertRow();
      for (const cell of [title, gap.part, number(gap.start_m), number(gap.end_m)]) row.insertCell().textContent = cell;
    }
  }
  if (count) area.append(table);
  else area.append(node("p", bounded ? "There are no confirmed gaps at this radius." : "There are no gaps at this radius."));
  if (count > 30) area.append(node("p", "Showing the first 30 of " + count + " gaps. Save the JSON for the full list.", "context"));
}

function showResult(data, kept) {
  report = data;
  const decision = data.decision || (data.ok ? "pass" : "fail");
  const threshold = number(data.min_fraction * 100, 4) + "%";
  const messages = {
    pass: "Both directions meet the " + threshold + " coverage requirement.",
    fail: "Coverage falls below " + threshold + " in at least one direction.",
    indeterminate: "The uncertainty bounds cross " + threshold + ". The result is indeterminate.",
  };
  say(messages[decision], decision);
  byId("vertices").hidden = !kept;
  if (kept) byId("vertices").textContent = "The simplifier kept vertices " + kept.join(", ") + " of the four original vertices.";
  byId("pairs").replaceChildren(direction("Original following export", data.first),
                                direction("Export following original", data.second));
  showGaps(data);
  byId("results").hidden = false;
}

async function compare() {
  if (!ready || busy || !byId("settings").reportValidity()) return;
  clearResult();
  const radius = byId("radius").valueAsNumber;
  if (!(radius > 0)) {
    say("Enter a radius greater than zero.", "error");
    return;
  }
  const job = { case: scenario.value, radius, minimum: byId("minimum").valueAsNumber / 100,
                revision: byId("revision").value, geodesic: byId("model").value === "geodesic",
                ignore: byId("ignore").checked };
  const instance = worker;
  busy = true;
  reset.hidden = false;
  reset.textContent = "Cancel comparison";
  controls();
  say("Comparing on this device…");
  try {
    const transfers = [];
    if (job.case === "custom") {
      const selected = inputs.map(input => input.files[0]);
      if (selected.some(file => !file || !/\.(gpx|geojson|json)$/i.test(file.name)))
        throw new Error("Select two GPX or GeoJSON files.");
      if (selected.some(file => file.size > 8 * 1024 * 1024))
        throw new Error("Each file must be 8 MiB or smaller.");
      job.files = [];
      for (const file of selected) {
        const bytes = await file.arrayBuffer();
        job.files.push({ ext: file.name.split(".").pop().toLowerCase(), bytes });
        transfers.push(bytes);
      }
    }
    if (instance === worker) instance.postMessage(job, transfers);
  } catch (error) {
    if (instance !== worker) return;
    busy = false;
    reset.hidden = true;
    controls();
    say(error.message || "Could not read the selected files.", "error");
  }
}

function start(autoRun) {
  if (worker) worker.terminate();
  ready = false;
  busy = false;
  reset.hidden = true;
  clearResult();
  controls();
  say("Loading the route reader…");
  const failed = () => {
    ready = false;
    busy = false;
    controls();
    byId("report-panel").setAttribute("aria-busy", "false");
    reset.textContent = "Retry loading";
    reset.hidden = false;
    say("The reader could not load. Check your connection and use a current browser with WebAssembly.", "error");
  };
  try {
    const next = new Worker("worker.js", { type: "module" });
    worker = next;
    next.onerror = () => { if (worker === next) failed(); };
    next.onmessage = ({ data }) => {
      if (worker !== next) return;
      if (data.startupError) { failed(); return; }
      if (data.ready) {
        ready = true;
        controls();
        if (autoRun && scenario.value !== "custom") compare();
        else say(scenario.value === "custom" ? "Select two files and compare routes." : "Ready to compare.");
        return;
      }
      busy = false;
      reset.hidden = true;
      controls();
      if (data.report) showResult(data.report, data.kept);
      else say(data.error, "error");
    };
  } catch { failed(); }
}

scenario.addEventListener("change", () => {
  history.replaceState(null, "", "#" + scenario.value);
  selectCase();
  if (scenario.value !== "custom") compare();
  else say("Select two files and compare routes.");
});
byId("revision").addEventListener("change", compare);
byId("settings").addEventListener("input", event => {
  if (event.target === scenario) return;
  clearResult();
  controls();
  say("Compare routes to update the report.");
});
byId("settings").addEventListener("submit", event => { event.preventDefault(); compare(); });
reset.addEventListener("click", () => start(false));
byId("download").addEventListener("click", () => {
  if (!report) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2) + "\n"], { type: "application/json" }));
  const link = node("a");
  link.href = url;
  link.download = "route-coverage.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

const initial = window.location.hash.slice(1);
if (Object.hasOwn(cases, initial)) scenario.value = initial;
selectCase();
start(true);
