import { test } from "node:test";
import assert from "node:assert/strict";
import { describe, formatDuration, formatMB, isLoopback } from "../../web/js/update.js";

const site = { source: { etag: '"v1"', last_modified: "Thu, 24 Dec 2026 12:48:20 GMT" } };
const job = (fields) => ({ id: "1", log: ["a line"], elapsed: 92, can_cancel: true, ...fields });

test("the panel only runs on loopback host names", () => {
  assert.ok(isLoopback("127.0.0.1") && isLoopback("localhost") && isLoopback("[::1]"));
  assert.ok(!isLoopback("htwho.github.io"));
});

test("formatting", () => {
  assert.equal(formatMB(95_803_354), "96 MB");
  assert.equal(formatMB(4_200_000), "4.2 MB");
  assert.equal(formatDuration(92), "1:32");
  assert.equal(formatDuration(5), "0:05");
});

test("idle states follow the MPC check", () => {
  assert.match(describe({ site, remote: null }).text, /Checking the MPC/);
  const newer = describe({ site, remote: { last_modified: "Fri, 25 Dec 2026 12:48:20 GMT", bytes: 96e6, newer: true } });
  assert.equal(newer.text, "The MPC has a newer file, of 2026-12-25, 96 MB. This copy has the MPC file of 2026-12-24.");
  assert.deepEqual(newer.action, { label: "Download latest data", force: false, primary: true });
  const same = describe({ site, remote: { ...site.source, newer: false } });
  assert.match(same.text, /^Up to date/);
  assert.deepEqual(same.action, { label: "Download again", force: true, primary: false });
  assert.match(describe({ site, remote: { error: "ConnectError: offline" } }).detail, /offline/);
  assert.match(describe({ site: null, remote: null }).text, /no data yet/);
});

test("a running download shows its progress and steps", () => {
  const view = describe({ site, job: job({ state: "running", step: "download", download: { done: 48e6, total: 96e6 } }) }, true);
  assert.equal(view.fraction, 0.5);
  assert.equal(view.detail, "48 MB of 96 MB · 1:32");
  assert.equal(view.action, null);
  assert.ok(view.cancel && view.busy);
  assert.deepEqual(view.steps.map((s) => s.state), ["current", "pending", "pending", "pending"]);
  const writing = describe({ site, job: job({ state: "running", step: "write", can_cancel: false }) }, true);
  assert.deepEqual(writing.steps.map((s) => s.state), ["done", "done", "done", "current"]);
  assert.equal(writing.fraction, null);
  assert.equal(writing.cancel, false);
});

test("finished jobs: news only to the page that watched them, except failures", () => {
  const done = job({ state: "succeeded", outcome: { last_modified: "Fri, 25 Dec 2026 12:48:20 GMT" } });
  const seen = describe({ site, job: done }, true);
  assert.equal(seen.text, "Updated to the MPC file of 2026-12-25 in 1:32.");
  assert.ok(seen.reload && seen.action === null);
  assert.match(describe({ site, job: done, remote: { newer: false } }, false).text, /^Up to date/);

  const failed = job({ state: "failed", message: "1 of 6 checks did not pass", gates: [{ name: "Ceres", detail: "a = 9 au" }] });
  const view = describe({ site, job: failed }, false);
  assert.equal(view.text, "The last update failed: 1 of 6 checks did not pass. This copy still has the MPC file of 2026-12-24.");
  assert.equal(view.detail, "Ceres: a = 9 au");
  assert.equal(view.tone, "fail");

  const cancelled = describe({ site, job: job({ state: "cancelled" }), remote: { ...site.source, newer: false } }, true);
  assert.equal(cancelled.text, "Update cancelled. Up to date: this copy has the MPC's current file, of 2026-12-24.");
  assert.equal(cancelled.action.label, "Download again");

  const unchanged = describe({ site, job: job({ state: "unchanged", outcome: site.source }) }, true);
  assert.match(unchanged.text, /^Already up to date: the MPC still has the file of 2026-12-24/);
  assert.equal(unchanged.action.force, true);
});
