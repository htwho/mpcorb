// The a–e–i data file (data/elements/): decoding, filters, counts per cell, and the plots page's
// URL state. No DOM here, so the tests run it in Node.
import { displayDesignation } from "./designations.js";
import { JUPITER_A, PLANET_ELEMENTS } from "./orbit.js";

const TYPES = {
  uint8: [1, Uint8Array], uint16: [2, Uint16Array], int16: [2, Int16Array],
  uint32: [4, Uint32Array], float32: [4, Float32Array],
};
const LITTLE_ENDIAN = new Uint8Array(new Uint16Array([1]).buffer)[0] === 1;
const REQUIRED = ["number", "a", "e", "i", "H", "U", "orbit_type", "flags", "section"];

/** Typed arrays from the byte planes that index.json describes. */
export function decodeColumns(index, bytes) {
  const n = index.rows;
  const columns = {};
  for (const column of index.columns) {
    const spec = TYPES[column.type];
    if (!spec) throw new Error(`Column ${column.name} has an unknown type, ${column.type}.`);
    const [width, Type] = spec;
    const start = column.offset;
    if (start + n * width > bytes.length) throw new Error(`The data file ends before column ${column.name}.`);
    if (width === 1) {
      columns[column.name] = bytes.slice(start, start + n);
      continue;
    }
    const out = new Uint8Array(n * width);
    for (let b = 0; b < width; b++) {
      const plane = bytes.subarray(start + b * n, start + (b + 1) * n);
      for (let k = 0, j = LITTLE_ENDIAN ? b : width - 1 - b; k < n; k++, j += width) out[j] = plane[k];
    }
    columns[column.name] = new Type(out.buffer);
  }
  return columns;
}

export function makeCatalogue(index, bytes) {
  const columns = decodeColumns(index, bytes);
  const missing = REQUIRED.filter((name) => !columns[name]);
  if (missing.length) throw new Error(`The data file has no ${missing.join(", ")} column.`);
  const spec = Object.fromEntries(index.columns.map((c) => [c.name, c]));
  return {
    n: index.rows,
    numbered: index.numbered,
    columns,
    eScale: spec.e.scale, eMissing: spec.e.missing,
    iScale: spec.i.scale, iMissing: spec.i.missing,
    hScale: spec.H.scale, hMissing: spec.H.missing,
    uCodes: spec.U.codes,
    flagBits: spec.flags.bits,
    sections: spec.section.values,
    orbitTypes: index.orbit_types,
  };
}

export const eOf = (cat, r) => (cat.columns.e[r] === cat.eMissing ? NaN : cat.columns.e[r] * cat.eScale);
export const iOf = (cat, r) => (cat.columns.i[r] === cat.iMissing ? NaN : cat.columns.i[r] * cat.iScale);
export const hOf = (cat, r) => (cat.columns.H[r] === cat.hMissing ? NaN : cat.columns.H[r] * cat.hScale);
export const uOf = (cat, r) => cat.uCodes[cat.columns.U[r]] ?? "";
export const hasFlag = (cat, r, name) => (cat.columns.flags[r] & (cat.flagBits[name] ?? 0)) !== 0;

function lookup(values, size = 256) {
  const table = new Uint8Array(size);
  for (const value of values) if (value >= 0 && value < size) table[value] = 1;
  return table;
}

/** Rows that pass the filters (orbit types, sections, one flag, H range, highest U). */
export function selectRows(cat, filters) {
  const { H, U, orbit_type: type, flags, section } = cat.columns;
  const typeOk = filters.types ? lookup(filters.types) : null;
  const sectionOk = filters.sections ? lookup(filters.sections) : null;
  const bit = filters.only ? (cat.flagBits[filters.only] ?? 0) : 0;
  const [hMin, hMax] = filters.h ?? [null, null];
  const hBounded = hMin !== null || hMax !== null;
  const hLo = hMin === null ? -Infinity : Math.round(hMin / cat.hScale);
  const hHi = hMax === null ? Infinity : Math.round(hMax / cat.hScale);
  const uMax = filters.u ?? null;
  const out = new Uint32Array(cat.n);
  let m = 0;
  for (let r = 0; r < cat.n; r++) {
    if (typeOk && !typeOk[type[r]]) continue;
    if (sectionOk && !sectionOk[section[r]]) continue;
    if (bit && !(flags[r] & bit)) continue;
    if (hBounded) {
      const h = H[r];
      if (h === cat.hMissing || h < hLo || h > hHi) continue;
    }
    if (uMax !== null && U[r] > uMax) continue; // letters and blanks code above 9
    out[m++] = r;
  }
  return out.slice(0, m);
}

/** Integer bounds on a quantised column that match [lo, hi] exactly. */
function rawBounds([lo, hi], scale, missing) {
  return [Math.max(0, Math.ceil(lo / scale - 1e-9)), Math.min(missing - 1, Math.floor(hi / scale + 1e-9))];
}

/** Of the given rows, those inside the view's a, e and i ranges. */
export function inView(cat, rows, view) {
  const { a, e, i } = cat.columns;
  const [a0, a1] = view.a;
  const [e0, e1] = rawBounds(view.e, cat.eScale, cat.eMissing);
  const [i0, i1] = rawBounds(view.i, cat.iScale, cat.iMissing);
  const out = new Uint32Array(rows.length);
  let m = 0;
  for (let k = 0; k < rows.length; k++) {
    const r = rows[k];
    const av = a[r], ev = e[r], iv = i[r];
    if (av >= a0 && av <= a1 && ev >= e0 && ev <= e1 && iv >= i0 && iv <= i1) out[m++] = r;
  }
  return out.slice(0, m);
}

/** n + 1 cell edges from lo to hi, evenly spaced in log a when log is set. */
export function cellEdges([lo, hi], n, log = false) {
  const x0 = log ? Math.log10(lo) : lo;
  const x1 = log ? Math.log10(hi) : hi;
  return Array.from({ length: n + 1 }, (_, k) => {
    const x = x0 + ((x1 - x0) * k) / n;
    return log ? 10 ** x : x;
  });
}

/** Objects per cell on an nx by ny grid over the view, for the a–e and a–i panels (row-major, e or i rows). */
export function density(cat, rows, view, nx, ny) {
  const { a, e, i } = cat.columns;
  const log = Boolean(view.log);
  const x0 = log ? Math.log10(view.a[0]) : view.a[0];
  const sx = nx / ((log ? Math.log10(view.a[1]) : view.a[1]) - x0);
  const se = ny / (view.e[1] - view.e[0]);
  const si = ny / (view.i[1] - view.i[0]);
  const ae = new Uint32Array(nx * ny);
  const ai = new Uint32Array(nx * ny);
  const cell = (value, n) => (value < 0 ? 0 : value >= n ? n - 1 : value | 0);
  for (let k = 0; k < rows.length; k++) {
    const r = rows[k];
    const cx = cell(((log ? Math.log10(a[r]) : a[r]) - x0) * sx, nx);
    const ce = cell((e[r] * cat.eScale - view.e[0]) * se, ny);
    const ci = cell((i[r] * cat.iScale - view.i[0]) * si, ny);
    ae[ce * nx + cx]++;
    ai[ci * nx + cx]++;
  }
  let max = 0;
  for (let k = 0; k < ae.length; k++) max = Math.max(max, ae[k], ai[k]);
  return { nx, ny, ae, ai, max };
}

export function countBy(values, rows, size = 256) {
  const counts = new Uint32Array(size);
  for (let k = 0; k < rows.length; k++) counts[values[rows[k]]]++;
  return counts;
}

/** The k rows with the smallest H (the brightest, so for a given albedo the largest), in order. */
export function brightest(cat, rows, k = 15) {
  const H = cat.columns.H;
  const best = [];
  let worst = Infinity;
  for (let n = 0; n < rows.length; n++) {
    const r = rows[n];
    const h = H[r];
    if (h === cat.hMissing || (best.length === k && h >= worst)) continue;
    let at = best.length;
    while (at > 0 && H[best[at - 1]] > h) at--;
    best.splice(at, 0, r);
    if (best.length > k) best.pop();
    if (best.length === k) worst = H[best[k - 1]];
  }
  return best;
}

export const rowNumber = (cat, r) => (r < cat.numbered ? cat.columns.number[r] || null : null);

/** Designation key of an unnumbered row, once keys.txt.gz is loaded. */
export const rowKey = (cat, r, keys) => (r >= cat.numbered && keys ? keys[r - cat.numbered] ?? null : null);

export function rowLabel(cat, r, names, keys) {
  const number = rowNumber(cat, r);
  if (number) {
    const name = names?.get(number);
    return name ? `(${number}) ${name}` : `(${number})`;
  }
  const key = rowKey(cat, r, keys);
  return key ? displayDesignation(key) : "Unnumbered object";
}

export function rowHref(cat, r, keys) {
  const number = rowNumber(cat, r);
  if (number) return `object.html?id=${number}`;
  const key = rowKey(cat, r, keys);
  return key ? `object.html?id=${encodeURIComponent(key)}` : null;
}

export const formatA = (a) => (Number.isFinite(a) ? String(Number(a.toPrecision(7))) : "");
const fixed = (value, digits) => (Number.isFinite(value) ? value.toFixed(digits) : "");

export function csvCell(value) {
  const text = String(value ?? "");
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export const CSV_COLUMNS = ["object", "number", "name", "a_au", "e", "i_deg", "H", "U", "orbit_type",
  "neo", "pha", "section"];

/** The rows as CSV, in pieces of `size` lines. Unnumbered objects need keys for their designation. */
export function* csvChunks(cat, rows, names, keys, size = 20000) {
  yield `${CSV_COLUMNS.join(",")}\n`;
  for (let lo = 0; lo < rows.length; lo += size) {
    const lines = [];
    for (let k = lo; k < Math.min(lo + size, rows.length); k++) {
      const r = rows[k];
      const number = rowNumber(cat, r);
      lines.push([
        rowLabel(cat, r, names, keys), number ?? "", (number && names?.get(number)) || "",
        formatA(cat.columns.a[r]), fixed(eOf(cat, r), 5), fixed(iOf(cat, r), 3), fixed(hOf(cat, r), 2),
        uOf(cat, r), cat.columns.orbit_type[r], hasFlag(cat, r, "neo") ? 1 : 0, hasFlag(cat, r, "pha") ? 1 : 0,
        cat.sections[cat.columns.section[r]] ?? "",
      ].map(csvCell).join(","));
    }
    yield `${lines.join("\n")}\n`;
  }
}

// ---- Views, reference marks and URL state ----

export const PRESETS = {
  inner: { label: "Inner solar system", a: [0.5, 5.6], e: [0, 1], i: [0, 60], log: false },
  main: { label: "Main belt", a: [1.75, 3.75], e: [0, 0.45], i: [0, 35], log: false },
  outer: { label: "Outer solar system", a: [5, 200], e: [0, 1], i: [0, 90], log: true },
  all: { label: "Whole catalogue", a: [0.3, 10000], e: [0, 1], i: [0, 180], log: true },
};
export const DEFAULT_PRESET = "inner";

export const ONLY = {
  neo: "Near-Earth objects",
  neo_1km: "NEOs ≥ 1 km",
  pha: "Potentially hazardous",
  named: "Named objects",
  critical_list: "Critical list",
};

export const SECTION_NAMES = ["Numbered", "Unnumbered, multi-opposition", "One-opposition"];

export function presetView(key) {
  const preset = PRESETS[key] ?? PRESETS[DEFAULT_PRESET];
  return { preset: PRESETS[key] ? key : DEFAULT_PRESET, a: [...preset.a], e: [...preset.e], i: [...preset.i], log: preset.log };
}

const within = (value, [lo, hi]) => value >= lo && value <= hi;

/** The most detailed preset that shows an object with these elements. */
export function presetFor(a, e, i) {
  for (const key of ["main", "inner", "outer", "all"]) {
    const p = PRESETS[key];
    if (within(a, p.a) && within(e, p.e) && within(i, p.i)) return key;
  }
  return "all";
}

export const contains = (view, a, e, i) => within(a, view.a) && within(e, view.e) && within(i, view.i);

export const PLANETS = PLANET_ELEMENTS.map(([name, base]) => ({ name, a: base[0], e: base[1], i: Math.abs(base[2]) }));
// Which planet names to keep when labels would collide, most useful first.
export const PLANET_LABEL_ORDER = ["Earth", "Jupiter", "Mars", "Neptune", "Saturn", "Uranus", "Venus", "Mercury"];

/** Ticks at 1, 2 and 5 × 10^k for a log a axis spanning at least a decade, or null to let Plotly choose. */
export function logTicks([lo, hi], { width = Infinity, gap = 54 } = {}) {
  if (!(lo > 0) || hi / lo < 10) return null;
  // 1-2-5 when neighbouring labels (0.3 of a decade apart) have room, else every decade, else every other one.
  const perDecade = width / Math.log10(hi / lo);
  const [mantissas, step] = perDecade * Math.log10(2) >= gap ? [[1, 2, 5], 1] : perDecade >= gap ? [[1], 1] : [[1], 2];
  const values = [];
  for (let power = Math.floor(Math.log10(lo)); power <= Math.ceil(Math.log10(hi)); power++) {
    if (power % step) continue;
    for (const mantissa of mantissas) {
      const value = Number((mantissa * 10 ** power).toPrecision(6));
      if (value >= lo && value <= hi) values.push(value);
    }
  }
  return { tickvals: values, ticktext: values.map((v) => v.toLocaleString("en-US", { maximumFractionDigits: 3 })) };
}
const NEPTUNE_A = PLANETS.find((p) => p.name === "Neptune").a;

// Mean-motion resonances: the object's period over the planet's, so a = a_planet × ratio^(2/3).
// Listed by priority: where labels would collide, the earlier one is kept.
export const RESONANCES = [
  ["3:1", JUPITER_A, 1 / 3], ["2:1", JUPITER_A, 1 / 2], ["5:2", JUPITER_A, 2 / 5], ["3:2", JUPITER_A, 2 / 3],
  ["4:1", JUPITER_A, 1 / 4], ["7:3", JUPITER_A, 3 / 7],
  ["3:2", NEPTUNE_A, 3 / 2], ["2:1", NEPTUNE_A, 2], ["5:2", NEPTUNE_A, 5 / 2], ["5:3", NEPTUNE_A, 5 / 3],
  ["4:3", NEPTUNE_A, 4 / 3],
].map(([label, planetA, ratio]) => ({ label, planet: planetA === JUPITER_A ? "Jupiter" : "Neptune", a: planetA * ratio ** (2 / 3) }));

// Curves of constant perihelion distance on the a–e panel: e = 1 − q/a; objects above them cross in.
export const PERIHELION_LINES = [
  { q: 1.3, label: "q = 1.3 au" },
  { q: 1.665, label: "q = 1.665 au" },
  { q: NEPTUNE_A, label: `q = ${NEPTUNE_A.toFixed(1)} au` },
];

/** A perihelion line helps only in views that start near q and do not reach far beyond it. */
export const showsPerihelionLine = (q, view) => q >= view.a[0] / 1.5 && q >= view.a[1] / 20 && q < view.a[1];

/** Points along e = 1 − q/a across the view, or null if the curve misses it. */
export function perihelionCurve(q, view, steps = 160) {
  const [a0, a1] = view.a;
  if (a1 <= q) return null;
  const start = Math.max(a0, q);
  const edges = cellEdges([start, a1], steps, view.log);
  const a = [], e = [];
  for (const value of edges) {
    a.push(value);
    e.push(1 - q / value);
  }
  return e.some((v) => within(v, view.e)) ? { a, e } : null;
}

/** Where the line q = a(1 − e) leaves the view: through the top edge, or else at the right edge. */
export function perihelionExit(q, view) {
  const [a0, a1] = view.a;
  const top = view.e[1];
  if (top < 1) {
    const a = q / (1 - top);
    if (a >= a0 && a < a1) return { a, e: top, atTop: true };
  }
  return { a: a1, e: 1 - q / a1, atTop: false };
}

const listParam = (text, max) => {
  if (text === null) return null;
  const values = text.split(",").filter((s) => /^\d+$/.test(s)).map(Number).filter((v) => v <= max);
  return [...new Set(values)].sort((x, y) => x - y);
};

function rangeParam(text, lo, hi) {
  const parts = (text ?? "").split(",").map(Number);
  if (parts.length !== 2 || !parts.every(Number.isFinite)) return null;
  const range = [Math.max(lo, parts[0]), Math.min(hi, parts[1])];
  return range[0] < range[1] ? range : null;
}

const numberParam = (text) => (text !== null && text.trim() !== "" && Number.isFinite(Number(text)) ? Number(text) : null);

/** Page state from the query string; anything unreadable falls back to its default. */
export function parseState(search) {
  const p = new URLSearchParams(search);
  const preset = PRESETS[p.get("view")] ? p.get("view") : null;
  const view = presetView(preset ?? DEFAULT_PRESET);
  const custom = { a: rangeParam(p.get("a"), 1e-3, 1e6), e: rangeParam(p.get("e"), 0, 1), i: rangeParam(p.get("i"), 0, 180) };
  for (const key of ["a", "e", "i"]) if (custom[key]) view[key] = custom[key];
  if (p.has("log")) view.log = p.get("log") === "1";
  const isCustom = Boolean(custom.a || custom.e || custom.i || p.has("log"));
  if (isCustom) view.preset = null;
  const u = p.get("u");
  return {
    types: listParam(p.get("types"), 63),
    sections: listParam(p.get("sections"), 2),
    only: ONLY[p.get("only")] ? p.get("only") : "",
    h: [numberParam(p.get("hmin")), numberParam(p.get("hmax"))],
    u: u !== null && /^\d$/.test(u) ? Number(u) : null,
    view,
    explicitView: Boolean(preset) || isCustom,
    mark: p.get("mark")?.trim() || null,
    refs: p.get("refs") !== "0",
  };
}

const short = (value) => String(Number(value.toPrecision(5)));

/** Query string for the state, leaving out defaults. */
export function serializeState(state) {
  const parts = [];
  const add = (key, value) => parts.push(`${key}=${encodeURIComponent(value).replaceAll("%2C", ",")}`);
  if (state.types) add("types", state.types.join(","));
  if (state.sections) add("sections", state.sections.join(","));
  if (state.only) add("only", state.only);
  if (state.h[0] !== null) add("hmin", String(state.h[0]));
  if (state.h[1] !== null) add("hmax", String(state.h[1]));
  if (state.u !== null) add("u", String(state.u));
  const view = state.view;
  if (view.preset) {
    if (view.preset !== DEFAULT_PRESET) add("view", view.preset);
  } else {
    for (const key of ["a", "e", "i"]) add(key, view[key].map(short).join(","));
    add("log", view.log ? "1" : "0");
  }
  if (state.mark) add("mark", state.mark);
  if (!state.refs) add("refs", "0");
  return parts.join("&");
}
