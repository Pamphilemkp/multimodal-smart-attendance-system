"""Deleting a student removes that student's own rows and leaves everyone else."""

from app.core.timeutil import utcnow
from app.db.session import get_session_factory
from app.models import (
    AttendanceRecord,
    BiometricConsent,
    Course,
    Enrollment,
    FaceTemplate,
    RFIDCard,
    RfidCardEvent,
    SchoolClass,
    Student,
    StudentClassAssignment,
    VerificationSession,
)
from tests.conftest import delete, login, make_user, post
from tests.factories import open_manual_session
from tests.test_system import _card, _student, _world


def test_delete_student_removes_card_face_attendance_and_enrollment(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    grace = _student(client, "S200", "Grace", "Hopper")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _card(client, grace["id"], "BBBB2222").status_code == 201
    opened = open_manual_session(client, room["id"], [ada["id"], grace["id"]])
    now = utcnow()
    db = get_session_factory()()
    try:
        card = db.query(RFIDCard).filter(RFIDCard.student_id == ada["id"]).one()
        db.add(
            FaceTemplate(
                student_id=ada["id"],
                encrypted_embedding="ciphertext",
                model_name="sface",
                model_version="test",
                is_active=True,
                created_at=now,
            )
        )
        db.add(
            BiometricConsent(
                student_id=ada["id"],
                purpose="attendance",
                granted_at=now,
                is_active=True,
            )
        )
        db.add(
            VerificationSession(
                student_id=ada["id"],
                device_node_id=device["id"],
                card_uid=card.card_uid,
                attendance_session_id=opened["session"]["id"],
                status="completed",
                created_at=now,
                expires_at=now,
                result_code="FACE_VERIFIED",
            )
        )
        db.add(
            AttendanceRecord(
                student_id=ada["id"],
                classroom_id=room["id"],
                device_node_id=device["id"],
                attendance_session_id=opened["session"]["id"],
                course_id=opened["course"]["id"],
                school_class_id=opened["school_class"]["id"],
                attendance_date=now.date(),
                attendance_time=now,
                period_key=f"session:{opened['session']['id']}",
                status="present",
                verification_method="rfid_face",
                created_at=now,
            )
        )
        db.add(
            RfidCardEvent(
                card_id=card.id,
                card_uid=card.card_uid,
                student_id=ada["id"],
                action="assigned",
                created_at=now,
            )
        )
        db.commit()
    finally:
        db.close()

    removed = delete(client, f"/api/v1/students/{ada['id']}")
    assert removed.status_code == 204, removed.text
    missing = client.get(f"/api/v1/students/{ada['id']}")
    assert missing.status_code == 404

    db = get_session_factory()()
    try:
        assert db.get(Student, ada["id"]) is None
        assert db.get(Student, grace["id"]) is not None
        assert db.query(RFIDCard).filter(RFIDCard.student_id == ada["id"]).count() == 0
        assert db.query(RFIDCard).filter(RFIDCard.card_uid == "BBBB2222").count() == 1
        assert db.query(FaceTemplate).filter(FaceTemplate.student_id == ada["id"]).count() == 0
        assert db.query(BiometricConsent).filter(BiometricConsent.student_id == ada["id"]).count() == 0
        assert db.query(VerificationSession).filter(VerificationSession.student_id == ada["id"]).count() == 0
        assert db.query(AttendanceRecord).filter(AttendanceRecord.student_id == ada["id"]).count() == 0
        assert db.query(Enrollment).filter(Enrollment.student_id == ada["id"]).count() == 0
        assert db.query(StudentClassAssignment).filter(StudentClassAssignment.student_id == ada["id"]).count() == 0
        assert db.query(RfidCardEvent).filter(RfidCardEvent.student_id == ada["id"]).count() == 0
        assert db.query(Enrollment).filter(Enrollment.student_id == grace["id"]).count() == 1
        assert db.get(SchoolClass, opened["school_class"]["id"]) is not None
        assert db.get(Course, opened["course"]["id"]) is not None
    finally:
        db.close()


def test_teacher_cannot_delete_a_student(client, admin):
    ada = _student(client, "S100", "Ada", "Lovelace")
    make_user("teacher@example.com", "teacher", "Test Teacher")
    assert login(client, "teacher@example.com").status_code == 200
    denied = delete(client, f"/api/v1/students/{ada['id']}")
    assert denied.status_code == 403
    assert client.get(f"/api/v1/students/{ada['id']}").status_code == 200
