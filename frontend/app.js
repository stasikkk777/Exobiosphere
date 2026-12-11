const byId = (id) => document.getElementById(id);
const form = byId("setup-form");
const scenarioPicker = byId("scenario");
const runButton = byId("run");
const filter = byId("filter");
const limitFields = [...form.querySelectorAll('input[type="number"]')];
const numberFormat = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
const compactFormat = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const format = (value) => numberFormat.format(value);
const resources = [
  ["mass_kg", "Mass", "kg"],
  ["energy_wh", "Energy", "Wh"],
  ["duration_min", "Duration", "min"],
  ["peak_w", "Peak power", "W"],
];
const methods = [
  ["exact", "Exact search", "exact"],
  ["first_come", "First-come", "first"],
];

let presets;
let shownResult;
let shownQuery;
let activeRequest;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function fetchJson(url, signal) {
  let response;
  try {
    response = await fetch(url, { signal });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Could not reach the dashboard server. Check that it is running.");
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.error ?? "The server could not complete the request.");
  }
  return response.json();
}

function feedback(message = "", tone = "") {
  byId("feedback").textContent = message;
  byId("feedback").dataset.tone = tone;
}

function queryFromForm() {
  const query = new URLSearchParams({ scenario: scenarioPicker.value });
  for (const field of limitFields) query.set(field.name, field.valueAsNumber);
  return query.toString();
}

function updateLocation() {
  const url = new URL(location.href);
  url.search = shownQuery;
  if (filter.value !== "all") url.searchParams.set("filter", filter.value);
  history.replaceState(null, "", url);
}

function applyPreset(preset) {
  scenarioPicker.value = preset.name;
  for (const field of limitFields) field.value = preset.budget[field.name];
}

function showPendingEdits() {
  if (shownQuery === queryFromForm()) feedback();
  else feedback("Run the comparison to apply these limits.");
}

function usePreset() {
  applyPreset(presets.find((preset) => preset.name === scenarioPicker.value));
  runComparison();
}

function renderTimeline(result) {
  const assaysById = new Map(result.assays.map((assay) => [assay.id, assay]));
  const timeWindow = result.budget.duration_min;
  byId("time-window").textContent = `${format(timeWindow)} min window`;

  for (const [key, label, style] of methods) {
    const track = byId(`${style}-track`);
    const timings = byId(`${style}-timings`);
    const descriptions = [];
    let start = 0;
    track.replaceChildren();
    timings.replaceChildren();
    for (const id of result[key].selected_ids) {
      const duration = assaysById.get(id).duration_min;
      const end = start + duration;
      const segment = element("span", "segment");
      const description = `${id} from minute ${format(start)} to ${format(end)}`;
      segment.style.setProperty("--share", `${duration / timeWindow * 100}%`);
      segment.title = description;
      segment.append(element("span", "segment-label numeric", id));
      track.append(segment);
      descriptions.push(description);
      timings.append(element("dt", "numeric", id),
        element("dd", "numeric", `${format(start)}–${format(end)} min`));
      start = end;
    }
    if (!descriptions.length) {
      track.append(element("span", "idle", "No assays scheduled"));
      timings.append(element("dt", "", "Scheduled"), element("dd", "", "None"));
    }
    if (start > 0 && start < timeWindow) {
      const idle = element("span", "idle remaining", "Idle");
      idle.title = `${format(timeWindow - start)} min idle`;
      track.append(idle);
    }
    track.setAttribute("aria-label", `${label}. ${descriptions.join(", ") || "No assays scheduled"}.`);
  }

  const ticks = [0];
  if (timeWindow > 0) {
    const step = Math.max(1, Math.round(timeWindow / 20) * 5);
    for (let tick = step; tick < timeWindow * 0.88; tick += step) ticks.push(tick);
    ticks.push(timeWindow);
  }
  const axis = byId("timeline-axis");
  axis.replaceChildren();
  for (const tick of ticks) {
    const marker = element("span", "", timeWindow < 10000 ? format(tick) : compactFormat.format(tick));
    marker.style.setProperty("--position", `${timeWindow ? tick / timeWindow * 100 : 0}%`);
    axis.append(marker);
  }
}

function renderResources(result) {
  const readings = byId("resources");
  readings.replaceChildren();
  for (const [key, label, unit] of resources) {
    const limit = result.budget[key];
    const reading = element("div", "resource-item");
    reading.append(element("h3", "", label));
    for (const [method, methodLabel, style] of methods) {
      const used = result[method].used[key];
      const line = element("div", `usage-line ${style}`);
      const meter = element("span", "meter");
      meter.style.setProperty("--share", `${limit ? used / limit * 100 : 0}%`);
      meter.setAttribute("aria-hidden", "true");
      line.append(element("span", "visually-hidden", `${methodLabel} uses`), meter,
        element("span", "numeric", `${format(used)} / ${format(limit)} ${unit}`));
      reading.append(line);
    }
    readings.append(reading);
  }
  byId("resource-legend").hidden = false;
  readings.hidden = false;
}

function selectionCell(selected, style) {
  const cell = element("td", "selection");
  const label = element("span", selected ? `selection-label ${style}` : "muted",
    selected ? "Scheduled" : "—");
  if (!selected) {
    label.setAttribute("aria-hidden", "true");
    cell.append(element("span", "visually-hidden", "Not scheduled"));
  }
  cell.append(label);
  return cell;
}

function renderQueue() {
  const { assays, exact, first_come: first } = shownResult;
  const filterBy = shownResult[filter.value]?.selected_ids;
  const visible = filterBy ? assays.filter((assay) => filterBy.includes(assay.id)) : assays;
  const rows = byId("assay-rows");
  rows.replaceChildren();
  for (const assay of visible) {
    const row = element("tr");
    const id = element("th", "numeric", assay.id);
    id.scope = "row";
    row.append(id, selectionCell(exact.selected_ids.includes(assay.id), "exact"),
      selectionCell(first.selected_ids.includes(assay.id), "first"));
    for (const [key] of resources) row.append(element("td", "numeric", format(assay[key])));
    rows.append(row);
  }
  byId("queue-summary").textContent = filterBy
    ? `Showing ${format(visible.length)} of ${format(assays.length)} assays`
    : `${format(assays.length)} assays in input order`;
  byId("assay-table").hidden = visible.length === 0;
  byId("queue-empty").hidden = visible.length !== 0;
  byId("filter-wrap").hidden = false;
}

function renderComparison(result, query) {
  shownResult = result;
  shownQuery = query;
  const candidateCount = result.assays.length;
  byId("result-summary").textContent = `${result.scenario} / ${format(candidateCount)} candidate ${candidateCount === 1 ? "assay" : "assays"}`;
  const exactCount = result.exact.selected_ids.length;
  const firstCount = result.first_come.selected_ids.length;
  for (const [count, id] of [[exactCount, "exact-count"], [firstCount, "first-count"]]) {
    const score = byId(id);
    score.textContent = format(count);
    score.nextElementSibling.textContent = count === 1 ? "assay" : "assays";
  }
  const gain = exactCount - firstCount;
  byId("delta").textContent = gain ? `+${format(gain)} ${gain === 1 ? "assay" : "assays"}` : "Same count";
  byId("shuffle-summary").textContent = `Median ${format(result.shuffles.median)} / Range ${format(result.shuffles.min)}–${format(result.shuffles.max)}`;
  byId("export").href = `/api/compare.csv?${query}`;
  byId("export").hidden = false;
  byId("comparison-data").hidden = false;
  renderTimeline(result);
  renderResources(result);
  renderQueue();
  updateLocation();
}

async function runComparison() {
  if (!form.reportValidity()) return;
  const query = queryFromForm();
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;
  byId("compare").setAttribute("aria-busy", "true");
  byId("loading").hidden = Boolean(shownResult);
  runButton.setAttribute("aria-disabled", "true");
  byId("run-label").textContent = "Running…";
  feedback("Comparing schedules…");
  try {
    const result = await fetchJson(`/api/compare?${query}`, request.signal);
    if (activeRequest !== request) return;
    renderComparison(result, query);
    if (queryFromForm() === query) {
      feedback("Comparison complete.");
    } else {
      showPendingEdits();
    }
  } catch (error) {
    if (activeRequest !== request) return;
    feedback(error.message, "error");
    if (!shownResult) byId("result-summary").textContent = "Comparison unavailable";
  } finally {
    if (activeRequest === request) {
      activeRequest = null;
      byId("compare").setAttribute("aria-busy", "false");
      byId("loading").hidden = true;
      runButton.removeAttribute("aria-disabled");
      byId("run-label").textContent = "Run comparison";
    }
  }
}

async function initialize() {
  const params = new URLSearchParams(location.search);
  byId("retry").hidden = true;
  byId("loading").hidden = false;
  byId("compare").setAttribute("aria-busy", "true");
  feedback("Loading scenarios…");
  try {
    ({ scenarios: presets } = await fetchJson("/api/scenarios"));
    if (!presets.length) throw new Error("Add a scenario to scenarios.csv and restart the server.");
    scenarioPicker.replaceChildren(...presets.map((preset) => new Option(preset.name, preset.name)));
    const requested = presets.find((preset) => preset.name === params.get("scenario"));
    applyPreset(requested ?? presets.find((preset) => preset.name === "Nominal") ?? presets[0]);
    if (requested) {
      for (const field of limitFields) {
        const value = params.get(field.name);
        if (value !== null && /^[0-9]+$/.test(value) && Number.isSafeInteger(Number(value))) {
          field.value = Number(value);
        }
      }
    }
    if ([...filter.options].some((option) => option.value === params.get("filter"))) {
      filter.value = params.get("filter");
    }
    byId("controls").disabled = false;
    await runComparison();
  } catch (error) {
    feedback(error.message, "error");
    byId("loading").hidden = true;
    byId("compare").setAttribute("aria-busy", "false");
    byId("result-summary").textContent = "Scenarios unavailable";
    byId("retry").hidden = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!activeRequest) runComparison();
});
form.addEventListener("input", (event) => {
  if (event.target.type === "number") showPendingEdits();
});
scenarioPicker.addEventListener("change", usePreset);
byId("reset").addEventListener("click", usePreset);
byId("retry").addEventListener("click", initialize);
filter.addEventListener("change", () => {
  renderQueue();
  updateLocation();
});

initialize();
