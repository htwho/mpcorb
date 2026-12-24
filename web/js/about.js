// About page: MPC header text and this build's version.
import { fetchJSON } from "./data.js";
import { fillTable, formatHttpDate, formatInt, initLayout } from "./layout.js";

initLayout();

function list(element, items) {
  element.replaceChildren(...items.flatMap(([label, value]) => {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value ?? "—";
    return [dt, dd];
  }));
}

async function main() {
  const header = document.getElementById("mpc-header");
  fetch("data/mpcorb-header.txt")
    .then((response) => (response.ok ? response.text() : Promise.reject(new Error(`HTTP ${response.status}`))))
    .then((text) => { header.textContent = text; })
    .catch((error) => { header.textContent = `The MPC header could not be loaded (${error.message}). It is the first part of MPCORB.DAT.`; });

  try {
    const manifest = await fetchJSON("manifest.json");
    const source = manifest.source ?? {};
    list(document.getElementById("version"), [
      ["Build date", manifest.date],
      ["Built at", manifest.built_at],
      ["MPC file date", source.last_modified ? `${formatHttpDate(source.last_modified)} (${source.last_modified})` : null],
      ["MPC ETag", source.etag ?? "not recorded (built from a local file)"],
      ["Dataset version", manifest.dataset_version],
    ]);
    const rows = Object.entries(manifest.files).map(([path, f]) => [path, formatInt(f.rows ?? null), formatInt(f.bytes), f.sha256.slice(0, 16)]);
    for (const [path, set] of Object.entries(manifest.shard_sets)) {
      rows.push([`${path}/ (${formatInt(set.files)} files)`, formatInt(set.rows), formatInt(set.bytes), set.sha256.slice(0, 16)]);
    }
    fillTable(document.getElementById("files-table"),
      [["File", false], ["Rows", true], ["Bytes", true], ["SHA-256 (first 16)", false]], rows);
  } catch (error) {
    list(document.getElementById("version"), [["Status", `The manifest could not be loaded (${error.message}).`]]);
  }
}

main();
