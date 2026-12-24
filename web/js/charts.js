// Plotly helpers following the site's chart specs: one validated series hue, hairline solid grid,
// bars at most 24 px thick with 4 px rounded data ends, 2 px lines, hover on every mark.

export const CONFIG = { displayModeBar: false, responsive: true };

export function colors() {
  const style = getComputedStyle(document.documentElement);
  const get = (name) => style.getPropertyValue(name).trim();
  return {
    series: get("--series-1"), sun: get("--sun"), surface: get("--panel"), text: get("--text"),
    muted: get("--muted"), faint: get("--faint"), grid: get("--grid"),
    contextLine: get("--context-line"), contextMark: get("--context-mark"),
    font: get("--font-sans"),
  };
}

/** 1,284 / 12.9K / 4.2M */
export function compact(value) {
  const abs = Math.abs(value);
  const fmt = (v, suffix) => `${Number(v.toFixed(Math.abs(v) < 100 ? 1 : 0))}${suffix}`;
  if (abs >= 1e6) return fmt(value / 1e6, "M");
  if (abs >= 1e4) return fmt(value / 1e3, "K");
  return Math.round(value).toLocaleString("en-US");
}

/** Clean linear ticks from 0 to just above max, labelled compactly. */
export function niceTicks(max, count = 4) {
  if (!(max > 0)) return { tickvals: [0], ticktext: ["0"], top: 1 };
  const raw = max / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw);
  const tickvals = [];
  for (let v = 0; v <= max + step * 0.001; v += step) tickvals.push(v);
  if (tickvals[tickvals.length - 1] < max) tickvals.push(tickvals[tickvals.length - 1] + step);
  return { tickvals, ticktext: tickvals.map(compact), top: tickvals[tickvals.length - 1] };
}

export function axis(c, extra = {}) {
  return {
    gridcolor: c.grid, gridwidth: 1, linecolor: c.grid, zeroline: false, showline: false,
    tickfont: { color: c.muted, size: 12 }, title: { font: { color: c.muted, size: 12 } },
    automargin: true, fixedrange: true, ...extra,
  };
}

export function layout(c, extra = {}) {
  return {
    paper_bgcolor: c.surface, plot_bgcolor: c.surface,
    font: { family: c.font, color: c.text, size: 13 },
    margin: { l: 8, r: 16, t: 8, b: 8 },
    hoverlabel: { bgcolor: c.surface, bordercolor: c.grid, font: { color: c.text, family: c.font } },
    showlegend: false,
    ...extra,
  };
}

/** Draw, or explain why the chart cannot be drawn (the table view still has the numbers). */
export function draw(element, data, chartLayout) {
  if (!window.Plotly) {
    const note = document.createElement("p");
    note.className = "chart-fallback";
    note.textContent = "The chart library did not load. The numbers are in the table below.";
    element.replaceChildren(note);
    element.parentElement?.querySelector("details.table-view")?.setAttribute("open", "");
    return false;
  }
  window.Plotly.react(element, data, chartLayout, CONFIG);
  return true;
}

/** Re-draw charts when the theme changes, so dark mode gets its own selected colours. */
export function redrawOnThemeChange(render) {
  document.addEventListener("themechange", () => render());
}
