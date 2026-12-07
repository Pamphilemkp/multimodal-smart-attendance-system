import assert from "node:assert/strict";
import test from "node:test";
import { placeStudent } from "./registration.mjs";

test("placeStudent adds the class once, then enrolls, and assigns the card", async () => {
  const calls = [];
  const api = async (path, options = {}) => {
    calls.push(`${options.method || "GET"} ${path}`);
    return path.includes("student-class-assignments") ? [] : {};
  };
  const done = await placeStudent(api, 7, { classId: "3", courseId: "5", cardUid: " AB12 " });
  assert.deepEqual(done, ["added to class", "enrolled in course", "card assigned"]);
  assert.ok(calls.includes("POST /api/v1/school-classes/3/students"));
  assert.ok(calls.includes("POST /api/v1/courses/5/enrollments"));
});

test("placeStudent skips the class step when already a member and does nothing when empty", async () => {
  const api = async (path) => (path.includes("student-class-assignments") ? [{ id: 1 }] : {});
  assert.deepEqual(await placeStudent(api, 7, { classId: 3 }), []);
  assert.deepEqual(await placeStudent(api, 7, {}), []);
});
