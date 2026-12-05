import assert from "node:assert/strict";
import test from "node:test";
import { activityDescription, activityTitle, formatSchoolDateTime, humanizeKey } from "./activity.mjs";

test("known audit keys use the staff labels", () => {
  assert.equal(activityTitle("auth.login"), "Signed In");
  assert.equal(activityTitle("auth.logout"), "Signed Out");
  assert.equal(activityTitle("recognition.reloaded"), "Recognition Model Reloaded");
  assert.equal(activityTitle("attendance.session.opened"), "Attendance Session Started");
  assert.equal(activityTitle("attendance_session.opened"), "Attendance Session Started");
  assert.equal(activityTitle("attendance_session.closed"), "Attendance Session Ended");
  assert.equal(activityTitle("attendance.session.closed"), "Attendance Session Ended");
  assert.equal(activityTitle("rfid.scan"), "RFID Card Scanned");
  assert.equal(activityTitle("verification.success"), "Face Verification Successful");
  assert.equal(activityTitle("verification.failed"), "Face Verification Failed");
  assert.equal(activityTitle("attendance.verified"), "Face Verification Successful");
  assert.equal(activityTitle("attendance.corrected"), "Attendance Record Corrected");
  assert.equal(activityTitle("building.created"), "Campus Building Created");
});

test("unknown keys are humanized instead of shown raw", () => {
  assert.equal(activityTitle("student.photo_updated"), "Student Photo Updated");
  assert.equal(humanizeKey("foo.bar_baz"), "Foo Bar Baz");
  assert.equal(activityTitle(""), "Staff Activity");
});

test("school timezone formatting keeps date and time apart", () => {
  const formatted = formatSchoolDateTime("2026-12-04T23:00:00Z", "Asia/Nicosia");
  assert.equal(formatted.date, "December 5, 2026");
  assert.equal(formatted.time, "01:00 AM");
  assert.equal(formatSchoolDateTime("2026-12-04T23:00:00", "Asia/Nicosia").date, "December 5, 2026");
  assert.equal(formatSchoolDateTime(""), null);
});

test("description uses a stored reason and does not invent one", () => {
  assert.equal(activityDescription({ details: { reason: "Card replaced after loss" } }), "Card replaced after loss");
  assert.equal(activityDescription({ details: null }), "");
  assert.equal(activityDescription({}), "");
});

test("activity codes keep typed order without spaces, and reasons keep theirs", () => {
  assert.equal(activityDescription({ details: { code: "st 101" } }), "st101");
  assert.equal(activityDescription({ details: { code: "  ST 101  " } }), "ST101");
  assert.equal(activityDescription({ details: { reason: "Moved st 101 after lunch" } }), "Moved st 101 after lunch");
  assert.equal(activityDescription({ details: { device_id: "node-01" } }), "Device node-01");
});
