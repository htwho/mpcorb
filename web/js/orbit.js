// Orbital quantities derived from an MPCORB record, and two-body positions for the orbit diagram.
import { unpackDate } from "./designations.js";

export const JUPITER_A = 5.2026; // au, for the Tisserand parameter
const DEG = Math.PI / 180;
const J2000 = 2451545.0;

export const ORBIT_TYPES = {
  0: "Other (mostly main belt)",
  1: "Atira",
  2: "Aten",
  3: "Apollo",
  4: "Amor",
  5: "Mars-crosser (q < 1.665 au)",
  6: "Hungaria",
  7: "Type 7 (MPC internal)",
  8: "Hilda",
  9: "Jupiter Trojan",
  10: "Distant object",
};

export const FLAG_BITS = [
  { bit: 0x0800, key: "neo", label: "Near-Earth object" },
  { bit: 0x1000, key: "neo_1km", label: "NEO of 1 km or larger" },
  { bit: 0x2000, key: "one_opposition_earlier", label: "One-opposition object seen at an earlier opposition" },
  { bit: 0x4000, key: "critical_list", label: "Critical-list numbered object" },
  { bit: 0x8000, key: "pha", label: "Potentially hazardous asteroid" },
];

// MPC uncertainty parameter U: expected in-orbit longitude runoff over a decade.
export const U_RUNOFF = {
  0: "< 1.0″", 1: "< 4.4″", 2: "< 19.6″", 3: "< 1.4′", 4: "< 6.4′",
  5: "< 28.2′", 6: "< 2.1°", 7: "< 9.2°", 8: "< 41°", 9: "> 41°",
};

export function describeU(value) {
  if (value === "" || value === undefined) return "not given";
  if (value in U_RUNOFF) return `longitude runoff ${U_RUNOFF[value]} per decade`;
  if (value === "E") return "eccentricity was assumed";
  if (value === "D") return "double (or multiple) designation involved";
  if (value === "F") return "eccentricity assumed; double designation involved";
  return "unrecognised value";
}

export function decodeFlags(hex) {
  const value = /^[0-9A-Fa-f]{1,4}$/.test(hex ?? "") ? parseInt(hex, 16) : 0;
  const type = value & 0x3f;
  return {
    value,
    hex: (hex || "0000").toUpperCase(),
    orbitType: { code: type, label: ORBIT_TYPES[type] ?? `Undefined value ${type}` },
    bits: FLAG_BITS.filter((flag) => (value & flag.bit) !== 0),
  };
}

export const num = (text) => {
  if (text === undefined || text === null || String(text).trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
};

export function jdFromDate(iso) {
  let [year, month, day] = iso.split("-").map(Number);
  if (month <= 2) { year -= 1; month += 12; }
  const century = Math.floor(year / 100);
  const b = 2 - century + Math.floor(century / 4);
  return Math.floor(365.25 * (year + 4716)) + Math.floor(30.6001 * (month + 1)) + day + b - 1524.5;
}

/** Calendar date (Gregorian) of a Julian date, as YYYY-MM-DD. */
export function dateFromJD(jd) {
  const z = Math.floor(jd + 0.5);
  const f = jd + 0.5 - z;
  const alpha = Math.floor((z - 1867216.25) / 36524.25);
  const a = z < 2299161 ? z : z + 1 + alpha - Math.floor(alpha / 4);
  const b = a + 1524;
  const c = Math.floor((b - 122.1) / 365.25);
  const d = Math.floor(365.25 * c);
  const e = Math.floor((b - d) / 30.6001);
  const day = Math.floor(b - d - Math.floor(30.6001 * e) + f);
  const month = e < 14 ? e - 1 : e - 13;
  const year = month > 2 ? c - 4716 : c - 4715;
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function elementsOf(record) {
  return {
    a: num(record.a), e: num(record.e), i: num(record.incl), node: num(record.node),
    peri: num(record.peri), M: num(record.M), n: num(record.n),
  };
}

export function derive(record) {
  const { a, e, i, M, n } = elementsOf(record);
  const epochDate = unpackDate(record.epoch);
  const epochJD = epochDate ? jdFromDate(epochDate) : null;
  const out = { epochDate, epochJD, q: null, Q: null, period: null, tisserand: null, lastPerihelion: null, nextPerihelion: null };
  if (a === null || e === null || a <= 0 || e < 0 || e >= 1) return out;
  out.q = a * (1 - e);
  out.Q = a * (1 + e);
  out.period = a ** 1.5;
  if (i !== null) out.tisserand = JUPITER_A / a + 2 * Math.cos(i * DEG) * Math.sqrt((a / JUPITER_A) * (1 - e * e));
  if (epochJD !== null && M !== null && n) {
    out.lastPerihelion = epochJD - M / n;
    out.nextPerihelion = out.lastPerihelion + 360 / n;
  }
  return out;
}

export function solveKepler(meanAnomaly, e) {
  const M = ((meanAnomaly % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
  let E = e < 0.8 ? M : Math.PI;
  for (let k = 0; k < 50; k++) {
    const step = (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E));
    E -= step;
    if (Math.abs(step) < 1e-12) break;
  }
  return E;
}

/** Heliocentric ecliptic position (au) at eccentric anomaly E. Angles in degrees except E. */
function positionAt({ a, e, i, node, peri }, E) {
  const xp = a * (Math.cos(E) - e);
  const yp = a * Math.sqrt(1 - e * e) * Math.sin(E);
  const [cw, sw, cO, sO, ci, si] = [Math.cos(peri * DEG), Math.sin(peri * DEG), Math.cos(node * DEG),
    Math.sin(node * DEG), Math.cos(i * DEG), Math.sin(i * DEG)];
  return {
    x: (cw * cO - sw * sO * ci) * xp + (-sw * cO - cw * sO * ci) * yp,
    y: (cw * sO + sw * cO * ci) * xp + (-sw * sO + cw * cO * ci) * yp,
    z: (sw * si) * xp + (cw * si) * yp,
  };
}

export function orbitPath(elements, steps = 360) {
  const x = [], y = [];
  for (let k = 0; k <= steps; k++) {
    const p = positionAt(elements, (2 * Math.PI * k) / steps);
    x.push(p.x); y.push(p.y);
  }
  return { x, y };
}

export function positionFromMeanAnomaly(elements) {
  const E = solveKepler(elements.M * DEG, elements.e);
  const p = positionAt(elements, E);
  return { ...p, r: Math.hypot(p.x, p.y, p.z) };
}

// Approximate Keplerian elements of the planets, J2000 ecliptic (Standish, JPL; valid 1800-2050).
// [a, e, I, L, long. perihelion, long. node] and their rates per Julian century.
export const PLANET_ELEMENTS = [
  ["Mercury", [0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593],
    [0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081]],
  ["Venus", [0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255],
    [0.00000390, -0.00004107, -0.00078890, 58517.81538729, 0.00268329, -0.27769418]],
  ["Earth", [1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0],
    [0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0]],
  ["Mars", [1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891],
    [0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343]],
  ["Jupiter", [5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909],
    [-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106]],
  ["Saturn", [9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448],
    [-0.00125060, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794]],
  ["Uranus", [19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503],
    [-0.00196176, -0.00004397, -0.00242939, 428.48202785, 0.40805281, 0.04240589]],
  ["Neptune", [30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574],
    [0.00026291, 0.00005105, 0.00035372, 218.45945325, -0.32241464, -0.00508664]],
];

/** Planets to draw: always Mercury-Jupiter, plus outer planets the object's orbit reaches toward. */
export function planetsAt(jd, aphelion = 0) {
  const T = (jd - J2000) / 36525;
  return PLANET_ELEMENTS
    .filter(([name, base]) => base[0] <= 5.3 || base[0] <= aphelion * 1.25)
    .map(([name, base, rate]) => {
      const [a, e, I, L, varpi, node] = base.map((value, k) => value + rate[k] * T);
      const elements = { a, e, i: I, node, peri: varpi - node, M: L - varpi };
      return { name, elements, path: orbitPath(elements, 240), position: positionFromMeanAnomaly(elements) };
    });
}
