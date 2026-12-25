// Object page: object.html?id=433, ?id=2013RY194, ?id=K13R94Y, ?id=Eros
import { displayDesignation, parseQuery, unpackDate } from "./designations.js";
import { findByKey, findByNumber, findNumberByName } from "./data.js";
import { axis, colors, draw, layout, redrawOnThemeChange } from "./charts.js";
import { initLayout } from "./layout.js";
import { dateFromJD, decodeFlags, derive, describeU, elementsOf, num, orbitPath, planetsAt, positionFromMeanAnomaly } from "./orbit.js";

initLayout();

const SECTION_LABELS = { 0: "Numbered", 1: "Unnumbered, multi-opposition", 2: "One-opposition (unperturbed orbit)" };
const status = document.getElementById("status");

function setStatus(text, isError = false) {
  status.textContent = text;
  status.className = isError ? "callout" : "loading";
  status.hidden = !text;
}

function fixed(value, digits) {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}

/** Append dt/dd pairs; a value may be a string or a Node. */
function fillList(list, items) {
  list.replaceChildren(...items.flatMap(([label, value, unit]) => {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    if (value instanceof Node) dd.append(value); else dd.textContent = value ?? "—";
    if (unit && value !== "—" && value !== null) {
      const span = document.createElement("span");
      span.className = "unit";
      span.textContent = ` ${unit}`;
      dd.append(span);
    }
    return [dt, dd];
  }));
}

function titleOf(record) {
  return record.readable || displayDesignation(record.key || record.packed);
}

function plainDesignation(record) {
  if (record.number) return record.number;
  return record.readable || record.packed;
}

function formatLastObservation(text) {
  return /^\d{8}$/.test(text) ? `${text.slice(0, 4)}-${text.slice(4, 6)}-${text.slice(6)}` : "—";
}

function formatArc(arc) {
  const years = arc.match(/^(\d{4})-(\d{4})$/);
  if (years) return `${years[1]}–${years[2]}`;
  const days = arc.match(/^(\d+)\s*days$/);
  return days ? `${Number(days[1]).toLocaleString("en-US")} days` : arc || "—";
}

function renderHeader(record, flags) {
  const title = titleOf(record);
  document.title = `${title} · MPCORB Explorer`;
  document.getElementById("title").textContent = title;
  document.getElementById("subtitle").textContent =
    `${SECTION_LABELS[record.section] ?? "MPCORB record"} · packed designation ${record.packed}`;
  const badges = [[flags.orbitType.label, "badge-strong"]];
  for (const bit of flags.bits) {
    badges.push([bit.key === "pha" ? "Potentially hazardous" : bit.key === "neo" ? "Near-Earth object"
      : bit.key === "neo_1km" ? "≥ 1 km NEO" : bit.key === "critical_list" ? "Critical list" : "Seen at an earlier opposition",
    bit.key === "pha" ? "badge-warn" : ""]);
  }
  document.getElementById("badges").replaceChildren(...badges.map(([text, extra]) => {
    const item = document.createElement("li");
    item.className = `badge ${extra}`.trim();
    item.textContent = text;
    return item;
  }));
}

function renderElements(record, derived) {
  const epoch = derived.epochDate ? `${derived.epochDate} TT (JD ${derived.epochJD})` : record.epoch;
  fillList(document.getElementById("elements"), [
    ["Epoch", epoch],
    ["Semimajor axis a", record.a, "au"],
    ["Eccentricity e", record.e],
    ["Inclination i", record.incl, "°"],
    ["Longitude of node Ω", record.node, "°"],
    ["Argument of perihelion ω", record.peri, "°"],
    ["Mean anomaly M", record.M, "°"],
    ["Mean daily motion n", record.n, "°/day"],
  ]);
  fillList(document.getElementById("derived"), [
    ["Perihelion distance q", fixed(derived.q, 5), "au"],
    ["Aphelion distance Q", fixed(derived.Q, 5), "au"],
    ["Orbital period", derived.period === null ? "—" : `${derived.period.toFixed(3)}`,
      derived.period === null ? "" : `years (${(derived.period * 365.25).toLocaleString("en-US", { maximumFractionDigits: 1 })} days)`],
    ["Tisserand parameter T_J", fixed(derived.tisserand, 3)],
    ["Last perihelion", derived.lastPerihelion ? dateFromJD(derived.lastPerihelion) : "—"],
    ["Next perihelion", derived.nextPerihelion ? dateFromJD(derived.nextPerihelion) : "—"],
  ]);
}

function renderQuality(record) {
  const u = record.U;
  fillList(document.getElementById("quality"), [
    ["Absolute magnitude H", record.H || "—", record.H ? "mag" : ""],
    ["Slope parameter G", record.G || "—"],
    ["Uncertainty U", u ? `${u} (${describeU(u)})` : `not given`],
    ["Observations", record.nobs ? Number(record.nobs).toLocaleString("en-US") : "—"],
    ["Oppositions", record.nopp || "—"],
    [/days/.test(record.arc) ? "Observed arc" : "Years observed", formatArc(record.arc)],
    ["Residual rms", record.rms || "—", record.rms ? "″" : ""],
    ["Last observation used", formatLastObservation(record.last_obs)],
    ["Reference", record.ref || "—"],
    ["Orbit computer", record.computer || "—"],
    ["Perturbers", record.perts || "none (unperturbed solution)"],
  ]);
}

function renderFlags(record, flags) {
  const bits = flags.bits.length ? flags.bits.map((b) => b.label).join("; ") : "none";
  const code = document.createElement("span");
  code.className = "mono";
  code.textContent = flags.hex;
  fillList(document.getElementById("flags"), [
    ["Hex value", code],
    ["Orbit type", `${flags.orbitType.code} · ${flags.orbitType.label}`],
    ["Other flags", bits],
  ]);
  const id = plainDesignation(record);
  const astdys = String(id).replace(/\s+/g, "");
  const links = [
    ["This object in the a–e–i plots", `structure.html?mark=${encodeURIComponent(record.number || record.key || id)}`],
    ["Minor Planet Center", `https://minorplanetcenter.net/db_search/show_object?object_id=${encodeURIComponent(id)}`],
    ["JPL Small-Body Database", `https://ssd.jpl.nasa.gov/tools/sbdb_lookup.html#/?sstr=${encodeURIComponent(id)}`],
    ["AstDyS-2", `https://newton.spacedys.com/astdys/index.php?pc=1.1.0&n=${encodeURIComponent(astdys)}`],
  ];
  document.getElementById("links").replaceChildren(...links.map(([label, href]) => {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = href;
    link.textContent = label;
    link.rel = "noopener";
    item.append(link);
    return item;
  }));
}

function renderDiagram(record, derived) {
  const elements = elementsOf(record);
  if ([elements.a, elements.e, elements.i, elements.node, elements.peri, elements.M].some((v) => v === null) || elements.e >= 1) return;
  const c = colors();
  const jd = derived.epochJD ?? 2451545;
  const planets = planetsAt(jd, derived.Q ?? 0);
  const path = orbitPath(elements, 720);
  const here = positionFromMeanAnomaly(elements);
  const date = derived.epochDate ?? "the epoch";
  const name = titleOf(record);
  // Frame the object's orbit (at least out to Mars); zoom out to see the rest of the planets.
  const extent = Math.max(derived.Q ?? elements.a, 1.7) * 1.15;
  // Label only planets whose orbits are big enough at this scale, outward from the Sun.
  const outward = (p) => `${p.y >= 0 ? "top" : "bottom"} ${p.x >= 0 ? "right" : "left"}`;
  const labelled = (p) => p.elements.a >= extent * 0.12 && p.elements.a <= extent;
  const traces = [
    ...planets.map((p) => ({
      type: "scatter", mode: "lines", x: p.path.x, y: p.path.y, hoverinfo: "skip",
      line: { color: c.contextLine, width: 1 },
    })),
    {
      type: "scatter", mode: "markers+text", x: planets.map((p) => p.position.x), y: planets.map((p) => p.position.y),
      text: planets.map((p) => (labelled(p) ? p.name : "")), textposition: planets.map((p) => outward(p.position)),
      textfont: { color: c.muted, size: 11 },
      marker: { color: c.contextMark, size: 8, line: { color: c.surface, width: 2 } },
      customdata: planets.map((p) => [p.name, p.position.r.toFixed(3)]),
      hovertemplate: `%{customdata[0]}<br>r = %{customdata[1]} au on ${date}<extra></extra>`,
    },
    {
      type: "scatter", mode: "markers", x: [0], y: [0],
      marker: { color: c.sun, size: 10, line: { color: c.surface, width: 2 } },
      hovertemplate: "Sun<extra></extra>",
    },
    {
      type: "scatter", mode: "lines", x: path.x, y: path.y, hoverinfo: "skip",
      line: { color: c.series, width: 2 },
    },
    {
      type: "scatter", mode: "markers+text", x: [here.x], y: [here.y], text: [name], textposition: outward(here),
      textfont: { color: c.text, size: 12 }, marker: { color: c.series, size: 11, line: { color: c.surface, width: 2 } },
      hovertemplate: `${name}<br>r = ${here.r.toFixed(3)} au on ${date}<extra></extra>`,
    },
  ];
  draw(document.getElementById("orbit-chart"), traces, layout(c, {
    margin: { l: 8, r: 8, t: 8, b: 8 },
    xaxis: axis(c, { range: [-extent, extent], title: { text: "x (au)", font: { color: c.muted, size: 12 } }, fixedrange: false }),
    yaxis: axis(c, { range: [-extent, extent], scaleanchor: "x", scaleratio: 1,
      title: { text: "y (au)", font: { color: c.muted, size: 12 } }, fixedrange: false }),
    dragmode: "pan",
  }));
  document.getElementById("diagram-sub").textContent =
    `Positions on ${date}, Sun at the centre. Drag to pan; scroll or pinch to zoom out to the other planets.`;
}

async function lookup(id) {
  const query = parseQuery(id);
  if (!query) return null;
  if (query.kind === "number") return findByNumber(query.number);
  if (query.kind === "designation") return findByKey(query.key);
  const number = await findNumberByName(query.text);
  return number ? findByNumber(number) : null;
}

async function main() {
  const id = new URLSearchParams(window.location.search).get("id");
  if (!id) {
    setStatus("Search for an object above, by its number (433), name (Eros) or designation (2013 RY194).");
    return;
  }
  let record;
  try {
    record = await lookup(id);
  } catch (error) {
    setStatus(`The object could not be loaded: ${error.message}`, true);
    return;
  }
  if (!record) {
    setStatus(`“${id}” is not in this copy of the MPCORB catalogue. MPCORB does not list the provisional designations of named objects, so search for those by name or number.`, true);
    return;
  }
  record.section = num(record.section);
  const flags = decodeFlags(record.flags);
  const derived = derive(record);
  setStatus("");
  document.getElementById("object").hidden = false;
  document.getElementById("elements-sub").textContent =
    `Heliocentric, osculating at ${derived.epochDate ?? unpackDate(record.epoch) ?? record.epoch}, J2000 ecliptic`;
  renderHeader(record, flags);
  renderElements(record, derived);
  renderQuality(record);
  renderFlags(record, flags);
  renderDiagram(record, derived);
  redrawOnThemeChange(() => renderDiagram(record, derived));
}

main();
