import { test } from "node:test";
import assert from "node:assert/strict";
import {
  designationKey, displayDesignation, packNumber, parseQuery, unpackDate, unpackNumber, unpackProvisional,
} from "../../web/js/designations.js";

// Same cases as tests/test_designations.py, so the Python and browser decoders agree.
const NUMBERS = [["00001", 1], ["00433", 433], ["99999", 99999], ["A0000", 100000], ["A1955", 101955],
  ["m6958", 486958], ["z9999", 619999], ["~0000", 620000], ["~19mA", 895910]];
const PROVISIONALS = [["J79X00B", "1979 XB"], ["J60S01B", "1960 SB1"], ["K08RI4F", "2008 RF184"],
  ["K13RJ4Y", "2013 RY194"], ["K26D18M", "2026 DM18"], ["_EW0000", "2014 WA620"], ["_EW0001", "2014 WB620"],
  ["PLS4847", "4847 P-L"], ["T2S3138", "3138 T-2"]];

test("packed numbers round-trip", () => {
  for (const [packed, number] of NUMBERS) {
    assert.equal(unpackNumber(packed), number, packed);
    assert.equal(packNumber(number), packed, String(number));
  }
  for (const bad of ["", "0001", "K13RJ4Y", "A00x0"]) assert.equal(unpackNumber(bad), null, bad);
});

test("packed provisional designations unpack", () => {
  for (const [packed, readable] of PROVISIONALS) assert.equal(unpackProvisional(packed), readable, packed);
  assert.equal(unpackProvisional("Astraea"), null);
});

test("keys, display and dates", () => {
  assert.equal(designationKey(" 2013  ry194 "), "2013RY194");
  assert.equal(displayDesignation("2013RY194"), "2013 RY194");
  assert.equal(displayDesignation("4847P-L"), "4847 P-L");
  assert.equal(displayDesignation("A900MA"), "A900 MA");
  assert.equal(unpackDate("K2669"), "2026-06-09");
  assert.equal(unpackDate("K26D9"), null);
});

test("search queries", () => {
  assert.deepEqual(parseQuery("433"), { kind: "number", number: 433 });
  assert.deepEqual(parseQuery("(433)"), { kind: "number", number: 433 });
  assert.deepEqual(parseQuery("(433) Eros"), { kind: "number", number: 433 });
  assert.deepEqual(parseQuery("Eros (433)"), { kind: "number", number: 433 });
  assert.deepEqual(parseQuery("A1955"), { kind: "number", number: 101955 });
  assert.deepEqual(parseQuery("~19mA"), { kind: "number", number: 895910 });
  assert.deepEqual(parseQuery("2013 ry194"), { kind: "designation", key: "2013RY194", label: "2013 RY194" });
  assert.deepEqual(parseQuery("2013RY194"), { kind: "designation", key: "2013RY194", label: "2013 RY194" });
  assert.deepEqual(parseQuery("K13RJ4Y"), { kind: "designation", key: "2013RY194", label: "2013 RY194" });
  assert.deepEqual(parseQuery("4847 P-L"), { kind: "designation", key: "4847P-L", label: "4847 P-L" });
  assert.deepEqual(parseQuery("  eros "), { kind: "name", text: "eros" });
  assert.deepEqual(parseQuery("Astraea"), { kind: "name", text: "Astraea" });
  assert.equal(parseQuery("   "), null);
  assert.equal(parseQuery("0"), null);
});
