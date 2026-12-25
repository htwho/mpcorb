// The "Download latest data" panel. It talks to `python -m pipeline serve`, so it appears only on a
// copy served from this computer; the public site has no server behind it and never shows it.
import { formatHttpDate } from "./layout.js";

const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"]);
export const isLoopback = (hostname) => LOOPBACK.has(hostname);

export const STEPS = [
  ["download", "Download"],
  ["parse", "Read records"],
  ["validate", "Check"],
  ["write", "Write site"],
];

const RUNNING_TEXT = {
  start: "Starting the update",
  download: "Downloading MPCORB.DAT.gz from the MPC",
  parse: "Reading the records",
  validate: "Running the checks",
  write: "Writing the site files",
};

export function formatMB(bytes) {
  if (!Number.isFinite(bytes)) return "";
  const mb = bytes / 1e6;
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`;
}

export function formatDuration(seconds) {
  const s = Math.max(0, Math.round(seconds ?? 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const fileDate = (source) => (source?.last_modified ? formatHttpDate(source.last_modified) : null);

/**
 * What the panel shows for a status from /api/status. `seen` is true when this page watched the
 * current job run (or started it); a job that ended before the page loaded is old news, except a failure.
 */
export function describe(status, seen = false) {
  const site = status.site;
  const have = fileDate(site?.source);
  const haveText = have ? `This copy has the MPC file of ${have}.` : "This copy has no data yet.";
  const job = status.job;
  const view = { text: "", detail: "", tone: "", busy: false, steps: null, fraction: null,
    action: { label: "Download latest data", force: false, primary: true }, cancel: false, reload: false, log: null };

  if (job?.state === "running") {
    const index = STEPS.findIndex(([key]) => key === job.step);
    view.busy = true;
    view.action = null;
    view.cancel = Boolean(job.can_cancel);
    view.steps = STEPS.map(([key, label], i) => ({ key, label, state: i < index ? "done" : i === index ? "current" : "pending" }));
    view.text = `${RUNNING_TEXT[job.step] ?? "Updating"}…`;
    const parts = [];
    if (job.step === "download" && job.download) {
      const { done, total } = job.download;
      parts.push(total ? `${formatMB(done)} of ${formatMB(total)}` : formatMB(done));
      if (total) view.fraction = Math.min(1, done / total);
    }
    parts.push(formatDuration(job.elapsed));
    view.detail = parts.join(" · ");
    view.log = job.log;
    return view;
  }

  if (job && (seen || job.state === "failed")) {
    view.log = job.log;
    if (job.state === "succeeded") {
      const date = fileDate(job.outcome);
      view.text = `Updated to the MPC file of ${date ?? "today"} in ${formatDuration(job.elapsed)}.`;
      view.detail = "Reload the page to see the new data.";
      view.tone = "ok";
      view.steps = STEPS.map(([key, label]) => ({ key, label, state: "done" }));
      view.action = null;
      view.reload = true;
      return view;
    }
    if (job.state === "unchanged") {
      view.text = `Already up to date: the MPC still has the file of ${fileDate(job.outcome) ?? have}, so nothing was downloaded.`;
      view.action = { label: "Download again", force: true, primary: false };
      return view;
    }
    if (job.state === "failed") {
      const reason = (job.message ?? "see the log").replace(/\.$/, "");
      view.text = `${seen ? "The update" : "The last update"} failed: ${reason}. ${have ? `This copy still has the MPC file of ${have}.` : ""}`.trim();
      if (job.gates?.length) view.detail = job.gates.map((gate) => `${gate.name}: ${gate.detail}`).join("; ");
      view.tone = "fail";
      view.action = { label: "Try again", force: false, primary: true };
      return view;
    }
  }
  const cancelled = Boolean(job && seen && job.state === "cancelled");
  if (cancelled) view.log = null;

  const remote = status.remote;
  if (!site) {
    view.text = "This copy has no data yet. Download the MPC's file to build it (about 96 MB; a minute or two).";
  } else if (!remote) {
    view.text = `${haveText} Checking the MPC for a newer file…`;
  } else if (remote.error) {
    view.text = `${haveText} The MPC could not be reached, so it is not known whether a newer file exists.`;
    view.detail = remote.error;
  } else if (remote.newer) {
    const size = remote.bytes ? `, ${formatMB(remote.bytes)}` : "";
    view.text = `The MPC has a newer file, of ${fileDate(remote) ?? "unknown date"}${size}. ${haveText}`;
  } else {
    view.text = `Up to date: this copy has the MPC's current file, of ${have}.`;
    view.action = { label: "Download again", force: true, primary: false };
  }
  if (cancelled) view.text = `Update cancelled. ${view.text}`;
  return view;
}

async function request(path, body) {
  const options = body === undefined ? { cache: "no-store" }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok && response.status !== 409) throw new Error(payload.error ?? `HTTP ${response.status}`);
  return payload;
}

/** Show and run the panel if this page is served by `pipeline serve`. Resolves to true if it is. */
export async function initUpdatePanel() {
  const panel = document.getElementById("update-panel");
  if (!panel || !isLoopback(location.hostname)) return false;
  let status;
  try {
    status = await request("api/status");
  } catch {
    return false; // a plain static server, such as python -m http.server
  }
  if (status.server !== "mpcorb-local") return false;

  const el = (id) => document.getElementById(id);
  const text = el("update-status"), detail = el("update-detail"), progress = el("update-progress");
  const start = el("update-start"), cancel = el("update-cancel"), reload = el("update-reload");
  const steps = el("update-steps"), logView = el("update-log-view"), log = el("update-log");
  let seen = status.job?.state === "running";
  let lastText = "";
  let timer = null;

  function render() {
    const view = describe(status, seen);
    if (view.text !== lastText) { text.textContent = view.text; lastText = view.text; } // live region: only real changes
    detail.textContent = view.detail;
    panel.dataset.tone = view.tone;
    panel.setAttribute("aria-busy", String(view.busy));
    start.hidden = !view.action;
    if (view.action) {
      start.textContent = view.action.label;
      start.classList.toggle("button-primary", view.action.primary);
    }
    cancel.hidden = !view.cancel;
    reload.hidden = !view.reload;
    progress.hidden = view.fraction === null;
    if (view.fraction !== null) progress.value = view.fraction;
    steps.hidden = !view.steps;
    if (view.steps) {
      steps.replaceChildren(...view.steps.map((step) => {
        const item = document.createElement("li");
        item.dataset.state = step.state;
        item.textContent = step.label;
        if (step.state === "current") item.setAttribute("aria-current", "step");
        return item;
      }));
    }
    logView.hidden = !view.log?.length;
    if (view.log?.length) log.textContent = view.log.join("\n");
  }

  function lost(error) {
    clearTimeout(timer);
    text.textContent = lastText = "Lost contact with the local server. Is python -m pipeline serve still running?";
    detail.textContent = error.message;
    panel.dataset.tone = "fail";
    start.hidden = cancel.hidden = true;
  }

  async function poll() {
    try {
      status = await request("api/status");
    } catch (error) {
      lost(error);
      return;
    }
    if (status.job?.state === "running") {
      render();
      timer = setTimeout(poll, 1000);
      return;
    }
    render();
    if (!status.remote) check(); // see what the MPC has now that the update has ended
  }

  async function check() {
    try {
      status = await request("api/check", {});
      render();
    } catch (error) {
      lost(error);
    }
  }

  start.addEventListener("click", async () => {
    const force = describe(status, seen).action?.force ?? false;
    start.disabled = true;
    try {
      status = await request("api/update", { force });
      seen = true;
      render();
      timer = setTimeout(poll, 500);
    } catch (error) {
      lost(error);
    } finally {
      start.disabled = false;
    }
  });
  cancel.addEventListener("click", async () => {
    cancel.disabled = true;
    try {
      const payload = await request("api/cancel", {});
      if (payload.message && payload.job?.state === "running" && !payload.job.can_cancel) detail.textContent = payload.message;
    } catch (error) {
      lost(error);
    } finally {
      cancel.disabled = false;
    }
  });
  reload.addEventListener("click", () => window.location.reload());

  panel.hidden = false;
  render();
  if (status.job?.state === "running") timer = setTimeout(poll, 1000);
  else if (status.site && !status.remote?.fresh) check();
  return true;
}
