"""API schemas. Embeddings, password hashes, and device key hashes are not response fields."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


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
    class_name: str = Field(min_length=1, max_length=120)
    email: EmailStr | None = None

    @field_validator("student_number", "first_name", "last_name", "class_name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value is required")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def blank_email(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value


class StudentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_number: str | None = Field(default=None, min_length=1, max_length=64)
    first_name: str | None = Field(default=None, min_length=1, max_length=120)
    last_name: str | None = Field(default=None, min_length=1, max_length=120)
    class_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None
    is_active: bool | None = None

    @field_validator("email", mode="before")
    @classmethod
    def blank_email(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value


class StudentOut(ORMModel):
    id: int
    student_number: str
    first_name: str
    last_name: str
    class_name: str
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


class ClassroomIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=64)
    location: str | None = Field(default=None, max_length=300)

    @field_validator("name", "code")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value is required")
        return cleaned

    @field_validator("code")
    @classmethod
    def upper_code(cls, value: str) -> str:
        return value.strip().upper()


class ClassroomUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    location: str | None = Field(default=None, max_length=300)
    is_active: bool | None = None

    @field_validator("code")
    @classmethod
    def upper_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Code is required")
        return cleaned


class ClassroomOut(ORMModel):
    id: int
    name: str
    code: str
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
    device_type: str = Field(default="esp32_node", min_length=1, max_length=64)
    camera_capture_url: str | None = Field(default=None, max_length=500)

    @field_validator("device_id")
    @classmethod
    def device_id_ok(cls, value: str) -> str:
        cleaned = value.strip()
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
        if len(cleaned) < 3 or any(ch not in allowed for ch in cleaned):
            raise ValueError("device_id may contain letters, numbers, dash, and underscore")
        return cleaned

    @field_validator("camera_capture_url", mode="before")
    @classmethod
    def camera_url(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        text = str(value).strip()
        if text.startswith(("http://", "https://", "usb://")):
            return text
        raise ValueError("Camera URL must start with http://, https://, or usb://")


class DeviceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    classroom_id: int | None = None
    device_type: str | None = Field(default=None, min_length=1, max_length=64)
    camera_capture_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    clear_classroom: bool = False

    @field_validator("camera_capture_url", mode="before")
    @classmethod
    def camera_url(cls, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        text = str(value).strip()
        if text.startswith(("http://", "https://", "usb://")):
            return text
        raise ValueError("Camera URL must start with http://, https://, or usb://")


class DeviceOut(ORMModel):
    id: int
    device_id: str
    name: str
    classroom_id: int | None
    classroom_code: str | None = None
    classroom_name: str | None = None
    device_type: str
    camera_capture_url: str | None
    last_seen_at: datetime | None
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


class RFIDOut(ORMModel):
    id: int
    student_id: int
    student_number: str | None = None
    student_name: str | None = None
    card_uid: str
    is_active: bool
    assigned_at: datetime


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


class VerificationOut(DeviceStatusOut):
    student_id: int | None = None
    device_id: str | None = None
    card_uid: str | None = None
    face_similarity: float | None = None
    result_message: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None


class ManualAttendanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    classroom_id: int
    reason: str = Field(min_length=8, max_length=500)
    attendance_date: date | None = None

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
    classroom_code: str
    classroom_name: str
    device_id: str | None
    device_name: str | None
    attendance_date: date
    attendance_time: datetime
    attendance_time_local: str
    timezone: str
    status: str
    verification_method: str
    face_similarity: float | None
    manual_reason: str | None
    created_at: datetime


class AttendancePage(PageMeta):
    items: list[AttendanceOut]


class TodaySummary(BaseModel):
    date: date
    timezone: str
    verified_count: int
    manual_count: int
    failed_attempts: int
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
    recent_activity: list[AuditOut]
    recent_failures: list[FailureOut]
    recognition_operational: bool
    recognition_message: str
