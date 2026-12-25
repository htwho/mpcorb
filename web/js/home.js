// Overview page.
import { fetchJSON } from "./data.js";
import { axis, colors, compact, draw, layout, niceTicks, redrawOnThemeChange } from "./charts.js";
import { fillTable, formatHttpDate, formatInt, initLayout } from "./layout.js";
import { initUpdatePanel } from "./update.js";

initLayout();
const local = initUpdatePanel();

const STATS = [
  ["total", "All objects"],
  ["numbered", "Numbered"],
  ["unnumbered", "Unnumbered"],
  ["one_opposition", "One-opposition"],
  ["named", "Named"],
  ["neo", "Near-Earth objects"],
  ["pha", "Potentially hazardous"],
];

const FLAG_ROWS = [
  ["neo", "Near-Earth object"],
  ["neo_1km", "NEO of 1 km or larger"],
  ["pha", "Potentially hazardous asteroid"],
  ["critical_list", "Critical-list numbered object"],
  ["one_opposition_earlier", "One-opposition object seen at an earlier opposition"],
];

// Inner to outer solar system, so the bars read as a radial sequence.
const TYPE_ORDER = [1, 2, 3, 4, 5, 6, 0, 7, 8, 9, 10];

let summary = null;
let history = [];

function renderVersion() {
  const source = summary.source;
  const parts = [
    `MPC file of ${formatHttpDate(source.last_modified)}`,
    `built ${(summary.built_at ?? "").slice(0, 10) || summary.date}`,
  ];
  if (summary.epoch?.date) parts.push(`elements osculating at ${summary.epoch.date} TT (JD ${summary.epoch.jd})`);
  document.getElementById("version").textContent = parts.join(" · ");
}

function renderStats() {
  const previous = summary.previous?.counts;
  const tiles = STATS.map(([key, label]) => {
    const tile = document.createElement("div");
    tile.className = "stat";
    const name = document.createElement("p");
    name.className = "stat-label";
    name.textContent = label;
    const value = document.createElement("p");
    value.className = "stat-value";
    value.textContent = formatInt(summary.counts[key]);
    tile.append(name, value);
    if (previous && previous[key] !== undefined) {
      const change = summary.counts[key] - previous[key];
      const delta = document.createElement("p");
      delta.className = "stat-delta";
      delta.textContent = `${change >= 0 ? "+" : "−"}${formatInt(Math.abs(change))} since the file of ${summary.previous.date}`;
      tile.append(delta);
    }
    return tile;
  });
  document.getElementById("stats").replaceChildren(...tiles);
  document.getElementById("delta-note").textContent =
    "Unnumbered objects have multi-opposition orbits; one-opposition orbits are counted separately." +
    (previous ? "" : " Changes since the previous update appear once the data has been updated a second time.");
}

function orbitTypeRows() {
  const byCode = new Map(summary.orbit_types.map((t) => [t.code, t]));
  const ordered = TYPE_ORDER.map((code) => byCode.get(code)).filter(Boolean);
  return ordered.concat(summary.orbit_types.filter((t) => !TYPE_ORDER.includes(t.code)));
}

function renderOrbitTypes() {
  const rows = orbitTypeRows();
  const c = colors();
  const counts = rows.map((t) => Math.max(t.count, 0.5));
  const max = Math.max(...counts);
  const ticks = [1, 10, 100, 1e3, 1e4, 1e5, 1e6, 1e7].filter((v) => v <= max * 10);
  draw(document.getElementById("orbit-types-chart"), [{
    type: "bar", orientation: "h",
    y: rows.map((t) => t.label), x: counts,
    marker: { color: c.series, cornerradius: 4 },
    text: rows.map((t) => compact(t.count)), textposition: "outside", cliponaxis: false,
    textfont: { color: c.text, size: 12 },
    customdata: rows.map((t) => formatInt(t.count)),
    hovertemplate: "%{y}<br>%{customdata} objects<extra></extra>",
  }], layout(c, {
    bargap: 0.38,
    margin: { l: 8, r: 56, t: 4, b: 8 },
    xaxis: axis(c, { type: "log", range: [Math.log10(30), Math.log10(max * 4)],
      tickvals: ticks, ticktext: ticks.map(compact) }),
    yaxis: axis(c, { autorange: "reversed", showgrid: false, ticklabelstandoff: 8, tickfont: { color: c.text, size: 12 } }),
  }));
  fillTable(document.getElementById("orbit-types-table"), [["Orbit type", false], ["Flag value", true], ["Objects", true]],
    rows.map((t) => [t.label, t.code ?? "—", formatInt(t.count)]));
}

function renderUncertainty() {
  const rows = summary.uncertainty.filter((u) => /^\d$/.test(u.value) || u.count > 0);
  const c = colors();
  const ticks = niceTicks(Math.max(...rows.map((u) => u.count)));
  draw(document.getElementById("uncertainty-chart"), [{
    type: "bar", x: rows.map((u) => u.value), y: rows.map((u) => u.count),
    marker: { color: c.series, cornerradius: 4 },
    customdata: rows.map((u) => formatInt(u.count)),
    hovertemplate: "U = %{x}<br>%{customdata} objects<extra></extra>",
  }], layout(c, {
    bargap: 0.45,
    margin: { l: 8, r: 8, t: 8, b: 8 },
    xaxis: axis(c, { type: "category", showgrid: false, title: { text: "U", font: { color: c.muted, size: 12 } } }),
    yaxis: axis(c, { range: [0, ticks.top], tickvals: ticks.tickvals, ticktext: ticks.ticktext }),
  }));
  const describe = { E: "eccentricity assumed", D: "double designation involved", F: "e assumed, double designation", blank: "not given" };
  fillTable(document.getElementById("uncertainty-table"), [["U", false], ["Meaning", false], ["Objects", true]],
    rows.map((u) => [u.value, describe[u.value] ?? (u.value === "0" ? "best determined" : u.value === "9" ? "least determined" : ""), formatInt(u.count)]));
}

function renderFlags() {
  const total = summary.counts.total;
  fillTable(document.getElementById("flags-table"), [["Flag", false], ["Objects", true], ["Share", true]],
    FLAG_ROWS.map(([key, label]) => [label, formatInt(summary.counts[key]),
      `${((100 * summary.counts[key]) / total).toFixed(2)}%`]));
}

function renderTrend() {
  const note = document.getElementById("trend-note");
  if (history.length < 2) {
    note.textContent = history.length
      ? `One update so far (the MPC file of ${history[0].date}). The trend appears after the next one.`
      : "No updates have been recorded yet.";
    return;
  }
  document.getElementById("trend-charts").hidden = false;
  document.getElementById("trend-table-view").hidden = false;
  note.textContent = "";
  const c = colors();
  const dates = history.map((h) => h.date);
  for (const [id, key] of [["trend-total", "total"], ["trend-numbered", "numbered"]]) {
    const values = history.map((h) => h.counts[key]);
    const last = values.length - 1;
    draw(document.getElementById(id), [{
      type: "scatter", mode: "lines+markers", x: dates, y: values,
      line: { color: c.series, width: 2, shape: "linear" },
      marker: { color: c.series, size: values.map((_, i) => (i === last ? 10 : 6)), line: { color: c.surface, width: 2 } },
      customdata: values.map(formatInt),
      hovertemplate: "%{x}<br>%{customdata}<extra></extra>",
    }], layout(c, {
      margin: { l: 8, r: 64, t: 8, b: 8 },
      xaxis: axis(c, { type: "date", showgrid: false }),
      yaxis: axis(c, { tickformat: "~s" }),
      annotations: [{ x: dates[last], y: values[last], text: compact(values[last]), showarrow: false,
        xanchor: "left", xshift: 8, font: { color: c.text, size: 12 } }],
    }));
  }
  fillTable(document.getElementById("trend-table"), [["MPC file", false], ["All objects", true], ["Numbered", true], ["Named", true]],
    history.map((h) => [h.date, formatInt(h.counts.total), formatInt(h.counts.numbered), formatInt(h.counts.named)]));
}

function renderChecks() {
  const list = document.getElementById("checks");
  const gates = summary.validation ?? [];
  list.replaceChildren(...gates.map((gate) => {
    const item = document.createElement("li");
    item.className = gate.passed ? "check-ok" : "check-fail";
    item.textContent = `${gate.name}: ${gate.detail}`;
    return item;
  }));
}

function renderCharts() {
  if (!summary) return;
  renderOrbitTypes();
  renderUncertainty();
  renderTrend();
}

async function main() {
  try {
    [summary, history] = await Promise.all([fetchJSON("summary.json"), fetchJSON("history.json").catch(() => [])]);
  } catch (error) {
    document.getElementById("stats").innerHTML = "";
    const callout = document.createElement("p");
    callout.className = "callout";
    callout.textContent = (await local) && /HTTP 404/.test(error.message)
      ? "This copy has no data yet. Use Download latest data above to build it."
      : `The catalogue summary could not be loaded (${error.message}).`;
    document.getElementById("stats").append(callout);
    document.getElementById("version").textContent = "";
    return;
  }
  renderVersion();
  renderStats();
  renderFlags();
  renderChecks();
  renderCharts();
  redrawOnThemeChange(renderCharts);
}

main();
