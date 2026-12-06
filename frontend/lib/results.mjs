export const RESULT_HELP = {
  STUDENT_NOT_FOUND: "This card is unknown, inactive, or belongs to an inactive student. Attendance was not saved.",
  VERIFICATION_PENDING: "The card matched a student. Look at the camera. Attendance is not saved yet.",
  FACE_VERIFIED: "It matches. Attendance was saved for this student.",
  FACE_MISMATCH: "It does not match. Attendance was not saved.",
  NO_FACE_TEMPLATE: "This student has no enrolled face. Attendance was not saved.",
  NO_FACE_DETECTED: "No face was found in the picture. This also covers a face that is too small or too unclear. Attendance was not saved.",
  MULTIPLE_FACES_DETECTED: "More than one face was in the picture. Attendance was not saved.",
  CAMERA_ERROR: "The camera image could not be used. Attendance was not saved.",
  SESSION_EXPIRED: "The verification window expired before the check finished. Attendance was not saved.",
  ALREADY_MARKED: "This student is already marked for this session. A second attendance row was not saved.",
  DEVICE_ERROR: "The device or the recognition service could not complete the check. Attendance was not saved.",
  NO_ACTIVE_SESSION: "No attendance session is open in this device's room. Attendance was not saved.",
  STUDENT_NOT_ENROLLED: "This student is not enrolled in the open class for this course. On Academics, add the student to that class and enroll them in that course for the same class. Attendance was not saved.",
  SESSION_CLOSED: "The attendance session is closed. Attendance was not saved.",
  CLASSROOM_MISMATCH: "The device is not in the session's room. Attendance was not saved.",
  AMBIGUOUS_SESSION: "More than one session is open in this room, so the course was not guessed. Attendance was not saved.",
};

export function explainResult(code, displayMessage) {
  if (code === "FACE_MISMATCH" && /no enrolled face|no face template/i.test(String(displayMessage || ""))) {
    return RESULT_HELP.NO_FACE_TEMPLATE;
  }
  if (code === "NO_FACE_DETECTED" && displayMessage && !/no face detected/i.test(String(displayMessage))) {
    return `${displayMessage}. Attendance was not saved.`;
  }
  if (code === "AMBIGUOUS_SESSION" && /program/i.test(String(displayMessage || ""))) {
    return `${displayMessage}. Attendance was not saved.`;
  }
  if (RESULT_HELP[code]) return RESULT_HELP[code];
  if (displayMessage && displayMessage !== code) return String(displayMessage);
  return "The check finished without saving attendance.";
}

export function badgeClass(code) {
  if (code === "FACE_VERIFIED") return "bg-emerald-100 text-emerald-900";
  if (code === "VERIFICATION_PENDING") return "bg-amber-100 text-amber-950";
  if (code === "ALREADY_MARKED") return "bg-slate-200 text-slate-800";
  return "bg-rose-100 text-rose-900";
}
