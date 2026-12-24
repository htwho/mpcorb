import { test } from "node:test";
import assert from "node:assert/strict";
import {
  dateFromJD, decodeFlags, derive, describeU, jdFromDate, orbitPath, planetsAt, positionFromMeanAnomaly, solveKepler,
} from "../../web/js/orbit.js";
import { lastIndexAtMost, parseTSV, suggestNames } from "../../web/js/data.js";
import { compact, niceTicks } from "../../web/js/charts.js";

const CERES = { epoch: "K2669", M: "274.41935", peri: "73.29420", node: "80.24863", incl: "10.58803",
  e: "0.0796923", n: "0.21430445", a: "2.7655526" };

const close = (actual, expected, tolerance, label) =>
  assert.ok(Math.abs(actual - expected) <= tolerance, `${label}: ${actual} vs ${expected}`);

test("julian dates round-trip", () => {
  assert.equal(jdFromDate("2000-01-01"), 2451544.5);
  assert.equal(jdFromDate("2026-06-09"), 2461200.5);
  assert.equal(dateFromJD(2461200.5), "2026-06-09");
  assert.equal(dateFromJD(2451545.0), "2000-01-01");
});

test("derived quantities for Ceres", () => {
  const d = derive(CERES);
  close(d.q, 2.7655526 * (1 - 0.0796923), 1e-9, "q");
  close(d.Q, 2.7655526 * (1 + 0.0796923), 1e-9, "Q");
  close(d.period, 4.599, 0.001, "period");
  close(d.tisserand, 3.310, 0.001, "T_J");
  assert.equal(d.epochDate, "2026-06-09");
  // M = 274.4 deg at 0.2143 deg/day: perihelion was ~1280 days before the epoch, next in ~400 days
  close(d.epochJD - d.lastPerihelion, 274.41935 / 0.21430445, 1e-6, "last perihelion");
  close(d.nextPerihelion - d.epochJD, (360 - 274.41935) / 0.21430445, 1e-6, "next perihelion");
});

test("kepler solver and positions", () => {
  for (const e of [0, 0.1, 0.5, 0.9, 0.99]) {
    for (const M of [0.1, 1, 3, 5]) {
      const E = solveKepler(M, e);
      close(E - e * Math.sin(E), M, 1e-10, `e=${e} M=${M}`);
    }
  }
  const elements = { a: 2, e: 0.5, i: 0, node: 0, peri: 0, M: 0 };
  const perihelion = positionFromMeanAnomaly(elements);
  close(perihelion.x, 1, 1e-12, "x at perihelion");
  close(perihelion.r, 1, 1e-12, "r at perihelion");
  const path = orbitPath(elements, 4);
  close(path.x[2], -3, 1e-12, "x at aphelion");
});

test("planets at J2000 sit near 1 au for Earth and 5.2 au for Jupiter", () => {
  const planets = planetsAt(2451545.0, 0);
  assert.deepEqual(planets.map((p) => p.name), ["Mercury", "Venus", "Earth", "Mars", "Jupiter"]);
  close(planets[2].position.r, 0.983, 0.002, "Earth r on 2000-01-01");
  close(planets[4].position.r, 4.97, 0.05, "Jupiter r on 2000-01-01");
  assert.equal(planetsAt(2451545.0, 40).length, 8);
});

test("flags decode by bits", () => {
  const apophis = decodeFlags("8802");
  assert.equal(apophis.orbitType.label, "Aten");
  assert.deepEqual(apophis.bits.map((b) => b.key), ["neo", "pha"]);
  assert.equal(decodeFlags("000A").orbitType.code, 10);
  assert.equal(decodeFlags("").value, 0);
  assert.match(describeU("3"), /1\.4′/);
  assert.match(describeU("E"), /assumed/);
});

test("data helpers", () => {
  const keys = ["1942RH", "1999RS214", "2000WY193"];
  assert.equal(lastIndexAtMost(keys, "1942RH"), 0);
  assert.equal(lastIndexAtMost(keys, "1999A"), 0);
  assert.equal(lastIndexAtMost(keys, "2026DM18"), 2);
  assert.equal(lastIndexAtMost(keys, "1900AA"), -1);
  assert.deepEqual(parseTSV("a\tb\n1\t2\n"), { columns: ["a", "b"], rows: [["1", "2"]] });
  const names = [["Eros", 433], ["Erosha", 1], ["Venera", 2], ["Zeros", 3]];
  assert.deepEqual(suggestNames(names, "ero").map(([n]) => n), ["Eros", "Erosha", "Zeros"]);
  assert.deepEqual(suggestNames(names, "e"), []);
});

test("chart number formats", () => {
  assert.equal(compact(1284), "1,284");
  assert.equal(compact(12900), "12.9K");
  assert.equal(compact(1402001), "1.4M");
  assert.deepEqual(niceTicks(1109864).ticktext, ["0", "500K", "1M", "1.5M"]);
});
