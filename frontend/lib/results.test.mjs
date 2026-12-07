import assert from "node:assert/strict";
import test from "node:test";
import { explainResult, resultNotice } from "./results.mjs";

test("match and mismatch are plain sentences", () => {
  assert.equal(explainResult("FACE_VERIFIED", "Attendance OK"), "It matches. Attendance was saved for this student.");
  assert.equal(explainResult("FACE_MISMATCH", "Face mismatch"), "It does not match. Attendance was not saved.");
});

test("a missing template is not described as a mismatch", () => {
  assert.match(explainResult("NO_FACE_TEMPLATE", "No enrolled face"), /no enrolled face/i);
  assert.match(explainResult("FACE_MISMATCH", "No face template"), /no enrolled face/i);
  assert.doesNotMatch(explainResult("NO_FACE_TEMPLATE", "No enrolled face"), /does not match/);
});

test("a course with no single program is named in the result", () => {
  assert.match(explainResult("AMBIGUOUS_SESSION", "Course has no single program"), /no single program/i);
  assert.match(explainResult("AMBIGUOUS_SESSION", "Ambiguous class"), /More than one session is open/);
});

test("the other scan results stay in words", () => {
  assert.match(explainResult("NO_FACE_DETECTED", "No face detected"), /No face was found/);
  assert.match(explainResult("NO_FACE_DETECTED", "Face too small"), /Face too small/);
  assert.match(explainResult("MULTIPLE_FACES_DETECTED", "Multiple faces"), /More than one face/);
  assert.match(explainResult("SESSION_EXPIRED", "Session expired"), /expired/);
  assert.match(explainResult("SESSION_CLOSED", "Session closed"), /closed/);
  assert.match(explainResult("STUDENT_NOT_ENROLLED", "Not enrolled"), /not enrolled/i);
  assert.match(explainResult("STUDENT_NOT_FOUND", "Unknown card"), /unknown/i);
  assert.match(explainResult("ALREADY_MARKED", "Already marked"), /already marked/i);
  assert.match(explainResult("NO_ACTIVE_SESSION", "No open session"), /No attendance session is open/);
  assert.match(explainResult("CAMERA_ERROR", "Invalid image"), /could not be used/);
});

test("resultNotice explains why an attempt was rejected", () => {
  assert.equal(resultNotice({ result_code: "FACE_MISMATCH" }).title, "Face does not match");
  assert.equal(resultNotice({ result_code: "STUDENT_NOT_ENROLLED" }).title, "Student not enrolled");
  assert.equal(resultNotice({ result_code: "FACE_VERIFIED", attendance_created: true }).kind, "success");
  assert.equal(resultNotice({ result_code: "FACE_MISMATCH", display_message: "No enrolled face" }).title, "No enrolled face");
  assert.equal(resultNotice(null), null);
});
