"""Device-facing result codes. Firmware should branch on these, not on prose."""

STUDENT_NOT_FOUND = "STUDENT_NOT_FOUND"
VERIFICATION_PENDING = "VERIFICATION_PENDING"
FACE_VERIFIED = "FACE_VERIFIED"
FACE_MISMATCH = "FACE_MISMATCH"
NO_FACE_DETECTED = "NO_FACE_DETECTED"
MULTIPLE_FACES_DETECTED = "MULTIPLE_FACES_DETECTED"
CAMERA_ERROR = "CAMERA_ERROR"
SESSION_EXPIRED = "SESSION_EXPIRED"
ALREADY_MARKED = "ALREADY_MARKED"
DEVICE_ERROR = "DEVICE_ERROR"

ALL_CODES = {
    STUDENT_NOT_FOUND,
    VERIFICATION_PENDING,
    FACE_VERIFIED,
    FACE_MISMATCH,
    NO_FACE_DETECTED,
    MULTIPLE_FACES_DETECTED,
    CAMERA_ERROR,
    SESSION_EXPIRED,
    ALREADY_MARKED,
    DEVICE_ERROR,
}

# Short text aimed at a 16x2 LCD. The firmware displays this string.
DISPLAY_MESSAGES = {
    STUDENT_NOT_FOUND: "Unknown card",
    VERIFICATION_PENDING: "Look at camera",
    FACE_VERIFIED: "Attendance OK",
    FACE_MISMATCH: "Face mismatch",
    NO_FACE_DETECTED: "No face detected",
    MULTIPLE_FACES_DETECTED: "Multiple faces",
    CAMERA_ERROR: "Camera error",
    SESSION_EXPIRED: "Session expired",
    ALREADY_MARKED: "Already marked",
    DEVICE_ERROR: "Device error",
}

FAILURE_CODES = {
    STUDENT_NOT_FOUND,
    FACE_MISMATCH,
    NO_FACE_DETECTED,
    MULTIPLE_FACES_DETECTED,
    CAMERA_ERROR,
    SESSION_EXPIRED,
    DEVICE_ERROR,
}

CONSENT_PURPOSE = "attendance_verification"


def display_for(code: str, override: str | None = None) -> str:
    if override:
        return override[:64]
    return DISPLAY_MESSAGES.get(code, "Device error")
