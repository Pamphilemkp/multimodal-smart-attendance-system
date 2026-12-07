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

// A short, plain notification for the result of one attempt: why it was accepted or rejected.
export function resultNotice(result) {
  if (!result || !result.result_code) return null;
  const code = result.result_code;
  const message = String(result.display_message || "");
  if (code === "FACE_VERIFIED" && result.attendance_created) {
    return { kind: "success", title: "Attendance recorded", text: "The face matches the enrolled student and attendance was saved." };
  }
  if (code === "VERIFICATION_PENDING") {
    return { kind: "info", title: "Card accepted", text: "The student is enrolled. The camera opens in a moment to check the face." };
  }
  const titles = {
    STUDENT_NOT_ENROLLED: ["Student not enrolled", "This student is not enrolled in the open class and course, so the face was not checked."],
    STUDENT_NOT_FOUND: ["Unknown card", "This card is not registered to an active student."],
    FACE_MISMATCH: ["Face does not match", "The face in the picture does not match the enrolled face for this card."],
    NO_FACE_TEMPLATE: ["No enrolled face", "This student has no enrolled face to compare with."],
    NO_FACE_DETECTED: ["No face detected", "No usable face was found in the picture."],
    MULTIPLE_FACES_DETECTED: ["More than one face", "Only one person may be in the frame."],
    ALREADY_MARKED: ["Already marked", "This student is already marked present for this session."],
    SESSION_CLOSED: ["Session closed", "The attendance session is closed."],
    NO_ACTIVE_SESSION: ["No open session", "No attendance session is open in this room."],
    SESSION_EXPIRED: ["Verification expired", "The verification window ran out."],
  };
  const entry = titles[code] || ["Not accepted", explainResult(code, message)];
  const kind = code === "ALREADY_MARKED" ? "info" : "error";
  if (code === "FACE_MISMATCH" && /no enrolled face|no face template/i.test(message)) {
    return { kind: "error", title: titles.NO_FACE_TEMPLATE[0], text: titles.NO_FACE_TEMPLATE[1] };
  }
  return { kind, title: entry[0], text: `${entry[1]} Attendance was not saved.` };
}
