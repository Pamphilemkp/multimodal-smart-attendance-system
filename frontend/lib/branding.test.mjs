import assert from "node:assert/strict";
import test from "node:test";
import { UNKNOWN_CARDS, lcdLines } from "./branding.mjs";

test("lcd lines are always 16 characters wide", () => {
  for (const args of [["READY"], ["FACE_VERIFIED", "Attendance OK"], ["REJECTED", "Face mismatch"], ["VERIFICATION_PENDING", "x", 3], ["READY", null, 2]]) {
    for (const line of lcdLines(...args)) assert.equal(line.length, 16);
  }
});

test("unknown cards look like real hexadecimal UIDs", () => {
  for (const card of UNKNOWN_CARDS) assert.match(card.uid, /^[0-9A-F]{8}$/);
});
