"""API schemas. Embeddings, password hashes, and device key hashes are not response fields."""

from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.codes import normalize_short_code


def _compact_code(value: str) -> str:
    cleaned = normalize_short_code(value)
    if not cleaned:
        raise ValueError("Code is required")
    return cleaned


def _blank_to_none(value):
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _device_mode(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in {"simulation", "physical"}:
        raise ValueError("device_mode must be simulation or physical")
    return cleaned


def _camera_url(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    text = str(value).strip()
    if text.startswith("usb://"):
        return text
    if text.startswith(("http://", "https://")):
        from app.devices.cameras import CameraError, reject_unsafe_camera_url

        try:
            reject_unsafe_camera_url(text, resolve=False)
        except CameraError as exc:
            raise ValueError("Camera URL is not allowed") from exc
        return text
    raise ValueError("Camera URL must start with http://, https://, or usb://")


def _optional_code(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = normalize_short_code(value)
    return cleaned or None


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageMeta(BaseModel):
    total: int
    page: int
    page_size: int
    pages: int


class UserOut(ORMModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    role: str

    @field_validator("role")
    @classmethod
    def role_ok(cls, value: str) -> str:
        if value not in {"administrator", "teacher"}:
            raise ValueError("Role must be administrator or teacher")
        return value

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name is too short")
        return cleaned


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    is_active: bool | None = None
    role: str | None = None

    @field_validator("role")
    @classmethod
    def role_ok(cls, value: str | None) -> str | None:
        if value is not None and value not in {"administrator", "teacher"}:
            raise ValueError("Role must be administrator or teacher")
        return value


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthUser(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    features: dict


class LoginOut(BaseModel):
    user: AuthUser
    csrf_token: str


class CsrfOut(BaseModel):
    csrf_token: str


class StudentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_number: str = Field(min_length=1, max_length=64)
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str = Field(min_length=1, max_length=120)
    class_name: str | None = Field(default=None, max_length=120)
    department_id: int | None = None
    program_id: int | None = None
    email: EmailStr | None = None

    @field_validator("student_number", "first_name", "last_name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value is required")
        return cleaned

    @field_validator("class_name", "email", mode="before")
    @classmethod
    def blank_optional(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value.strip() if isinstance(value, str) else value


class StudentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_number: str | None = Field(default=None, min_length=1, max_length=64)
    first_name: str | None = Field(default=None, min_length=1, max_length=120)
    last_name: str | None = Field(default=None, min_length=1, max_length=120)
    class_name: str | None = Field(default=None, max_length=120)
    department_id: int | None = None
    program_id: int | None = None
    email: EmailStr | None = None
    is_active: bool | None = None

    @field_validator("class_name", "email", mode="before")
    @classmethod
    def blank_optional(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value.strip() if isinstance(value, str) else value


class StudentOut(ORMModel):
    id: int
    student_number: str
    first_name: str
    last_name: str
    class_name: str
    department_id: int | None = None
    program_id: int | None = None
    department_name: str | None = None
    program_name: str | None = None
    faculty_name: str | None = None
    email: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class StudentDetail(StudentOut):
    active_card_uid: str | None = None
    face_enrolled: bool = False
    active_template_count: int = 0
    consent_active: bool = False


class StudentPage(PageMeta):
    items: list[StudentOut]


class BuildingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    campus_id: int | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("code", mode="before")
    @classmethod
    def blank_code(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class BuildingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    campus_id: int | None = None
    is_active: bool | None = None

    @field_validator("code", mode="before")
    @classmethod
    def blank_code(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class BuildingOut(ORMModel):
    id: int
    campus_id: int | None = None
    name: str
    code: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ClassroomIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=300)
    building_id: int | None = None
    floor_id: int | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("code", "location", mode="before")
    @classmethod
    def blank_optional(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class ClassroomUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=300)
    building_id: int | None = None
    floor_id: int | None = None
    is_active: bool | None = None

    @field_validator("code", "location", mode="before")
    @classmethod
    def blank_optional(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class ClassroomOut(ORMModel):
    id: int
    building_id: int | None = None
    floor_id: int | None = None
    name: str
    code: str | None = None
    location: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ClassroomPage(PageMeta):
    items: list[ClassroomOut]


class DeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    classroom_id: int | None = None
    school_class_id: int | None = None
    device_type: str = Field(default="esp32_node", min_length=1, max_length=64)
    device_mode: str = "physical"
    camera_capture_url: str | None = Field(default=None, max_length=500)

    @field_validator("device_id")
    @classmethod
    def device_id_ok(cls, value: str) -> str:
        cleaned = value.strip()
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
        if len(cleaned) < 3 or any(ch not in allowed for ch in cleaned):
            raise ValueError("device_id may contain letters, numbers, dash, and underscore")
        return cleaned

    @field_validator("device_mode")
    @classmethod
    def mode_ok(cls, value: str) -> str:
        return _device_mode(value)

    @field_validator("camera_capture_url", mode="before")
    @classmethod
    def camera_url(cls, value):
        return _camera_url(value)


class DeviceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    classroom_id: int | None = None
    school_class_id: int | None = None
    device_type: str | None = Field(default=None, min_length=1, max_length=64)
    device_mode: str | None = None
    camera_capture_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    clear_classroom: bool = False

    @field_validator("device_mode")
    @classmethod
    def mode_ok(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _device_mode(value)

    @field_validator("camera_capture_url", mode="before")
    @classmethod
    def camera_url(cls, value):
        return _camera_url(value)


class DeviceOut(ORMModel):
    id: int
    device_id: str
    name: str
    classroom_id: int | None
    classroom_code: str | None = None
    location_path: str | None = None
    classroom_name: str | None = None
    room_name: str | None = None
    school_class_id: int | None = None
    school_class_code: str | None = None
    school_class_name: str | None = None
    device_type: str
    device_mode: str = "physical"
    link_state: str = "offline"
    camera_capture_url: str | None
    last_seen_at: datetime | None
    last_heartbeat_at: datetime | None = None
    online: bool
    is_active: bool
    created_at: datetime


class DeviceCreated(DeviceOut):
    api_key: str


class DevicePage(PageMeta):
    items: list[DeviceOut]


class RFIDIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    card_uid: str = Field(min_length=1, max_length=128)
    replace: bool = False


class RFIDUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool | None = None
    student_id: int | None = None
    card_uid: str | None = Field(default=None, max_length=128)

    @field_validator("card_uid", mode="before")
    @classmethod
    def blank_uid(cls, value):
        return _blank_to_none(value)


class RFIDOut(ORMModel):
    id: int
    student_id: int
    student_number: str | None = None
    student_name: str | None = None
    card_uid: str
    is_active: bool
    assigned_at: datetime
    face_enrolled: bool = False


class RFIDPage(PageMeta):
    items: list[RFIDOut]


class FaceStatusOut(BaseModel):
    student_id: int
    enrolled: bool
    active_template_count: int
    consent_active: bool
    consent_purpose: str | None = None
    model_name: str | None = None
    model_version: str | None = None
    has_photo: bool = False


class FaceEnrollOut(BaseModel):
    student_id: int
    template_id: int
    enrolled: bool
    active_template_count: int
    model_name: str
    model_version: str


class RfidScanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=3, max_length=64)
    event_id: str = Field(min_length=1, max_length=128)
    card_uid: str = Field(min_length=1, max_length=128)

    @field_validator("event_id")
    @classmethod
    def event_ok(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("event_id must be a single token")
        return cleaned


class DeviceStatusOut(BaseModel):
    status: str
    result_code: str
    display_message: str
    session_id: int | None = None
    expires_at: datetime | None = None
    attendance_created: bool = False
    scanned_at: datetime | None = None
    state: str | None = None
    student_name: str | None = None
    student_number: str | None = None
    enrolled: bool | None = None
    school_class_code: str | None = None
    course_name: str | None = None
    room_name: str | None = None
    program_name: str | None = None
    program_note: str | None = None
    face_verification_required: bool = False
    image_required: bool = False
    face_enrolled: bool | None = None

    @model_validator(mode="after")
    def fill_state(self) -> "DeviceStatusOut":
        if not self.state:
            object.__setattr__(self, "state", self.status)
        return self


class VerificationOut(DeviceStatusOut):
    student_id: int | None = None
    student_number: str | None = None
    student_name: str | None = None
    device_id: str | None = None
    card_uid: str | None = None
    face_similarity: float | None = None
    result_message: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    rfid_scanned_at: datetime | None = None
    rfid_scanned_at_local: str | None = None
    attendance_session_id: int | None = None
    course_name: str | None = None
    course_code: str | None = None
    school_class_name: str | None = None
    school_class_code: str | None = None
    classroom_name: str | None = None
    face_enrolled: bool = False


class ManualAttendanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    classroom_id: int
    reason: str = Field(min_length=8, max_length=500)
    attendance_date: date | None = None
    attendance_session_id: int | None = None

    @field_validator("reason")
    @classmethod
    def reason_ok(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 8:
            raise ValueError("A reason of at least 8 characters is required")
        return cleaned


class AttendanceOut(BaseModel):
    id: int
    student_id: int
    student_number: str
    student_name: str
    class_name: str
    classroom_id: int
    classroom_code: str | None = None
    classroom_name: str
    device_id: str | None
    device_name: str | None
    source: str = "physical"
    attendance_date: date
    attendance_time: datetime
    attendance_time_local: str
    timezone: str
    status: str
    is_late: bool = False
    verification_method: str
    face_similarity: float | None
    manual_reason: str | None
    created_at: datetime
    attendance_session_id: int | None = None
    course_id: int | None = None
    school_class_id: int | None = None
    rfid_scanned_at: datetime | None = None
    rfid_scanned_at_local: str | None = None
    verified_at: datetime | None = None
    verified_at_local: str | None = None
    recorded_at: datetime | None = None
    recorded_at_local: str | None = None
    correction_reason: str | None = None
    original_status: str | None = None


class HeartbeatIn(BaseModel):
    """What the ESP32 may report about itself. Every field is optional: older firmware sends {} or nothing."""

    reader_link_age_s: int | None = Field(default=None, ge=-1, le=86400 * 7)
    camera_ready: bool | None = None
    wifi_rssi: int | None = Field(default=None, ge=-130, le=0)
    uptime_s: int | None = Field(default=None, ge=0, le=86400 * 3650)
    fw: str | None = Field(default=None, max_length=40)


class AttendancePage(PageMeta):
    items: list[AttendanceOut]


class TodaySummary(BaseModel):
    date: date
    timezone: str
    verified_count: int
    manual_count: int
    failed_attempts: int
    late_count: int = 0
    by_classroom: list[dict]


class AuditOut(ORMModel):
    id: int
    actor_user_id: int | None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: str
    details: dict | None
    created_at: datetime


class AuditPage(PageMeta):
    items: list[AuditOut]


class FailureOut(BaseModel):
    source: str
    created_at: datetime
    result_code: str
    message: str | None = None
    device_id: str | None = None
    student_id: int | None = None
    session_id: int | None = None


class FailurePage(PageMeta):
    items: list[FailureOut]


class SettingsOut(BaseModel):
    school_timezone: str
    verification_session_seconds: int
    camera_capture_delay_ms: int
    camera_timeout_seconds: float
    sface_cosine_threshold: float
    min_face_size_px: int
    min_blur_variance: float
    device_online_seconds: int
    max_image_bytes: int
    dev_rfid_simulation: bool
    environment: str
    late_grace_minutes: int = 5
    recognition: dict


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    school_timezone: str | None = None
    verification_session_seconds: int | None = Field(default=None, ge=5, le=300)
    camera_capture_delay_ms: int | None = Field(default=None, ge=0, le=10000)
    camera_timeout_seconds: float | None = Field(default=None, ge=0.5, le=30)
    sface_cosine_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    min_face_size_px: int | None = Field(default=None, ge=20, le=2000)
    min_blur_variance: float | None = Field(default=None, ge=0.0, le=10000)
    device_online_seconds: int | None = Field(default=None, ge=10, le=86400)
    max_image_bytes: int | None = Field(default=None, ge=10_000, le=10_000_000)


class DashboardOut(BaseModel):
    timezone: str
    school_today: date
    student_count: int
    active_student_count: int
    classroom_count: int
    active_classroom_count: int
    device_count: int
    active_device_count: int
    devices_seen_recently: int
    rfid_card_count: int
    face_profile_count: int
    today_verified_attendance: int
    today_manual_attendance: int
    today_failed_attempts: int
    today_late_count: int = 0
    open_session_count: int = 0
    recent_activity: list[AuditOut]
    recent_failures: list[FailureOut]
    recognition_operational: bool
    recognition_message: str


class NamedCodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("code", mode="before")
    @classmethod
    def blank_code(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class NamedCodeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None

    @field_validator("code", mode="before")
    @classmethod
    def blank_code(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class AcademicUnitIn(NamedCodeIn):
    unit_kind: str | None = Field(default=None, max_length=32)


class AcademicUnitUpdate(NamedCodeUpdate):
    unit_kind: str | None = Field(default=None, max_length=32)


class AcademicUnitOut(ORMModel):
    id: int
    name: str
    code: str | None = None
    unit_kind: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DepartmentIn(NamedCodeIn):
    academic_unit_id: int


class DepartmentUpdate(NamedCodeUpdate):
    academic_unit_id: int | None = None


class DepartmentOut(ORMModel):
    id: int
    academic_unit_id: int
    name: str
    code: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProgramIn(NamedCodeIn):
    department_id: int
    degree_level: str = Field(min_length=1, max_length=32)


class ProgramUpdate(NamedCodeUpdate):
    department_id: int | None = None
    degree_level: str | None = Field(default=None, max_length=32)


class ProgramOut(ORMModel):
    id: int
    department_id: int
    name: str
    code: str | None = None
    degree_level: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AcademicYearIn(NamedCodeIn):
    starts_on: date
    ends_on: date


class AcademicYearUpdate(NamedCodeUpdate):
    starts_on: date | None = None
    ends_on: date | None = None


class AcademicYearOut(ORMModel):
    id: int
    name: str
    code: str | None = None
    starts_on: date
    ends_on: date
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SemesterIn(NamedCodeIn):
    academic_year_id: int
    starts_on: date
    ends_on: date
    term: str = Field(min_length=1, max_length=32)


class SemesterUpdate(NamedCodeUpdate):
    academic_year_id: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    term: str | None = Field(default=None, max_length=32)


class SemesterOut(ORMModel):
    id: int
    academic_year_id: int
    name: str
    code: str | None = None
    term: str | None = None
    starts_on: date
    ends_on: date
    is_active: bool
    created_at: datetime
    updated_at: datetime


def _clean_room_name(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class SchoolClassIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=64)
    program_id: int | None = None
    room_name: str | None = Field(default=None, max_length=200)
    device_id: int | None = None

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str) -> str:
        return _compact_code(value)

    @field_validator("room_name")
    @classmethod
    def clean_room_name(cls, value: str | None) -> str | None:
        return _clean_room_name(value)


class SchoolClassUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    program_id: int | None = None
    is_active: bool | None = None
    room_name: str | None = Field(default=None, max_length=200)
    device_id: int | None = None

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _compact_code(value)

    @field_validator("room_name")
    @classmethod
    def clean_room_name(cls, value: str | None) -> str | None:
        return _clean_room_name(value)


class SchoolClassOut(ORMModel):
    id: int
    program_id: int | None = None
    classroom_id: int | None = None
    room_name: str | None = None
    device_id: int | None = None
    name: str
    code: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CourseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    department_id: int | None = None
    program_id: int | None = None
    semester_id: int | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("code", "description", mode="before")
    @classmethod
    def blank_optional(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    department_id: int | None = None
    program_id: int | None = None
    semester_id: int | None = None
    is_active: bool | None = None

    @field_validator("code", "description", mode="before")
    @classmethod
    def blank_optional(cls, value):
        return _blank_to_none(value)

    @field_validator("code")
    @classmethod
    def compact_code(cls, value: str | None) -> str | None:
        return _optional_code(value)


class CourseOut(ORMModel):
    id: int
    code: str | None = None
    name: str
    description: str | None
    department_id: int | None = None
    program_id: int | None = None
    semester_id: int | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AssignmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int | None = None
    user_id: int | None = None
    course_id: int | None = None
    school_class_id: int | None = None


class StudentClassOut(ORMModel):
    id: int
    student_id: int
    school_class_id: int
    is_active: bool
    assigned_at: datetime
    ended_at: datetime | None


class StudentClassUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int | None = None
    school_class_id: int | None = None
    is_active: bool | None = None


class EnrollmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    school_class_id: int


class EnrollmentTransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    school_class_id: int


class EnrollmentOut(ORMModel):
    id: int
    student_id: int
    course_id: int
    school_class_id: int
    is_active: bool
    enrolled_at: datetime
    ended_at: datetime | None


class EnrollmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int | None = None
    course_id: int | None = None
    school_class_id: int | None = None
    is_active: bool | None = None


class TeacherClassOut(ORMModel):
    id: int
    user_id: int
    school_class_id: int
    is_active: bool
    assigned_at: datetime
    ended_at: datetime | None


class TeacherClassUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int | None = None
    school_class_id: int | None = None
    is_active: bool | None = None


class TeacherCourseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int
    course_id: int
    school_class_id: int


class TeacherCourseOut(ORMModel):
    id: int
    user_id: int
    course_id: int
    school_class_id: int
    is_active: bool
    assigned_at: datetime
    ended_at: datetime | None


class TeacherCourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: int | None = None
    course_id: int | None = None
    school_class_id: int | None = None
    is_active: bool | None = None


class TimetableIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: int
    school_class_id: int
    teacher_user_id: int
    classroom_id: int | None = None
    day_of_week: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    valid_from: date | None = None
    valid_until: date | None = None


class TimetableUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: int | None = None
    school_class_id: int | None = None
    teacher_user_id: int | None = None
    classroom_id: int | None = None
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    is_active: bool | None = None


class TimetableOut(ORMModel):
    id: int
    course_id: int
    school_class_id: int
    teacher_user_id: int
    classroom_id: int
    day_of_week: int
    start_time: time
    end_time: time
    valid_from: date | None
    valid_until: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class OpenSessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timetable_entry_id: int | None = None
    course_id: int | None = None
    school_class_id: int | None = None
    classroom_id: int | None = None
    teacher_user_id: int | None = None
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    manual_reason: str | None = Field(default=None, max_length=500)


class CancelSessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=8, max_length=500)


class RoomDeviceOut(BaseModel):
    id: int
    device_id: str
    name: str


class AttendanceSessionOut(BaseModel):
    id: int
    course_id: int
    course_code: str | None = None
    course_name: str
    school_class_id: int
    school_class_code: str
    school_class_name: str
    teacher_user_id: int | None
    teacher_name: str | None
    classroom_id: int
    classroom_code: str | None = None
    classroom_name: str
    program_id: int | None = None
    program_name: str | None = None
    program_note: str | None = None
    room_devices: list[RoomDeviceOut] = []
    timetable_entry_id: int | None
    session_date: date
    starts_at: datetime
    ends_at: datetime
    starts_at_local: str
    ends_at_local: str
    timezone: str
    status: str
    opened_at: datetime | None
    closed_at: datetime | None
    activation_mode: str
    manual_reason: str | None
    present_count: int


class AttendanceCorrectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    reason: str = Field(min_length=8, max_length=500)

    @field_validator("status")
    @classmethod
    def status_ok(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in {"present", "late", "absent", "excused"}:
            raise ValueError("Status must be present, late, absent, or excused")
        return cleaned


class RfidEventOut(ORMModel):
    id: int
    card_id: int | None
    card_uid: str
    student_id: int | None
    action: str
    note: str | None
    actor_user_id: int | None
    created_at: datetime


class DeviceEventOut(BaseModel):
    id: int
    event_id: str
    event_type: str
    processing_status: str
    result_code: str | None
    created_at: datetime
    created_at_local: str | None = None


class _NamedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("name", check_fields=False)
    @classmethod
    def strip_name(cls, value):
        if value is None:
            return value
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        return cleaned

    @field_validator("code", "address", mode="before", check_fields=False)
    @classmethod
    def blank_optional(cls, value):
        return _blank_to_none(value)

    @field_validator("code", check_fields=False)
    @classmethod
    def compact_code(cls, value):
        return _optional_code(value)


class UniversityIn(_NamedIn):
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)


class UniversityUpdate(_NamedIn):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)


class UniversityOut(ORMModel):
    id: int
    name: str
    code: str | None = None
    is_active: bool


class CampusIn(_NamedIn):
    university_id: int
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=300)


class CampusUpdate(_NamedIn):
    university_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=300)


class CampusOut(ORMModel):
    id: int
    university_id: int
    name: str
    code: str | None = None
    address: str | None = None
    is_active: bool


class FloorIn(_NamedIn):
    building_id: int
    level: int = Field(ge=-5, le=200)
    name: str = Field(min_length=1, max_length=100)


class FloorUpdate(_NamedIn):
    level: int | None = Field(default=None, ge=-5, le=200)
    name: str | None = Field(default=None, min_length=1, max_length=100)


class FloorOut(ORMModel):
    id: int
    building_id: int
    level: int
    name: str
    is_active: bool
