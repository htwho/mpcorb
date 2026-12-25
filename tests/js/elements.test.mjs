import { test } from "node:test";
import assert from "node:assert/strict";
import {
  brightest, cellEdges, contains, countBy, csvCell, csvChunks, density, eOf, hOf, iOf, inView, makeCatalogue,
  logTicks, parseState, perihelionCurve, presetFor, presetView, RESONANCES, rowHref, rowLabel, selectRows, serializeState,
  perihelionExit, showsPerihelionLine, uOf,
} from "../../web/js/elements.js";

const U_CODES = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "E", "D", "F"];
const BITS = { neo: 1, neo_1km: 2, pha: 4, critical_list: 8, one_opposition_earlier: 16, named: 32 };
const COLUMNS = [["number", Uint32Array], ["a", Float32Array], ["e", Uint16Array], ["i", Uint16Array], ["H", Int16Array],
  ["U", Uint8Array], ["orbit_type", Uint8Array], ["flags", Uint8Array], ["section", Uint8Array]];

/** The build's layout (pipeline/build.py _write_elements), written in JS for the tests. */
function encode(objects, numbered) {
  const n = objects.length;
  const quantize = (v, top) => (v === null ? 65535 : Math.round((Math.min(Math.max(v, 0), top) * 65534) / top));
  const values = {
    number: objects.map((o) => o.number ?? 0), a: objects.map((o) => o.a),
    e: objects.map((o) => quantize(o.e, 1)), i: objects.map((o) => quantize(o.i, 180)),
    H: objects.map((o) => (o.H === null ? -32768 : Math.round(o.H * 100))),
    U: objects.map((o) => (U_CODES.includes(o.U) ? U_CODES.indexOf(o.U) : 255)),
    orbit_type: objects.map((o) => o.type ?? 0),
    flags: objects.map((o) => (o.flags ?? []).reduce((sum, name) => sum | BITS[name], 0)),
    section: objects.map((o) => o.section ?? (o.number ? 0 : 1)),
  };
  const parts = [];
  const columns = [];
  let offset = 0;
  for (const [name, Type] of COLUMNS) {
    const bytes = new Uint8Array(Type.from(values[name]).buffer);
    const width = Type.BYTES_PER_ELEMENT;
    const planes = new Uint8Array(n * width);
    for (let k = 0; k < n; k++) for (let b = 0; b < width; b++) planes[b * n + k] = bytes[k * width + b];
    const type = { Uint32Array: "uint32", Float32Array: "float32", Uint16Array: "uint16", Int16Array: "int16", Uint8Array: "uint8" }[Type.name];
    const extra = {
      e: { scale: 1 / 65534, missing: 65535 }, i: { scale: 180 / 65534, missing: 65535 }, H: { scale: 0.01, missing: -32768 },
      U: { codes: U_CODES, missing: 255 }, flags: { bits: BITS }, section: { values: ["numbered", "unnumbered", "one-opposition"] },
    }[name] ?? {};
    columns.push({ name, type, offset, ...extra });
    parts.push(planes);
    offset += planes.length;
  }
  const all = new Uint8Array(offset);
  let at = 0;
  for (const part of parts) { all.set(part, at); at += part.length; }
  const index = { rows: n, numbered, columns, orbit_types: { 0: "Other (mostly main belt)", 4: "Amor", 9: "Jupiter Trojan", 10: "Distant object" } };
  return makeCatalogue(index, all);
}

const OBJECTS = [
  { number: 1, a: 2.7655526, e: 0.0796923, i: 10.58803, H: 3.34, U: "0", flags: ["critical_list", "named"] },
  { number: 433, a: 1.4582437, e: 0.222878, i: 10.82855, H: 10.4, U: "0", type: 4, flags: ["neo", "neo_1km", "named"] },
  { number: 624, a: 5.2467, e: 0.0236, i: 18.17, H: 7.2, U: "0", type: 9, flags: ["named"] },
  { number: 136199, a: 67.86, e: 0.437, i: 44.1, H: -1.26, U: "1", type: 10, flags: ["named"] },
  { number: 5000, a: 2.42, e: 0.15, i: 3.2, H: null, U: "", flags: [] },
  { a: 1.11, e: 0.42, i: 5.5, H: 21.5, U: "5", type: 4, flags: ["neo", "pha"] },
  { a: 2.95, e: null, i: 2.0, H: 18.0, U: "E", section: 2, flags: [] },
];
const KEYS = ["2013RY194", "2026DM18"];
const cat = encode(OBJECTS, 5);
const ALL = { types: null, sections: null, only: "", h: [null, null], u: null };
const names = new Map([[1, "Ceres"], [433, "Eros"], [624, "Hektor"], [136199, "Eris"]]);

test("columns decode from byte planes", () => {
  assert.equal(cat.n, 7);
  assert.equal(cat.columns.a[0], Math.fround(2.7655526));
  assert.ok(Math.abs(eOf(cat, 0) - 0.0796923) <= cat.eScale / 2);
  assert.ok(Math.abs(iOf(cat, 0) - 10.58803) <= cat.iScale / 2);
  assert.equal(hOf(cat, 0), 3.34);
  assert.ok(Number.isNaN(hOf(cat, 4)) && Number.isNaN(eOf(cat, 6)));
  assert.equal(uOf(cat, 6), "E");
  assert.equal(uOf(cat, 4), "");
  assert.throws(() => makeCatalogue({ rows: 7, numbered: 5, columns: [{ name: "a", type: "float32", offset: 0 }] }, new Uint8Array(28)),
    /no number, e, i/);
});

test("filters", () => {
  const pick = (filters) => Array.from(selectRows(cat, { ...ALL, ...filters }));
  assert.deepEqual(pick({}), [0, 1, 2, 3, 4, 5, 6]);
  assert.deepEqual(pick({ types: [4] }), [1, 5]);
  assert.deepEqual(pick({ types: [] }), []);
  assert.deepEqual(pick({ sections: [1, 2] }), [5, 6]);
  assert.deepEqual(pick({ only: "neo" }), [1, 5]);
  assert.deepEqual(pick({ only: "pha" }), [5]);
  assert.deepEqual(pick({ h: [3.34, 10.4] }), [0, 1, 2], "H bounds are inclusive and skip blank H");
  assert.deepEqual(pick({ h: [null, 0] }), [3]);
  assert.deepEqual(pick({ u: 0 }), [0, 1, 2], "U letters and blanks fail any U limit");
  assert.deepEqual(pick({ u: 5, only: "neo" }), [1, 5]);
});

test("view ranges, cells and counts", () => {
  const all = selectRows(cat, ALL);
  const inner = presetView("inner");
  assert.deepEqual(Array.from(inView(cat, all, inner)), [0, 1, 2, 4, 5], "no blank e, no distant object");
  const edge = { a: [Math.fround(1.4582437), Math.fround(2.7655526)], e: [0, 1], i: [0, 180], log: false };
  assert.deepEqual(Array.from(inView(cat, all, edge)), [0, 1, 4], "a bounds are inclusive");

  const rows = inView(cat, all, inner);
  const grid = density(cat, rows, inner, 51, 10);
  assert.equal(grid.ae.reduce((s, v) => s + v, 0), rows.length);
  assert.equal(grid.ai.reduce((s, v) => s + v, 0), rows.length);
  const cx = Math.floor(((2.7655526 - 0.5) / 5.1) * 51);
  assert.equal(grid.ae[0 * 51 + cx], 1, "Ceres: e row 0");
  assert.equal(grid.ai[1 * 51 + cx], 1, "Ceres: i row 1 of 10 over 0–60°");
  const logView = { a: [1, 100], e: [0, 1], i: [0, 180], log: true };
  const logGrid = density(cat, inView(cat, all, logView), logView, 2, 1);
  assert.deepEqual(Array.from(logGrid.ae), [5, 1], "log a cells: 1–10 au and 10–100 au");
  assert.deepEqual(cellEdges([1, 100], 2, true), [1, 10, 100]);
  assert.deepEqual(Array.from(countBy(cat.columns.orbit_type, all, 16).slice(0, 5)), [3, 0, 0, 0, 2]);
});

test("brightest, labels and links", () => {
  const all = selectRows(cat, ALL);
  assert.deepEqual(brightest(cat, all, 3), [3, 0, 2]);
  assert.deepEqual(brightest(cat, all, 10), [3, 0, 2, 1, 6, 5], "blank H left out");
  assert.equal(rowLabel(cat, 1, names, null), "(433) Eros");
  assert.equal(rowLabel(cat, 4, names, null), "(5000)");
  assert.equal(rowLabel(cat, 5, names, null), "Unnumbered object");
  assert.equal(rowLabel(cat, 5, names, KEYS), "2013 RY194");
  assert.equal(rowHref(cat, 1, null), "object.html?id=433");
  assert.equal(rowHref(cat, 6, null), null);
  assert.equal(rowHref(cat, 6, KEYS), "object.html?id=2026DM18");
});

test("CSV", () => {
  assert.equal(csvCell('He said "hi", twice'), '"He said ""hi"", twice"');
  assert.equal(csvCell("Eros"), "Eros");
  const text = [...csvChunks(cat, Uint32Array.from([1, 5]), names, KEYS, 1)].join("");
  assert.deepEqual(text.trim().split("\n"), [
    "object,number,name,a_au,e,i_deg,H,U,orbit_type,neo,pha,section",
    "(433) Eros,433,Eros,1.458244,0.22288,10.827,10.40,0,4,1,0,numbered",
    "2013 RY194,,,1.11,0.42000,5.499,21.50,5,4,1,1,unnumbered",
  ]);
});

test("views and reference marks", () => {
  assert.equal(presetFor(2.7655526, 0.0797, 10.6), "main");
  assert.equal(presetFor(1.458, 0.223, 10.8), "inner");
  assert.equal(presetFor(39.5, 0.25, 17.1), "outer");
  assert.equal(presetFor(506, 0.85, 11.9), "all");
  assert.ok(contains(presetView("main"), 2.77, 0.08, 10.6));
  const resonance = (label, planet) => RESONANCES.find((r) => r.label === label && r.planet === planet).a;
  assert.ok(Math.abs(resonance("3:1", "Jupiter") - 2.501) < 0.001);
  assert.ok(Math.abs(resonance("3:2", "Jupiter") - 3.970) < 0.001);
  assert.ok(Math.abs(resonance("3:2", "Neptune") - 39.40) < 0.01);
  const shown = (key) => [1.3, 1.665, 30.07].filter((q) => showsPerihelionLine(q, presetView(key)));
  assert.deepEqual(shown("inner"), [1.3, 1.665]);
  assert.deepEqual(shown("main"), [1.3, 1.665]);
  assert.deepEqual(shown("outer"), [30.07]);
  assert.deepEqual(shown("all"), []);
  const curve = perihelionCurve(1.3, presetView("inner"), 10);
  assert.equal(curve.a[0], 1.3);
  assert.equal(curve.e[0], 0);
  assert.ok(Math.abs(curve.e[10] - (1 - 1.3 / 5.6)) < 1e-12);
  assert.equal(perihelionCurve(30.07, presetView("inner")), null);
  // The main-belt view tops out at e = 0.45, so q = 1.3 au leaves through the top at a = 1.3 / 0.55.
  const exit = perihelionExit(1.3, presetView("main"));
  assert.equal(exit.atTop, true);
  assert.ok(Math.abs(exit.a - 1.3 / 0.55) < 1e-12);
  assert.equal(exit.e, 0.45);
  // With e up to 1 the line never reaches the top, so it ends at the right edge.
  assert.deepEqual(perihelionExit(1.3, presetView("inner")), { a: 5.6, e: 1 - 1.3 / 5.6, atTop: false });
  assert.deepEqual(logTicks([5, 200]).tickvals, [5, 10, 20, 50, 100, 200]);
  assert.deepEqual(logTicks([0.3, 10000]).ticktext, ["0.5", "1", "2", "5", "10", "20", "50", "100", "200", "500",
    "1,000", "2,000", "5,000", "10,000"]);
  assert.equal(logTicks([2, 9]), null, "under a decade, Plotly picks the ticks");
  // Narrower plots fall back to every decade, then every other decade.
  assert.deepEqual(logTicks([0.3, 10000], { width: 340, gap: 58 }).tickvals, [1, 10, 100, 1000, 10000]);
  assert.deepEqual(logTicks([0.3, 10000], { width: 200, gap: 58 }).tickvals, [1, 100, 10000]);
  assert.equal(logTicks([0.3, 10000], { width: 960, gap: 58 }).tickvals.length, 14);
});

test("URL state round-trips and ignores what it cannot read", () => {
  const empty = parseState("");
  assert.equal(serializeState(empty), "");
  assert.equal(empty.view.preset, "inner");
  assert.equal(empty.explicitView, false);

  const state = parseState("?types=9,4,4,99&sections=0&only=pha&hmin=15.5&hmax=22&u=3&view=main&mark=433&refs=0");
  assert.deepEqual(state.types, [4, 9]);
  assert.deepEqual(state.sections, [0]);
  assert.equal(state.only, "pha");
  assert.deepEqual(state.h, [15.5, 22]);
  assert.equal(state.u, 3);
  assert.equal(state.view.preset, "main");
  assert.equal(state.explicitView, true);
  assert.equal(state.mark, "433");
  assert.equal(state.refs, false);
  assert.equal(serializeState(state), "types=4,9&sections=0&only=pha&hmin=15.5&hmax=22&u=3&view=main&mark=433&refs=0");

  const custom = parseState("?a=2.1,3.3&e=0,0.3&i=0,20&log=0");
  assert.equal(custom.view.preset, null);
  assert.deepEqual(custom.view.a, [2.1, 3.3]);
  assert.equal(serializeState(parseState(`?${serializeState(custom)}`)), serializeState(custom));
  assert.equal(parseState("?mark=2013%20RY194").mark, "2013 RY194");
  assert.equal(serializeState(parseState("?mark=2013%20RY194")), "mark=2013%20RY194");

  const bad = parseState("?types=x&only=everything&hmin=abc&u=12&view=nowhere&a=3,2&e=0.5");
  assert.deepEqual(bad.types, []);
  assert.equal(bad.only, "");
  assert.deepEqual(bad.h, [null, null]);
  assert.equal(bad.u, null);
  assert.equal(bad.view.preset, "inner", "unreadable ranges leave the default view");
});
