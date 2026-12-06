import assert from "node:assert/strict";
import test from "node:test";
import { deviceLinkLabel, isDeviceErrorEvent, isSimulationDevice } from "./devices.mjs";

test("a simulation record is not labeled as a connected terminal", () => {
  const device = { device_mode: "simulation", online: false, link_state: "simulation" };
  assert.equal(deviceLinkLabel(device), "Simulation device");
  assert.equal(isSimulationDevice(device), true);
  assert.equal(deviceLinkLabel({ device_mode: "physical", online: false, link_state: "offline" }), "Not recently seen");
  assert.equal(deviceLinkLabel({ device_mode: "physical", online: true, link_state: "online" }), "Online");
});

test("rejected scans are the error list", () => {
  assert.equal(isDeviceErrorEvent({ result_code: "FACE_MISMATCH" }), true);
  assert.equal(isDeviceErrorEvent({ result_code: "FACE_VERIFIED" }), false);
  assert.equal(isDeviceErrorEvent({ result_code: "VERIFICATION_PENDING" }), false);
});
