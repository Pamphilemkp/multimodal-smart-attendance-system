import { formatShortCode } from "./codes.mjs";

export const ACTIVITY_LABELS = {
  "auth.login": "Signed In",
  "auth.logout": "Signed Out",
  "recognition.reloaded": "Recognition Model Reloaded",
  "attendance.session.opened": "Attendance Session Started",
  "attendance.session.closed": "Attendance Session Ended",
  "attendance_session.opened": "Attendance Session Started",
  "attendance_session.manual_open": "Attendance Session Started",
  "attendance_session.closed": "Attendance Session Ended",
  "attendance_session.cancelled": "Attendance Session Cancelled",
  "rfid.scan": "RFID Card Scanned",
  "verification.success": "Face Verification Successful",
  "verification.failed": "Face Verification Failed",
  "attendance.verified": "Face Verification Successful",
  "attendance.corrected": "Attendance Record Corrected",
  "attendance.manual_override": "Manual Attendance Recorded",
  "settings.updated": "Settings Updated",
  "student.created": "Student Registered",
  "student.updated": "Student Updated",
  "student.deactivated": "Student Deactivated",
  "classroom.created": "Classroom Created",
  "classroom.updated": "Classroom Updated",
  "classroom.deactivated": "Classroom Deactivated",
  "building.created": "Campus Building Created",
  "device.created": "Device Registered",
  "device.updated": "Device Updated",
  "device.deactivated": "Device Deactivated",
  "device.key_rotated": "Device Key Rotated",
  "rfid.assigned": "RFID Card Assigned",
  "rfid.updated": "RFID Card Updated",
  "rfid.deactivated": "RFID Card Deactivated",
  "user.created": "Staff Account Created",
  "user.updated": "Staff Account Updated",
  "school_class.created": "Class Created",
  "school_class.updated": "Class Updated",
  "school_class.deactivated": "Class Deactivated",
  "course.created": "Course Created",
  "course.updated": "Course Updated",
  "course.deactivated": "Course Deactivated",
  "student_class.assigned": "Student Assigned to Class",
  "student_class.ended": "Class Membership Ended",
  "enrollment.created": "Student Enrolled",
  "enrollment.ended": "Enrollment Ended",
  "teacher_class.assigned": "Lecturer Assigned to Class",
  "teacher_class.ended": "Lecturer Class Assignment Ended",
  "teacher_course.assigned": "Lecturer Assigned to Course",
  "teacher_course.ended": "Lecturer Course Assignment Ended",
  "timetable.created": "Timetable Entry Created",
  "timetable.updated": "Timetable Updated",
  "timetable.deactivated": "Timetable Entry Removed",
  "consent.granted": "Biometric Consent Granted",
  "consent.revoked": "Biometric Consent Revoked",
  "face.enrolled": "Face Template Enrolled",
  "face.deleted": "Face Template Deleted",
};

export function humanizeKey(action) {
  const words = String(action || "")
    .split(/[._]+/)
    .filter(Boolean);
  if (words.length === 0) return "Staff Activity";
  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

export function activityTitle(action) {
  if (action && Object.prototype.hasOwnProperty.call(ACTIVITY_LABELS, action)) {
    return ACTIVITY_LABELS[action];
  }
  return humanizeKey(action);
}

export function activityDescription(item) {
  const details = item?.details;
  if (!details || typeof details !== "object") return "";
  if (typeof details.reason === "string" && details.reason.trim()) return details.reason.trim();
  if (typeof details.result_code === "string" && details.result_code.trim()) return humanizeKey(details.result_code);
  if (details.student_number) return `Student ${details.student_number}`;
  if (details.code) return formatShortCode(details.code);
  if (details.device_id) return `Device ${details.device_id}`;
  if (details.fields) return `Updated ${details.fields}`;
  return "";
}

export function parseUtc(value) {
  if (!value) return null;
  const text = String(value).trim();
  if (!text) return null;
  const hasZone = /(?:[zZ]|[+-]\d{2}:\d{2})$/.test(text);
  const parsed = new Date(hasZone ? text : `${text}Z`);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed;
}

function formatInZone(parsed, timeZone) {
  const date = new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(parsed);
  const time = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  })
    .format(parsed)
    .replace(/[\u202f\u00a0]/g, " ");
  return { date, time };
}

export function formatSchoolDateTime(value, timeZone = "Asia/Nicosia") {
  const parsed = parseUtc(value);
  if (!parsed) return null;
  const zone = timeZone || "Asia/Nicosia";
  try {
    return formatInZone(parsed, zone);
  } catch {
    try {
      return formatInZone(parsed, "Asia/Nicosia");
    } catch {
      return null;
    }
  }
}

export function activityIconKind(action) {
  const key = String(action || "");
  if (key.startsWith("auth.")) return "auth";
  if (key.startsWith("recognition.")) return "recognition";
  if (key.startsWith("rfid.")) return "rfid";
  if (key.startsWith("face.") || key.startsWith("verification.") || key === "attendance.verified") return "face";
  if (key.startsWith("attendance")) return "session";
  return "default";
}
