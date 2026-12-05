import assert from "node:assert/strict";
import test from "node:test";
import { describeCameraError, describeRequestError } from "./clientErrors.mjs";

test("network failures get a clear message", () => {
  const error = new TypeError("Failed to fetch");
  assert.equal(
    describeRequestError(error),
    "The server could not be reached. Check that the API is running, then try again.",
  );
  assert.match(describeRequestError(new TypeError("NetworkError when attempting to fetch resource.")), /could not be reached/);
});

test("server messages stay intact", () => {
  const error = new Error("Device not found");
  error.status = 404;
  assert.equal(describeRequestError(error), "Device not found");
});

test("camera permission and availability are distinct", () => {
  assert.match(describeCameraError({ name: "NotAllowedError" }), /permission was denied/i);
  assert.match(describeCameraError({ name: "PermissionDeniedError" }), /permission was denied/i);
  assert.match(describeCameraError({ name: "NotFoundError" }), /No camera was found/);
  assert.match(describeCameraError({ name: "NotReadableError" }), /camera is unavailable/);
  assert.match(describeCameraError({ name: "AbortError" }), /camera is unavailable/);
});
