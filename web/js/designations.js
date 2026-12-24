// MPC packed numbers, packed provisional designations and packed dates.
// Mirrors pipeline/designations.py; see https://www.minorplanetcenter.net/iau/info/PackedDes.html

export const BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
const CENTURY = { I: 1800, J: 1900, K: 2000 };
const HALF_MONTH = "ABCDEFGHJKLMNOPQRSTUVWXY";
const SECOND_LETTER = "ABCDEFGHJKLMNOPQRSTUVWXYZ";
const SURVEYS = { PLS: "P-L", T1S: "T-1", T2S: "T-2", T3S: "T-3" };

function base62(text) {
  let value = 0;
  for (const char of text) {
    const index = BASE62.indexOf(char);
    if (index < 0) return null;
    value = value * 62 + index;
  }
  return value;
}

export function unpackNumber(packed) {
  const text = String(packed).trim();
  if (text.length !== 5) return null;
  if (/^\d{5}$/.test(text)) return Number(text);
  if (text[0] === "~") {
    const value = base62(text.slice(1));
    return value === null ? null : 620000 + value;
  }
  const head = BASE62.indexOf(text[0]);
  if (head < 10 || !/^\d{4}$/.test(text.slice(1))) return null;
  return head * 10000 + Number(text.slice(1));
}

export function packNumber(number) {
  if (number < 100000) return String(number).padStart(5, "0");
  if (number < 620000) return BASE62[Math.floor(number / 10000)] + String(number % 10000).padStart(4, "0");
  let value = number - 620000;
  let out = "";
  for (let i = 0; i < 4; i++) { out = BASE62[value % 62] + out; value = Math.floor(value / 62); }
  return "~" + out;
}

export function unpackProvisional(packed) {
  const text = String(packed).trim();
  if (text.length !== 7) return null;
  const survey = SURVEYS[text.slice(0, 3)];
  if (survey && /^\d{4}$/.test(text.slice(3))) return `${Number(text.slice(3))} ${survey}`;
  if (text[0] === "_") {
    const yearIndex = BASE62.indexOf(text[1]);
    const value = base62(text.slice(3));
    if (yearIndex < 0 || value === null || !HALF_MONTH.includes(text[2])) return null;
    return `${2000 + yearIndex} ${text[2]}${SECOND_LETTER[value % 25]}${620 + Math.floor(value / 25)}`;
  }
  if (!(text[0] in CENTURY) || !/^\d\d$/.test(text.slice(1, 3)) || !HALF_MONTH.includes(text[3])) return null;
  const tens = BASE62.indexOf(text[4]);
  if (tens < 0 || !/\d/.test(text[5]) || !SECOND_LETTER.includes(text[6])) return null;
  const cycle = tens * 10 + Number(text[5]);
  const year = CENTURY[text[0]] + Number(text.slice(1, 3));
  return `${year} ${text[3]}${text[6]}${cycle || ""}`;
}

/** Search key of a readable designation: no spaces, upper case. */
export function designationKey(text) {
  return String(text).replace(/\s+/g, "").toUpperCase();
}

/** '2013RY194' -> '2013 RY194', '4847P-L' -> '4847 P-L', 'A900MA' -> 'A900 MA'. */
export function displayDesignation(key) {
  return String(key).replace(/^(\d{4}|[AB]\d{3})(?=[A-Z])/, "$1 ");
}

export function unpackDate(packed) {
  const text = String(packed).trim();
  if (text.length !== 5 || !(text[0] in CENTURY) || !/^\d\d$/.test(text.slice(1, 3))) return null;
  const month = BASE62.indexOf(text[3]);
  const day = BASE62.indexOf(text[4]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const year = CENTURY[text[0]] + Number(text.slice(1, 3));
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

const DESIGNATION_PATTERNS = [/^\d{4} ?[A-Z]{2}\d*$/, /^\d{4} ?(P-L|T-[123])$/, /^[AB]\d{3} ?[A-Z]{2}$/];

/**
 * Interpret what someone typed into the search box.
 * Returns {kind: "number", number}, {kind: "designation", key, label}, {kind: "name", text} or null.
 */
export function parseQuery(input) {
  const text = String(input ?? "").trim().replace(/\s+/g, " ");
  if (!text) return null;
  const inParens = text.match(/^\((\d+)\)(?: .*)?$/) || text.match(/\((\d+)\)$/);
  if (inParens) return { kind: "number", number: Number(inParens[1]) };
  if (/^\d+$/.test(text)) {
    const number = Number(text);
    return number > 0 ? { kind: "number", number } : null;
  }
  if (/^([A-Za-z]\d{4}|~[0-9A-Za-z]{4})$/.test(text)) {
    const number = unpackNumber(text);
    if (number) return { kind: "number", number };
  }
  if (text.length === 7 && !text.includes(" ")) {
    const readable = unpackProvisional(text);
    if (readable) return { kind: "designation", key: designationKey(readable), label: readable };
  }
  const upper = text.toUpperCase();
  if (DESIGNATION_PATTERNS.some((pattern) => pattern.test(upper))) {
    const key = designationKey(upper);
    return { kind: "designation", key, label: displayDesignation(key) };
  }
  return { kind: "name", text };
}
