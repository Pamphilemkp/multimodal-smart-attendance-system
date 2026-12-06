import assert from "node:assert/strict";
import test from "node:test";
import { deviceLinkPhase, formatCampusTime, isNetworkFailure, phaseForScanResult } from "./hubPhase.mjs";

test("a saved attendance row is the only success label", () => {
  assert.equal(
    phaseForScanResult({ result_code: "FACE_VERIFIED", attendance_created: true, student_name: "Ada Lovelace" }),
    "ATTENDANCE_RECORDED",
  );
  assert.equal(phaseForScanResult({ result_code: "FACE_VERIFIED", attendance_created: false }), "FACE_VERIFIED");
});

test("pending with a resolved student is not a success", () => {
  assert.equal(
    phaseForScanResult({ result_code: "VERIFICATION_PENDING", attendance_created: false, student_name: "Ada Lovelace" }),
    "STUDENT_IDENTIFIED",
  );
  assert.equal(phaseForScanResult({ result_code: "STUDENT_NOT_ENROLLED", student_name: "Ada Lovelace" }), "REJECTED");
  assert.equal(phaseForScanResult({ result_code: "SESSION_EXPIRED" }), "SESSION_EXPIRED");
});

test("network failure is the browser, and a simulator click is not device offline", () => {
  assert.equal(isNetworkFailure({ status: 0, message: "The server could not be reached." }), true);
  assert.equal(isNetworkFailure({ status: 404, message: "Device not found" }), false);
  assert.equal(deviceLinkPhase({ device_mode: "simulation", online: false, link_state: "simulation" }), null);
  assert.equal(deviceLinkPhase({ device_mode: "physical", online: false, link_state: "offline" }), "DEVICE_OFFLINE");
  assert.equal(deviceLinkPhase({ device_mode: "physical", online: true, link_state: "online" }), null);
});

test("campus display time uses Asia/Nicosia and does not change the stored instant", () => {
  assert.equal(formatCampusTime("2026-12-06T10:15:00Z", "Asia/Nicosia"), "2026-12-06 12:15:00");
  assert.equal(formatCampusTime("", "Asia/Nicosia"), "");
});
