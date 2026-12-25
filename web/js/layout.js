// Theme toggle and the search box in the page header.
import { parseQuery } from "./designations.js";
import { findNumberByName, loadNames, suggestNames } from "./data.js";

const THEME_KEY = "atlas-theme"; // shared with the Asteroid Family Explorer

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = document.getElementById("theme-toggle");
  if (button) {
    const next = theme === "dark" ? "light" : "dark";
    button.textContent = theme === "dark" ? "Light" : "Dark";
    button.setAttribute("aria-label", `Switch to ${next} theme`);
  }
  document.dispatchEvent(new CustomEvent("themechange", { detail: { theme } }));
}

function initTheme() {
  const button = document.getElementById("theme-toggle");
  applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  button?.addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem(THEME_KEY, theme); } catch { /* private mode */ }
    applyTheme(theme);
  });
}

export function objectUrl(query) {
  if (query.kind === "number") return `object.html?id=${query.number}`;
  if (query.kind === "designation") return `object.html?id=${encodeURIComponent(query.key)}`;
  return null;
}

function initSearch() {
  const form = document.getElementById("search-form");
  const input = document.getElementById("search-input");
  const list = document.getElementById("search-suggestions");
  const message = document.getElementById("search-message");
  if (!form || !input) return;
  let names = null;
  const ensureNames = () => (names ??= loadNames().catch(() => (names = null, [])));

  input.addEventListener("focus", ensureNames, { once: true });
  input.addEventListener("input", async () => {
    message.textContent = "";
    const query = parseQuery(input.value);
    if (!query || query.kind !== "name") { list.replaceChildren(); return; }
    const matches = suggestNames(await ensureNames(), query.text);
    list.replaceChildren(...matches.map(([name, number]) => {
      const option = document.createElement("option");
      option.value = `${name} (${number})`;
      return option;
    }));
  });
  input.addEventListener("keydown", (event) => { if (event.key === "Escape") message.textContent = ""; });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = parseQuery(input.value);
    if (!query) return;
    const url = objectUrl(query);
    if (url) { window.location.href = url; return; }
    message.textContent = "Searching…";
    try {
      const number = await findNumberByName(query.text);
      if (number) { window.location.href = `object.html?id=${number}`; return; }
      const close = suggestNames(await ensureNames(), query.text, 3);
      message.textContent = close.length
        ? `No object is named “${query.text}”. Did you mean ${close.map(([n, num]) => `${n} (${num})`).join(", ")}?`
        : `No object is named “${query.text}”. Try a number such as 433 or a designation such as 2013 RY194.`;
    } catch (error) {
      message.textContent = `Search is unavailable: ${error.message}`;
    }
  });
}

export function initLayout() {
  initTheme();
  initSearch();
}

export const formatInt = (value) => (value === null || value === undefined ? "—" : Number(value).toLocaleString("en-US"));

export function formatHttpDate(text) {
  const date = text ? new Date(text) : null;
  return date && !Number.isNaN(date.getTime()) ? date.toISOString().slice(0, 10) : "unknown date";
}

/** Fill a <table> from a header row and body rows; numeric columns are right-aligned. A cell may be a Node. */
export function fillTable(table, headers, rows) {
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  headers.forEach(([label, numeric]) => {
    const th = document.createElement("th");
    th.textContent = label;
    th.scope = "col";
    if (numeric) th.className = "num";
    headRow.append(th);
  });
  head.append(headRow);
  const body = document.createElement("tbody");
  rows.forEach((cells) => {
    const tr = document.createElement("tr");
    cells.forEach((cell, i) => {
      const td = document.createElement("td");
      if (cell instanceof Node) td.append(cell); else td.textContent = cell;
      if (headers[i][1]) td.className = "num";
      tr.append(td);
    });
    body.append(tr);
  });
  table.replaceChildren(head, body);
  table.classList.add("data");
}
