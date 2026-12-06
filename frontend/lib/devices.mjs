export function deviceLinkLabel(device) {
  if (!device) return "";
  if (device.device_mode === "simulation" || device.link_state === "simulation") return "Simulation device";
  if (device.online || device.link_state === "online") return "Online";
  return "Not recently seen";
}

export function isSimulationDevice(device) {
  return Boolean(device && (device.device_mode === "simulation" || device.link_state === "simulation"));
}

const FAILURE_CODES = new Set([
  "STUDENT_NOT_FOUND",
  "FACE_MISMATCH",
  "NO_FACE_TEMPLATE",
  "NO_FACE_DETECTED",
  "MULTIPLE_FACES_DETECTED",
  "CAMERA_ERROR",
  "SESSION_EXPIRED",
  "DEVICE_ERROR",
  "NO_ACTIVE_SESSION",
  "STUDENT_NOT_ENROLLED",
  "SESSION_CLOSED",
  "CLASSROOM_MISMATCH",
  "AMBIGUOUS_SESSION",
]);

export function isDeviceErrorEvent(event) {
  return Boolean(event && FAILURE_CODES.has(event.result_code));
}
