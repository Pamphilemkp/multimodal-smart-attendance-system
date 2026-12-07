import assert from "node:assert/strict";
import test from "node:test";
import { initials, pageCount, pageSlice } from "./paging.mjs";

test("pageSlice clamps the page and reports totals", () => {
  const items = Array.from({ length: 23 }, (_, i) => i);
  assert.equal(pageCount(23, 10), 3);
  assert.deepEqual(pageSlice(items, 3, 10).items, [20, 21, 22]);
  assert.equal(pageSlice(items, 99, 10).page, 3);
  assert.equal(pageSlice([], 1, 10).pages, 1);
});

test("initials", () => {
  assert.equal(initials("Mary Anne Phiri"), "MP");
  assert.equal(initials("john"), "J");
  assert.equal(initials(""), "?");
});
