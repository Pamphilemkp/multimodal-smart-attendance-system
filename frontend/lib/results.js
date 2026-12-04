export const RESULT_HELP = {
  STUDENT_NOT_FOUND: "The RFID card is unknown, inactive, or belongs to an inactive student. No attendance was created.",
  VERIFICATION_PENDING: "The card matched a student. The system is waiting for a fresh camera image.",
  FACE_VERIFIED: "The face matched only that student's enrolled template, and attendance was recorded.",
  FACE_MISMATCH: "A face was detected, but it did not match the RFID-selected student's template.",
  NO_FACE_DETECTED: "No usable face was found. This also covers a face that is too small or too unclear.",
  MULTIPLE_FACES_DETECTED: "More than one face was in the frame, so nobody was verified.",
  CAMERA_ERROR: "The camera could not be reached, or the uploaded bytes were not a valid image.",
  SESSION_EXPIRED: "The verification window closed before the check finished.",
  ALREADY_MARKED: "This student already has attendance for this session. A second record was not created.",
  DEVICE_ERROR: "The device or the recognition service could not complete the check.",
  NO_ACTIVE_SESSION: "No attendance session is open in this classroom. Nothing was recorded.",
  STUDENT_NOT_ENROLLED: "The card's student is not in this session's class and course.",
  SESSION_CLOSED: "The attendance session is closed. A new present record was not created.",
  CLASSROOM_MISMATCH: "The device is not assigned to the session's classroom.",
  AMBIGUOUS_SESSION: "More than one session is open in this classroom, so the course was not guessed.",
};

export function badgeClass(code) {
  if (code === "FACE_VERIFIED") return "bg-emerald-100 text-emerald-900";
  if (code === "VERIFICATION_PENDING") return "bg-amber-100 text-amber-950";
  if (code === "ALREADY_MARKED") return "bg-slate-200 text-slate-800";
  return "bg-rose-100 text-rose-900";
}
