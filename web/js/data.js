// Loading the static data files under data/ and finding objects in the shards.
import { parseQuery } from "./designations.js";

const DATA_ROOT = "data/";
const jsonCache = new Map();
const shardCache = new Map();

function remember(cache, key, promise) {
  cache.set(key, promise);
  promise.catch(() => cache.delete(key)); // let a later call retry after a network error
  return promise;
}

export function fetchJSON(path) {
  if (jsonCache.has(path)) return jsonCache.get(path);
  return remember(jsonCache, path, fetch(DATA_ROOT + path).then((response) => {
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
  }));
}

/** GitHub Pages serves .gz files as-is, so decompress in the browser (unless a server already did). */
function gunzip(bytes) {
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return new Response(bytes);
  if (typeof DecompressionStream === "undefined") {
    throw new Error("This browser cannot decompress the data files (DecompressionStream is missing).");
  }
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")));
}

/** Text of a .gz data file. */
async function fetchGzipText(path) {
  const response = await fetch(DATA_ROOT + path);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return gunzip(new Uint8Array(await response.arrayBuffer())).text();
}

/** Contents of a .gz data file as bytes; onProgress(received, total) runs as it downloads. */
export async function fetchGzipBytes(path, onProgress = () => {}) {
  const response = await fetch(DATA_ROOT + path);
  if (!response.ok) {
    const error = new Error(`${path}: HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  const total = Number(response.headers.get("content-length")) || null;
  let bytes;
  if (response.body?.getReader) {
    const reader = response.body.getReader();
    const chunks = [];
    let received = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.length;
      onProgress(received, total);
    }
    bytes = new Uint8Array(received);
    let at = 0;
    for (const chunk of chunks) { bytes.set(chunk, at); at += chunk.length; }
  } else {
    bytes = new Uint8Array(await response.arrayBuffer());
    onProgress(bytes.length, total);
  }
  return new Uint8Array(await gunzip(bytes).arrayBuffer());
}

/** Lines of a .gz text file (cached, like the shards). */
export function fetchGzipLines(path) {
  if (shardCache.has(path)) return shardCache.get(path);
  return remember(shardCache, path, fetchGzipText(path).then((text) => {
    if (text === null) throw new Error(`${path}: HTTP 404`);
    const lines = text.split("\n");
    if (lines[lines.length - 1] === "") lines.pop();
    return lines;
  }));
}

export function parseTSV(text, hasHeader = true) {
  const lines = text.split("\n").filter((line) => line.length > 0);
  const rows = lines.map((line) => line.split("\t"));
  return hasHeader ? { columns: rows[0], rows: rows.slice(1) } : { columns: null, rows };
}

function loadShard(path, hasHeader = true) {
  if (shardCache.has(path)) return shardCache.get(path);
  return remember(shardCache, path, fetchGzipText(path).then((text) => (text === null ? null : parseTSV(text, hasHeader))));
}

const pad4 = (value) => String(value).padStart(4, "0");

/** Index of the last entry <= key in a sorted array (code-unit order, as the build sorts). */
export function lastIndexAtMost(sorted, key) {
  let lo = 0, hi = sorted.length - 1, found = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (sorted[mid] <= key) { found = mid; lo = mid + 1; } else { hi = mid - 1; }
  }
  return found;
}

function toRecord(columns, row) {
  const record = {};
  columns.forEach((column, i) => { record[column] = row[i] ?? ""; });
  return record;
}

export async function findByNumber(number, shardSize = 1000) {
  const shard = await loadShard(`objects/n/${pad4(Math.floor(number / shardSize))}.tsv.gz`);
  if (!shard) return null;
  const column = shard.columns.indexOf("number");
  const row = shard.rows.find((r) => r[column] === String(number));
  return row ? toRecord(shard.columns, row) : null;
}

/** Find by readable-designation key: unnumbered objects first, then numbered objects by their provisional. */
export async function findByKey(key) {
  const index = await fetchJSON("objects/u/index.json");
  const i = lastIndexAtMost(index.first_keys, key);
  if (i >= 0) {
    const shard = await loadShard(`objects/u/${pad4(i)}.tsv.gz`);
    const row = shard?.rows.find((r) => r[0] === key);
    if (row) return toRecord(shard.columns, row);
  }
  const provisional = await fetchJSON("search/provisional/index.json");
  const j = lastIndexAtMost(provisional.first_keys, key);
  if (j >= 0) {
    const shard = await loadShard(`search/provisional/${pad4(j)}.tsv.gz`, false);
    const row = shard?.rows.find((r) => r[0] === key);
    if (row) return findByNumber(Number(row[1]));
  }
  return null;
}

export function loadNames() {
  return fetchJSON("search/names.json");
}

export async function findNumberByName(text) {
  const wanted = text.trim().toLowerCase();
  const names = await loadNames();
  const hit = names.find(([name]) => name.toLowerCase() === wanted);
  return hit ? hit[1] : null;
}

/** Names starting with the text first, then names containing it. */
export function suggestNames(names, text, limit = 12) {
  const wanted = text.trim().toLowerCase();
  if (wanted.length < 2) return [];
  const starts = [], contains = [];
  for (const entry of names) {
    const lower = entry[0].toLowerCase();
    if (lower.startsWith(wanted)) starts.push(entry);
    else if (contains.length < limit && lower.includes(wanted)) contains.push(entry);
    if (starts.length >= limit) break;
  }
  return starts.concat(contains).slice(0, limit);
}

/** Resolve any search text to a record, or null. */
export async function findObject(text) {
  const query = parseQuery(text);
  if (!query) return null;
  if (query.kind === "number") return findByNumber(query.number);
  if (query.kind === "designation") return findByKey(query.key);
  const number = await findNumberByName(query.text);
  return number ? findByNumber(number) : null;
}
