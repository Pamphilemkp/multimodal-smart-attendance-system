export const SCHOOL_NAME = "Cyprus International University";
export const SCHOOL_SHORT = "CIU";

// Cards that are not registered to anyone. Hex only, like a real UID, and not in the demo data.
export const UNKNOWN_CARDS = [
  { uid: "FA11E001", title: "Visitor card", subtitle: "Not registered" },
  { uid: "FA11E002", title: "Guest card", subtitle: "Not registered" },
  { uid: "FA11E003", title: "Blank card", subtitle: "Not registered" },
];

// What a 16x2 character display shows for each hub phase. Server messages are already 16 characters or fewer.
export function lcdLines(phase, displayMessage, cameraIn) {
  const clip = (text) => String(text || "").slice(0, 16).padEnd(16, " ");
  if (cameraIn !== null && cameraIn !== undefined) return [clip("LOOK AT CAMERA"), clip(`STARTING IN ${cameraIn}`)];
  const first = {
    READY: "SCAN YOUR CARD",
    RFID_SCANNING: "READING CARD...",
    STUDENT_IDENTIFIED: "CARD ACCEPTED",
    VERIFICATION_PENDING: "CARD ACCEPTED",
    CAMERA_READY: "LOOK AT CAMERA",
    CAPTURING_IMAGE: "HOLD STILL",
    VERIFYING_FACE: "CHECKING FACE...",
    NETWORK_ERROR: "NETWORK ERROR",
  }[phase];
  if (first) return [clip(first), clip(displayMessage && phase === "VERIFICATION_PENDING" ? displayMessage : "")];
  return [clip(displayMessage || "DONE"), clip("")];
}
