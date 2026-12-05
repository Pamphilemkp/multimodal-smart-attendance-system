import assert from "node:assert/strict";
import test from "node:test";
import { codeNameLabel, formatShortCode } from "./codes.mjs";

test("short codes keep typed order and drop internal spaces", () => {
  assert.equal(formatShortCode("st 101"), "st101");
  assert.equal(formatShortCode("  ST 101  "), "ST101");
  assert.equal(formatShortCode("st\t101"), "st101");
  assert.equal(formatShortCode("st101"), "st101");
  assert.equal(formatShortCode("101 st"), "101st");
  assert.equal(formatShortCode(""), "");
  assert.equal(formatShortCode(null), "");
});

test("labels show the code before the name and keep spaces in the name", () => {
  assert.equal(codeNameLabel("st 101", "Structures"), "st101 · Structures");
  assert.equal(codeNameLabel("  ST 101  ", "Studio  Art"), "ST101 · Studio  Art");
  assert.equal(codeNameLabel("CS101", "Intro to Structures"), "CS101 · Intro to Structures");
  assert.equal(codeNameLabel("", "Ada Lovelace"), "Ada Lovelace");
  assert.equal(codeNameLabel("ART", ""), "ART");
});
