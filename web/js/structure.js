// a–e–i plots page (structure.html): every object's a, e and i, filtered and counted in the browser.
import { fetchGzipBytes, fetchGzipLines, fetchJSON, findObject, loadNames } from "./data.js";
import { axis, colors, compact, layout } from "./charts.js";
import { displayDesignation } from "./designations.js";
import { fillTable, formatHttpDate, formatInt, initLayout } from "./layout.js";
import { elementsOf } from "./orbit.js";
import { formatMB, isLoopback } from "./update.js";
import {
  brightest, cellEdges, contains, countBy, csvChunks, density, eOf, hOf, iOf, inView, makeCatalogue, ONLY,
  PERIHELION_LINES, perihelionCurve, perihelionExit, PLANETS, PRESETS, parseState, presetFor, presetView, RESONANCES, rowHref,
  rowLabel, SECTION_NAMES, selectRows, serializeState, showsPerihelionLine, uOf, logTicks, PLANET_LABEL_ORDER,
} from "./elements.js";

initLayout();

const POINT_LIMIT = 4000; // with this many objects in view or fewer, draw each one
const CELL_PX = 3; // density cell size on screen
const TYPE_ORDER = [1, 2, 3, 4, 5, 6, 0, 7, 8, 9, 10];
const TOP = [0.535, 1];
const BOTTOM = [0, 0.465];
const MARGIN = { l: 92, r: 20, t: 50, b: 74 };
// Text sizes in the plots: tick labels, axis titles, reference labels, planet names, the marked object.
const FONT = { tick: 17, title: 18, label: 16, planet: 17, mark: 18, hover: 16 };
const CONFIG = { displayModeBar: false, responsive: false, doubleClick: false, scrollZoom: false, showTips: false };

const $ = (id) => document.getElementById(id);
const chart = $("aei-chart");

const state = parseState(location.search);
let lastPreset = state.view.preset ?? "inner";
let index = null;
let cat = null;
let totals = null;
let names = null;
let keys = null;
let keysPromise = null;
let rows = null; // pass the filters
let visible = null; // pass the filters and lie inside the view
let mark = null; // { id, label, a, e, i }
let bound = false;

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)));
const escapeHtml = (text) => String(text).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
const typeLabel = (code) => cat.orbitTypes[code] ?? `Undefined value ${code}`;

function cssColor(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function ensureKeys() {
  keysPromise ??= fetchGzipLines(index.keys).then((lines) => (keys = lines)).catch((error) => {
    keysPromise = null;
    throw error;
  });
  return keysPromise;
}

const hasUnnumbered = (list) => list.length > 0 && list[list.length - 1] >= cat.numbered; // rows stay in order

// ---- Controls ----

function summaryText(picked, labels) {
  if (picked === null) return "All";
  if (picked.length === 0) return "None";
  if (picked.length === 1) return labels.get(picked[0]) ?? "1 chosen";
  return `${picked.length} of ${labels.size}`;
}

function buildChecklist(details, key, items) {
  const fieldset = details.querySelector(".checklist");
  const labels = new Map(items.map(([value, label]) => [value, label]));
  for (const [value, label, count] of items) {
    const row = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.value = String(value);
    const text = document.createElement("span");
    text.textContent = label;
    const number = document.createElement("span");
    number.className = "count";
    number.textContent = compact(count);
    row.append(box, text, number);
    fieldset.append(row);
  }
  const all = items.map(([value]) => value);
  fieldset.addEventListener("change", () => {
    const picked = [...fieldset.querySelectorAll("input:checked")].map((box) => Number(box.value));
    state[key] = picked.length === all.length ? null : picked;
    apply({ refilter: true });
  });
  details.querySelector('[data-pick="all"]').addEventListener("click", () => { state[key] = null; apply({ refilter: true }); });
  details.querySelector('[data-pick="none"]').addEventListener("click", () => { state[key] = []; apply({ refilter: true }); });
  return { labels, sync() {
    for (const box of fieldset.querySelectorAll("input")) box.checked = state[key] === null || state[key].includes(Number(box.value));
    $(`${details.id}-value`).textContent = summaryText(state[key], labels);
  } };
}

let checklists = [];

function syncControls() {
  const view = $("f-view");
  view.value = state.view.preset ?? "custom";
  view.querySelector('option[value="custom"]').hidden = Boolean(state.view.preset);
  for (const list of checklists) list.sync();
  $("f-only").value = state.only;
  $("f-u").value = state.u === null ? "" : String(state.u);
  for (const [id, k] of [["f-hmin", 0], ["f-hmax", 1]]) {
    const input = $(id);
    if (document.activeElement !== input) input.value = state.h[k] === null ? "" : String(state.h[k]);
  }
  $("f-refs").checked = state.refs;
  $("mark-clear").hidden = !state.mark;
}

function initControls() {
  checklists = [
    buildChecklist($("f-types"), "types", TYPE_ORDER.filter((code) => cat.orbitTypes[code])
      .map((code) => [code, typeLabel(code), totals.types[code]])),
    buildChecklist($("f-sections"), "sections", SECTION_NAMES.map((label, code) => [code, label, totals.sections[code]])),
  ];
  const only = $("f-only");
  for (const [value, label] of Object.entries(ONLY)) only.add(new Option(label, value));
  only.addEventListener("change", () => { state.only = only.value; apply({ refilter: true }); });
  $("f-u").addEventListener("change", (event) => {
    state.u = event.target.value === "" ? null : Number(event.target.value);
    apply({ refilter: true });
  });
  for (const [id, k] of [["f-hmin", 0], ["f-hmax", 1]]) {
    const input = $(id);
    input.addEventListener("change", () => {
      const value = input.value.trim() === "" ? null : Number(input.value);
      state.h = state.h.map((v, j) => (j === k ? (Number.isFinite(value) ? value : null) : v));
      apply({ refilter: true });
    });
  }
  $("f-view").addEventListener("change", (event) => {
    if (!PRESETS[event.target.value]) return;
    lastPreset = event.target.value;
    state.view = presetView(lastPreset);
    apply();
  });
  $("f-reset").addEventListener("click", () => {
    Object.assign(state, { types: null, sections: null, only: "", h: [null, null], u: null });
    apply({ refilter: true });
  });
  $("filters").addEventListener("submit", (event) => event.preventDefault());
  $("f-refs").addEventListener("change", (event) => { state.refs = event.target.checked; apply(); });
  $("view-reset").addEventListener("click", resetZoom);
  $("csv-download").addEventListener("click", downloadCsv);
  $("mark-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = $("mark-input").value.trim();
    if (text) setMark(text);
  });
  $("mark-clear").addEventListener("click", () => {
    state.mark = null;
    mark = null;
    $("mark-input").value = "";
    $("mark-message").textContent = "";
    apply();
  });

  // Close an open dropdown on a click elsewhere or on Escape.
  document.addEventListener("click", (event) => {
    for (const details of document.querySelectorAll("details.dropdown[open]")) {
      if (!details.contains(event.target)) details.open = false;
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    for (const details of document.querySelectorAll("details.dropdown[open]")) {
      details.open = false;
      details.querySelector("summary").focus();
    }
  });
  for (const element of $("filters").elements) element.disabled = false;
}

function resetZoom() {
  state.view = presetView(state.view.preset ?? lastPreset);
  apply();
}

// ---- The marked object ----

/** { mark } for an object found by number, name or designation, or { error }. */
async function resolveMark(text) {
  const record = await findObject(text);
  if (!record) return { error: `No object matches “${text}”. Try a number such as 433, a name or a designation such as 2013 RY194.` };
  const { a, e, i } = elementsOf(record);
  const label = record.readable || displayDesignation(record.key || record.packed);
  if (![a, e, i].every(Number.isFinite)) return { error: `${label} has no complete set of elements to plot.` };
  return { mark: { id: record.number || record.key, label, a, e, i } };
}

const markText = (m) => `Marked ${m.label}: a ${m.a.toFixed(3)} au, e ${m.e.toFixed(3)}, i ${m.i.toFixed(2)}°.`;

/**
 * Mark an object. chooseView: "best" opens the most detailed view that shows it, "if-outside" does so
 * only when the current view does not show it, "keep" leaves the view alone.
 */
async function setMark(text, { chooseView = "if-outside" } = {}) {
  const message = $("mark-message");
  message.textContent = `Looking up “${text}”…`;
  let found;
  try {
    found = await resolveMark(text);
  } catch (error) {
    found = { error: `The object could not be looked up (${error.message}).` };
  }
  if (found.error) {
    message.textContent = found.error;
    if (!cat) state.mark = null;
    return;
  }
  mark = found.mark;
  state.mark = mark.id;
  $("mark-input").value = "";
  const fits = contains(state.view, mark.a, mark.e, mark.i);
  if (chooseView === "best" || (chooseView === "if-outside" && !fits)) {
    lastPreset = presetFor(mark.a, mark.e, mark.i);
    state.view = presetView(lastPreset);
  }
  message.textContent = markText(mark) + (fits || chooseView !== "keep" ? "" : " It lies outside the plotted ranges.");
  apply();
}

// ---- Drawing ----

function plotSize() {
  const rect = chart.getBoundingClientRect();
  const width = Math.max(320, Math.round(rect.width || 900));
  const height = Math.max(420, Math.round(rect.height || 720));
  const plotW = width - MARGIN.l - MARGIN.r;
  const panelH = (height - MARGIN.t - MARGIN.b) * (TOP[1] - TOP[0]);
  return { width, height, plotW, panelH };
}

const xValue = (a) => (state.view.log ? Math.log10(a) : a);
const fromX = (x) => (state.view.log ? 10 ** x : x);

function densityTraces(c, size) {
  const view = state.view;
  const nx = Math.max(40, Math.min(480, Math.round(size.plotW / CELL_PX)));
  const ny = Math.max(30, Math.min(200, Math.round(size.panelH / CELL_PX)));
  const grid = density(cat, visible, view, nx, ny);
  const x = cellEdges(view.a, nx, view.log);
  const panel = (counts, yRange, yaxis, yText) => {
    const z = [];
    const custom = [];
    for (let row = 0; row < ny; row++) {
      const zRow = new Array(nx);
      const cRow = new Array(nx);
      for (let col = 0; col < nx; col++) {
        const count = counts[row * nx + col];
        zRow[col] = count ? Math.log10(count) : null;
        cRow[col] = count === 1 ? "1 object" : count ? `${count.toLocaleString("en-US")} objects` : "";
      }
      z.push(zRow);
      custom.push(cRow);
    }
    return {
      type: "heatmap", x, y: cellEdges(yRange, ny), z, customdata: custom, xaxis: "x", yaxis,
      coloraxis: "coloraxis", zsmooth: false, hoverongaps: false, meta: "density",
      hovertemplate: `<b>%{customdata}</b><br>a %{x:.3f} au · ${yText}<extra></extra>`,
    };
  };
  return {
    traces: [panel(grid.ae, view.e, "y", "e %{y:.3f}"), panel(grid.ai, view.i, "y2", "i %{y:.1f}°")],
    max: grid.max,
  };
}

function pointTraces(c) {
  const a = [], e = [], inc = [], text = [], custom = [];
  for (let k = 0; k < visible.length; k++) {
    const r = visible[k];
    const av = cat.columns.a[r], ev = eOf(cat, r), iv = iOf(cat, r), h = hOf(cat, r);
    a.push(av); e.push(ev); inc.push(iv); custom.push(r);
    text.push(`<b>${escapeHtml(rowLabel(cat, r, names, keys))}</b><br>a ${av.toFixed(3)} au · e ${ev.toFixed(3)} · i ${iv.toFixed(2)}°` +
      `<br>H ${Number.isFinite(h) ? h.toFixed(2) : "—"} · U ${uOf(cat, r) || "—"} · ${escapeHtml(typeLabel(cat.columns.orbit_type[r]))}`);
  }
  const n = visible.length;
  const size = n <= 400 ? 8 : n <= 1500 ? 6 : 4;
  const marker = { color: c.series, size, line: { color: c.surface, width: size >= 8 ? 2 : 1 } };
  const trace = (y, yaxis) => ({ type: "scatter", mode: "markers", x: a, y, xaxis: "x", yaxis, marker, text, customdata: custom,
    hovertemplate: "%{text}<extra></extra>", meta: "objects" });
  return [trace(e, "y"), trace(inc, "y2")];
}

/** A crisp outline in the surface colour, so labels stay readable over dense cells. */
const haloFor = (c) => {
  const s = c.surface;
  return `1px 0 0 ${s}, -1px 0 0 ${s}, 0 1px 0 ${s}, 0 -1px 0 ${s}, 1px 1px 0 ${s}, -1px -1px 0 ${s}, 1px -1px 0 ${s}, -1px 1px 0 ${s}, 0 0 4px ${s}`;
};

/** Keep labels at least `gap` pixels apart, earlier ones first. */
function spaced(items, size, gap) {
  const view = state.view;
  const x0 = xValue(view.a[0]);
  const scale = size.plotW / (xValue(view.a[1]) - x0);
  const kept = [];
  for (const item of items) {
    const px = (xValue(item.a) - x0) * scale;
    if (px < 8 || px > size.plotW - 8) continue;
    if (kept.every((other) => Math.abs(other.px - px) >= gap)) kept.push({ ...item, px });
  }
  return kept;
}

let measureContext = null;
function textWidth(text, px, family) {
  measureContext ??= document.createElement("canvas").getContext("2d");
  measureContext.font = `${px}px ${family}`;
  return measureContext.measureText(text).width;
}

/**
 * Planet names, most wanted first: each sits centred above its marker if that is clear of the names already
 * placed, else to its right or left, else it is left out. Returns name → Plotly text position.
 */
function placePlanetLabels(planets, size, family) {
  const view = state.view;
  const x0 = xValue(view.a[0]);
  const scale = size.plotW / (xValue(view.a[1]) - x0);
  const eScale = size.panelH / (view.e[1] - view.e[0]);
  const h = FONT.planet * 1.3;
  const taken = [];
  const placed = new Map();
  // Boxes in pixels from the panel's lower left; two names clash only if they overlap both across and up.
  const clear = (box) => box.x0 >= -8 && box.x1 <= size.plotW + 8 &&
    taken.every((o) => box.x1 + 8 <= o.x0 || box.x0 >= o.x1 + 8 || box.y1 + 2 <= o.y0 || box.y0 >= o.y1 + 2);
  for (const planet of planets) {
    const px = (xValue(planet.a) - x0) * scale;
    const y0 = (planet.e - view.e[0]) * eScale + 6;
    const w = textWidth(planet.name, FONT.planet, family);
    const options = [["top center", px - w / 2, px + w / 2], ["top right", px, px + w + 4], ["top left", px - w - 4, px]];
    const choice = options.map(([pos, x0b, x1b]) => ({ pos, x0: x0b, x1: x1b, y0, y1: y0 + h })).find(clear);
    if (!choice) continue;
    taken.push(choice);
    placed.set(planet.name, choice.pos);
  }
  return placed;
}

function referenceMarks(c, size) {
  const view = state.view;
  const halo = haloFor(c);
  const traces = [];
  const annotations = [];
  let shown = 0;
  for (const line of PERIHELION_LINES) {
    if (!showsPerihelionLine(line.q, view)) continue;
    const curve = perihelionCurve(line.q, view);
    if (!curve) continue;
    // The first line is labelled above its end and later ones below theirs, so labels never sit on another line.
    const below = shown++ > 0;
    traces.push({ type: "scatter", mode: "lines", x: curve.a, y: curve.e, xaxis: "x", yaxis: "y", hoverinfo: "skip",
      line: { color: c.muted, width: 1.5, dash: "6px,4px" }, meta: "reference" });
    // A label through the top edge sits to the right of where the line leaves, clear of it. One at the right
    // edge ends there; below its line, it drops by as much as the line falls across the label's width.
    const end = perihelionExit(line.q, view);
    let yshift = end.atTop ? -2 : 3;
    if (!end.atTop && below) {
      const widthPx = line.label.length * FONT.label * 0.6 + 4;
      const scale = size.plotW / (xValue(view.a[1]) - xValue(view.a[0]));
      const left = fromX(xValue(end.a) - widthPx / scale);
      const fall = (end.e - (1 - line.q / left)) * (size.panelH / (view.e[1] - view.e[0]));
      yshift = -4 - Math.max(0, fall);
    }
    annotations.push({ x: xValue(end.a), y: end.e, xref: "x", yref: "y", text: line.label, showarrow: false,
      xanchor: end.atTop ? "left" : "right", yanchor: end.atTop || below ? "top" : "bottom", xshift: end.atTop ? 6 : -2,
      yshift, font: { color: c.text, size: FONT.label, shadow: halo } });
  }
  for (const resonance of spaced(RESONANCES.filter((r) => r.a > view.a[0] && r.a < view.a[1]), size, 42)) {
    annotations.push({ x: xValue(resonance.a), y: 1, xref: "x", yref: "y domain", text: resonance.label,
      showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: c.contextLine, ax: 0, ay: -18,
      font: { color: c.muted, size: FONT.label, shadow: halo }, hovertext: `${resonance.label} resonance with ${resonance.planet}, a = ${resonance.a.toFixed(3)} au` });
  }
  const planets = PLANETS.filter((p) => contains(view, p.a, p.e, p.i));
  if (planets.length) {
    const byPriority = [...planets].sort((p, q) => PLANET_LABEL_ORDER.indexOf(p.name) - PLANET_LABEL_ORDER.indexOf(q.name));
    const placed = placePlanetLabels(byPriority, size, c.font);
    const hover = planets.map((p) => `<b>${p.name}</b><br>a ${p.a.toFixed(3)} au · e ${p.e.toFixed(3)} · i ${p.i.toFixed(2)}°`);
    for (const [key, yaxis] of [["e", "y"], ["i", "y2"]]) {
      traces.push({ type: "scatter", mode: "markers+text", x: planets.map((p) => p.a), y: planets.map((p) => p[key]),
        xaxis: "x", yaxis, text: planets.map((p) => (key === "e" && placed.has(p.name) ? p.name : "")),
        textposition: planets.map((p) => placed.get(p.name) ?? "top center"), textfont: { color: c.text, size: FONT.planet, shadow: halo }, cliponaxis: false,
        marker: { symbol: "diamond", size: 10, color: c.text, line: { color: c.surface, width: 2 } },
        hovertext: hover, hovertemplate: "%{hovertext}<extra></extra>", meta: "planet" });
    }
  }
  return { traces, annotations };
}

function markTraces(c) {
  const hover = `<b>${escapeHtml(mark.label)}</b><br>a ${mark.a.toFixed(3)} au · e ${mark.e.toFixed(3)} · i ${mark.i.toFixed(2)}°`;
  return [["e", "y"], ["i", "y2"]].map(([key, yaxis]) => ({
    type: "scatter", mode: "markers+text", x: [mark.a], y: [mark[key]], xaxis: "x", yaxis,
    text: [escapeHtml(mark.label)], textposition: "top right", textfont: { color: c.text, size: FONT.mark, shadow: haloFor(c) }, cliponaxis: false,
    marker: { color: c.sun, size: 13, line: { color: c.surface, width: 2 } },
    hovertext: [hover], hovertemplate: "%{hovertext}<extra></extra>", meta: "mark",
  }));
}

function renderDensityKey(max, points) {
  const key = $("density-key");
  key.hidden = points;
  if (points) return;
  const top = Math.max(Math.log10(max), 0.3);
  const ticks = [];
  for (let v = 1; v <= max; v *= 10) ticks.push(v);
  // Six or more numbers crowd the key: keep 1, 100, 10K…
  if (ticks.length > 5) ticks.splice(0, ticks.length, ...ticks.filter((_, k) => k % 2 === 0));
  $("density-ticks").replaceChildren(...ticks.map((v) => {
    const tick = document.createElement("span");
    tick.textContent = v >= 1000 ? `${v / 1000}K` : String(v);
    tick.style.left = `${(100 * Math.log10(v)) / top}%`;
    return tick;
  }));
}

function renderChart() {
  if (!window.Plotly) {
    const note = document.createElement("p");
    note.className = "chart-fallback";
    note.textContent = "The chart library did not load. The tables below still list the selection.";
    chart.replaceChildren(note);
    return;
  }
  const c = colors();
  const size = plotSize();
  const view = state.view;
  const points = visible.length <= POINT_LIMIT;
  let traces;
  let max = 1;
  if (points) {
    traces = pointTraces(c);
  } else {
    ({ traces, max } = densityTraces(c, size));
  }
  const refs = state.refs ? referenceMarks(c, size) : { traces: [], annotations: [] };
  traces = [...traces, ...refs.traces, ...(mark ? markTraces(c) : [])];
  const ramp = ["--density-1", "--density-2", "--density-3", "--density-4"].map(cssColor);
  const title = (text) => ({ text, font: { color: c.muted, size: FONT.title }, standoff: 12 });
  const ticks = { tickfont: { color: c.muted, size: FONT.tick } };
  const chartLayout = layout(c, {
    width: size.width, height: size.height, margin: MARGIN,
    hoverlabel: { bgcolor: c.surface, bordercolor: c.grid, font: { color: c.text, family: c.font, size: FONT.hover } },
    dragmode: "zoom", hovermode: "closest", hoverdistance: 20,
    xaxis: axis(c, { type: view.log ? "log" : "linear", range: view.log ? view.a.map(Math.log10) : view.a, anchor: "y2",
      fixedrange: false, automargin: false, showgrid: true, title: title("Semimajor axis a (au)"), ...ticks,
      ...(view.log ? logTicks(view.a, { width: size.plotW, gap: FONT.tick * 3.4 }) ?? {} : {}) }),
    yaxis: axis(c, { domain: TOP, range: view.e, fixedrange: false, automargin: false, title: title("Eccentricity e"), ...ticks }),
    yaxis2: axis(c, { domain: BOTTOM, range: view.i, fixedrange: false, automargin: false, title: title("Inclination i (°)"), ...ticks }),
    coloraxis: { cmin: 0, cmax: Math.max(Math.log10(max), 0.3), showscale: false,
      colorscale: ramp.map((color, k) => [k / (ramp.length - 1), color]) },
    annotations: refs.annotations,
  });
  renderDensityKey(max, points);
  window.Plotly.react(chart, traces, chartLayout, CONFIG);
  if (!bound) bindChart();
}

function rangeOf(event, name) {
  if (event[`${name}.range[0]`] !== undefined) return [event[`${name}.range[0]`], event[`${name}.range[1]`]];
  return Array.isArray(event[`${name}.range`]) ? event[`${name}.range`] : null;
}

function clampRange([lo, hi], min, max) {
  const range = [Math.max(min, Math.min(lo, hi)), Math.min(max, Math.max(lo, hi))];
  return range[1] - range[0] > 1e-6 ? range : null;
}

function bindChart() {
  bound = true;
  chart.on("plotly_relayout", (event) => {
    if (["xaxis.autorange", "yaxis.autorange", "yaxis2.autorange"].some((key) => event[key])) { resetZoom(); return; }
    const view = { ...state.view };
    let changed = false;
    const x = rangeOf(event, "xaxis");
    if (x) {
      const a = clampRange(state.view.log ? x.map((v) => 10 ** v) : x, 1e-3, 1e6);
      if (a) { view.a = a; changed = true; }
    }
    for (const [name, key, max] of [["yaxis", "e", 1], ["yaxis2", "i", 180]]) {
      const range = rangeOf(event, name);
      const clamped = range && clampRange(range, 0, max);
      if (clamped) { view[key] = clamped; changed = true; }
    }
    if (!changed) return;
    state.view = { ...view, preset: null };
    apply();
  });
  chart.on("plotly_doubleclick", () => { resetZoom(); return false; });
  chart.on("plotly_click", async (event) => {
    const point = event.points?.[0];
    if (point?.data?.meta !== "objects") return;
    const r = point.customdata;
    if (r >= cat.numbered && !keys) await ensureKeys().catch(() => null);
    const href = rowHref(cat, r, keys);
    if (href) window.location.href = href;
  });
}

// ---- Tables, status and download ----

function renderStatus() {
  const points = visible.length <= POINT_LIMIT;
  $("plot-status").textContent = `${formatInt(visible.length)} objects in view · ${formatInt(rows.length)} pass the filters · ${formatInt(cat.n)} in the catalogue`;
  $("plot-note").textContent = (points
    ? "Each point is one object: hover for its elements, click to open its page."
    : `Colour shows how many objects fall in each cell, on a logarithmic scale; with ${formatInt(POINT_LIMIT)} or fewer objects in view, each is drawn as a point.`) +
    " Drag across either plot to zoom in; double-click or use Reset zoom to go back.";
}

function objectLink(r) {
  const label = rowLabel(cat, r, names, keys);
  const href = rowHref(cat, r, keys);
  if (!href) return label;
  const link = document.createElement("a");
  link.href = href;
  link.textContent = label;
  return link;
}

function renderTables() {
  const inViewTypes = countBy(cat.columns.orbit_type, visible, 64);
  const passing = countBy(cat.columns.orbit_type, rows, 64);
  const codes = TYPE_ORDER.concat([...totals.types.keys()].filter((code) => totals.types[code] && !TYPE_ORDER.includes(code)));
  const typeRows = codes.filter((code) => totals.types[code] || cat.orbitTypes[code])
    .map((code) => [typeLabel(code), formatInt(inViewTypes[code]), formatInt(passing[code]), formatInt(totals.types[code])]);
  typeRows.push(["All types", formatInt(visible.length), formatInt(rows.length), formatInt(cat.n)]);
  fillTable($("types-table"), [["Orbit type", false], ["In view", true], ["Pass the filters", true], ["Catalogue", true]], typeRows);
  $("types-table").querySelector("tbody tr:last-child")?.classList.add("total");

  const best = brightest(cat, visible, 15);
  if (hasUnnumbered(Uint32Array.from(best).sort()) && !keys) ensureKeys().then(renderTables, () => {});
  fillTable($("bright-table"), [["Object", false], ["a (au)", true], ["e", true], ["i (°)", true], ["H", true]],
    best.length ? best.map((r) => [objectLink(r), cat.columns.a[r].toFixed(3), eOf(cat, r).toFixed(3), iOf(cat, r).toFixed(2), hOf(cat, r).toFixed(2)])
      : [["No objects in view", "", "", "", ""]]);

  const button = $("csv-download");
  if (!button.dataset.busy) {
    button.disabled = visible.length === 0;
    button.textContent = `Download the ${formatInt(visible.length)} objects in view as CSV`;
  }
}

async function downloadCsv() {
  const button = $("csv-download");
  const selection = visible;
  button.dataset.busy = "1";
  button.disabled = true;
  button.textContent = "Preparing the CSV…";
  try {
    if (hasUnnumbered(selection)) await ensureKeys();
    const parts = [];
    for (const piece of csvChunks(cat, selection, names, keys)) {
      parts.push(piece);
      await nextFrame(); // keep the page responsive on big selections
    }
    const url = URL.createObjectURL(new Blob(parts, { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `mpcorb-aei-${index.date ?? "data"}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    $("plot-status").textContent = `The CSV could not be made (${error.message}).`;
  } finally {
    delete button.dataset.busy;
    renderTables();
  }
}

// ---- Updating ----

let pending = null;

function apply({ refilter = false } = {}) {
  if (!cat) return;
  if (refilter || !rows) rows = selectRows(cat, state);
  visible = inView(cat, rows, state.view);
  const query = serializeState(state);
  history.replaceState(null, "", query ? `?${query}` : location.pathname);
  syncControls();
  renderStatus();
  renderChart();
  renderTables();
  if (visible.length <= POINT_LIMIT && hasUnnumbered(visible) && !keys) {
    ensureKeys().then(() => renderChart(), () => {});
  }
}

function scheduleRender() {
  clearTimeout(pending);
  pending = setTimeout(() => { if (cat) renderChart(); }, 150);
}

async function loadCatalogue() {
  const status = $("plot-status");
  const progress = $("plot-progress");
  index = await fetchJSON("elements/index.json");
  progress.hidden = false;
  const bytes = await fetchGzipBytes(index.data, (received, total) => {
    if (total) progress.value = Math.min(received / total, 1);
    status.textContent = `Loading the orbital elements of ${formatInt(index.rows)} objects: ${formatMB(received)}${total ? ` of ${formatMB(total)}` : ""}…`;
  });
  status.textContent = `Preparing ${formatInt(index.rows)} objects…`;
  await nextFrame();
  const catalogue = makeCatalogue(index, bytes);
  progress.hidden = true;
  return catalogue;
}

function catalogueTotals() {
  const types = new Uint32Array(64);
  const sections = new Uint32Array(4);
  const { orbit_type: type, section } = cat.columns;
  for (let r = 0; r < cat.n; r++) {
    types[type[r]]++;
    sections[section[r]]++;
  }
  return { types, sections };
}

async function showVersion() {
  try {
    const summary = await fetchJSON("summary.json");
    const parts = [`MPC file of ${formatHttpDate(summary.source?.last_modified)}`, `${formatInt(summary.counts.total)} objects`];
    if (summary.epoch?.date) parts.push(`elements osculating at ${summary.epoch.date} TT`);
    $("version").textContent = parts.join(" · ");
    return summary;
  } catch {
    $("version").textContent = "";
    return null;
  }
}

function showLoadError(error) {
  $("plot-progress").hidden = true;
  const callout = document.createElement("p");
  callout.className = "callout";
  if (/HTTP 404/.test(error.message) && isLoopback(location.hostname)) {
    callout.append("This copy was built before the a–e–i data was added. To add it, rebuild the data: on the ");
    const link = document.createElement("a");
    link.href = "./";
    link.textContent = "Overview page";
    callout.append(link, ", use Download latest data (or Download again).");
  } else if (/HTTP 404/.test(error.message)) {
    callout.textContent = "This copy of the site has no a–e–i data yet.";
  } else {
    callout.textContent = `The orbital elements could not be loaded (${error.message}).`;
  }
  $("plot-status").textContent = "";
  chart.replaceChildren(callout);
}

async function main() {
  for (const element of $("filters").elements) element.disabled = true;
  const namesPromise = loadNames().then((list) => (names = new Map(list.map(([name, number]) => [number, name])))).catch(() => null);
  const summaryPromise = showVersion();
  // Without an explicit view in the URL, open on the region of the marked object.
  const markPromise = state.mark ? setMark(state.mark, { chooseView: state.explicitView ? "keep" : "best" }) : Promise.resolve();
  try {
    cat = await loadCatalogue();
  } catch (error) {
    showLoadError(error);
    return;
  }
  const summary = await summaryPromise;
  index.date = summary?.date;
  totals = catalogueTotals();
  await Promise.all([namesPromise, markPromise]);
  initControls();
  apply({ refilter: true });
  new ResizeObserver(scheduleRender).observe(chart);
  document.addEventListener("themechange", () => { if (cat) renderChart(); });
}

main();
