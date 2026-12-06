export const HUB_PHASES = [
  "READY",
  "RFID_SCANNING",
  "STUDENT_IDENTIFIED",
  "VERIFICATION_PENDING",
  "CAMERA_READY",
  "CAPTURING_IMAGE",
  "VERIFYING_FACE",
  "FACE_VERIFIED",
  "ATTENDANCE_RECORDED",
  "REJECTED",
  "SESSION_EXPIRED",
  "DEVICE_OFFLINE",
  "NETWORK_ERROR",
];

export const HUB_PHASE_TEXT = {
  READY: "Ready for a card.",
  RFID_SCANNING: "Sending the card to the attendance service.",
  STUDENT_IDENTIFIED: "The server resolved a student from the card.",
  VERIFICATION_PENDING: "Face verification is still required. Attendance is not saved yet.",
  CAMERA_READY: "The laptop camera is open. Position one face in the frame.",
  CAPTURING_IMAGE: "Taking one fresh picture.",
  VERIFYING_FACE: "The picture is with the server.",
  FACE_VERIFIED: "The server returned FACE_VERIFIED.",
  ATTENDANCE_RECORDED: "The server stored one attendance row.",
  REJECTED: "The server rejected this attempt. Attendance was not saved.",
  SESSION_EXPIRED: "The verification window expired.",
  DEVICE_OFFLINE: "This physical device has no recent successful call.",
  NETWORK_ERROR: "The browser could not reach the API.",
};

export function phaseForScanResult(body) {
  if (!body || !body.result_code) return "REJECTED";
  if (body.result_code === "VERIFICATION_PENDING") {
    return body.student_name ? "STUDENT_IDENTIFIED" : "VERIFICATION_PENDING";
  }
  if (body.result_code === "FACE_VERIFIED" && body.attendance_created === true) return "ATTENDANCE_RECORDED";
  if (body.result_code === "FACE_VERIFIED") return "FACE_VERIFIED";
  if (body.result_code === "SESSION_EXPIRED") return "SESSION_EXPIRED";
  return "REJECTED";
}

export function isNetworkFailure(error) {
  if (!error) return false;
  if (error.status === 0) return true;
  const message = String(error.message || "");
  return /could not be reached|failed to fetch|networkerror|network request failed/i.test(message);
}

export function deviceLinkPhase(device) {
  if (!device) return null;
  if (device.device_mode === "simulation" || device.link_state === "simulation") return null;
  if (device.link_state === "offline" || (device.device_mode !== "simulation" && !device.online)) return "DEVICE_OFFLINE";
  return null;
}

export function formatCampusTime(iso, timeZone = "Asia/Nicosia") {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  const get = (type) => parts.find((part) => part.type === type)?.value || "";
  return `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")}:${get("second")}`;
}
