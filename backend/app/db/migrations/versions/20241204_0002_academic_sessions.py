"""Academic structure, attendance sessions, and official RFID timestamps.

Revision ID: 0002_academic
Revises: 0001_initial
Create Date: 2024-12-04

Additive only. Existing attendance rows stay. Legacy uniqueness
(student, classroom, school-local period_key) is kept. New session
attendance also has a partial unique index on (student_id, attendance_session_id).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_academic"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "school_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_school_classes_code"),
    )
    op.create_index("ix_school_classes_code", "school_classes", ["code"], unique=True)

    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_courses_code"),
    )
    op.create_index("ix_courses_code", "courses", ["code"], unique=True)

    op.create_table(
        "student_class_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_student_class_assignments_student_id", "student_class_assignments", ["student_id"])
    op.create_index("ix_student_class_assignments_school_class_id", "student_class_assignments", ["school_class_id"])

    op.create_table(
        "enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_enrollments_student_id", "enrollments", ["student_id"])
    op.create_index("ix_enrollments_course_id", "enrollments", ["course_id"])
    op.create_index("ix_enrollments_school_class_id", "enrollments", ["school_class_id"])

    op.create_table(
        "teacher_class_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_teacher_class_assignments_user_id", "teacher_class_assignments", ["user_id"])
    op.create_index("ix_teacher_class_assignments_school_class_id", "teacher_class_assignments", ["school_class_id"])

    op.create_table(
        "teacher_course_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_teacher_course_assignments_user_id", "teacher_course_assignments", ["user_id"])
    op.create_index("ix_teacher_course_assignments_course_id", "teacher_course_assignments", ["course_id"])
    op.create_index("ix_teacher_course_assignments_school_class_id", "teacher_course_assignments", ["school_class_id"])

    op.create_table(
        "timetable_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("teacher_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("classroom_id", sa.Integer(), sa.ForeignKey("classrooms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_timetable_day"),
        sa.CheckConstraint("start_time < end_time", name="ck_timetable_times"),
    )
    op.create_index("ix_timetable_entries_course_id", "timetable_entries", ["course_id"])
    op.create_index("ix_timetable_entries_school_class_id", "timetable_entries", ["school_class_id"])
    op.create_index("ix_timetable_entries_teacher_user_id", "timetable_entries", ["teacher_user_id"])
    op.create_index("ix_timetable_entries_classroom_id", "timetable_entries", ["classroom_id"])

    op.create_table(
        "attendance_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("school_class_id", sa.Integer(), sa.ForeignKey("school_classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("teacher_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("classroom_id", sa.Integer(), sa.ForeignKey("classrooms.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("timetable_entry_id", sa.Integer(), sa.ForeignKey("timetable_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opened_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("closed_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("activation_mode", sa.String(32), nullable=False),
        sa.Column("manual_reason", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('scheduled', 'open', 'closed', 'cancelled')", name="ck_attendance_session_status"),
        sa.CheckConstraint("activation_mode IN ('timetable', 'manual')", name="ck_attendance_session_mode"),
    )
    op.create_index("ix_attendance_sessions_course_id", "attendance_sessions", ["course_id"])
    op.create_index("ix_attendance_sessions_school_class_id", "attendance_sessions", ["school_class_id"])
    op.create_index("ix_attendance_sessions_teacher_user_id", "attendance_sessions", ["teacher_user_id"])
    op.create_index("ix_attendance_sessions_classroom_id", "attendance_sessions", ["classroom_id"])
    op.create_index("ix_attendance_sessions_timetable_entry_id", "attendance_sessions", ["timetable_entry_id"])
    op.create_index("ix_attendance_sessions_session_date", "attendance_sessions", ["session_date"])
    op.create_index(
        "uq_open_session_classroom",
        "attendance_sessions",
        ["classroom_id"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "uq_open_session_class",
        "attendance_sessions",
        ["school_class_id"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
        postgresql_where=sa.text("status = 'open'"),
    )

    op.create_table(
        "rfid_card_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("card_id", sa.Integer(), sa.ForeignKey("rfid_cards.id", ondelete="SET NULL"), nullable=True),
        sa.Column("card_uid", sa.String(64), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rfid_card_events_card_id", "rfid_card_events", ["card_id"])
    op.create_index("ix_rfid_card_events_card_uid", "rfid_card_events", ["card_uid"])
    op.create_index("ix_rfid_card_events_student_id", "rfid_card_events", ["student_id"])
    op.create_index("ix_rfid_card_events_created_at", "rfid_card_events", ["created_at"])

    with op.batch_alter_table("verification_sessions") as batch:
        batch.add_column(sa.Column("rfid_scanned_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("attendance_session_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_verification_attendance_session",
            "attendance_sessions",
            ["attendance_session_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_verification_sessions_attendance_session_id", ["attendance_session_id"])

    with op.batch_alter_table("attendance_records") as batch:
        batch.add_column(sa.Column("attendance_session_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("course_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("school_class_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("rfid_scanned_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("is_late", sa.Boolean(), nullable=False, server_default=sa.text("0")))
        batch.add_column(sa.Column("correction_reason", sa.String(500), nullable=True))
        batch.add_column(sa.Column("original_status", sa.String(32), nullable=True))
        batch.add_column(sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("corrected_by_user_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_attendance_session", "attendance_sessions", ["attendance_session_id"], ["id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_attendance_course", "courses", ["course_id"], ["id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_attendance_school_class", "school_classes", ["school_class_id"], ["id"], ondelete="RESTRICT")
        batch.create_foreign_key("fk_attendance_corrected_by", "users", ["corrected_by_user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_attendance_records_attendance_session_id", ["attendance_session_id"])
        batch.create_index("ix_attendance_records_course_id", ["course_id"])
        batch.create_index("ix_attendance_records_school_class_id", ["school_class_id"])

    op.create_index(
        "uq_attendance_student_session",
        "attendance_records",
        ["student_id", "attendance_session_id"],
        unique=True,
        sqlite_where=sa.text("attendance_session_id IS NOT NULL"),
        postgresql_where=sa.text("attendance_session_id IS NOT NULL"),
    )

    op.execute("UPDATE verification_sessions SET rfid_scanned_at = created_at WHERE rfid_scanned_at IS NULL")
    op.execute("UPDATE attendance_records SET recorded_at = created_at WHERE recorded_at IS NULL")
    op.execute(
        "UPDATE attendance_records SET rfid_scanned_at = attendance_time, verified_at = created_at "
        "WHERE verification_method = 'rfid_face' AND rfid_scanned_at IS NULL"
    )


def downgrade() -> None:
    op.drop_index("uq_attendance_student_session", table_name="attendance_records")
    with op.batch_alter_table("attendance_records") as batch:
        batch.drop_index("ix_attendance_records_school_class_id")
        batch.drop_index("ix_attendance_records_course_id")
        batch.drop_index("ix_attendance_records_attendance_session_id")
        batch.drop_constraint("fk_attendance_corrected_by", type_="foreignkey")
        batch.drop_constraint("fk_attendance_school_class", type_="foreignkey")
        batch.drop_constraint("fk_attendance_course", type_="foreignkey")
        batch.drop_constraint("fk_attendance_session", type_="foreignkey")
        batch.drop_column("corrected_by_user_id")
        batch.drop_column("corrected_at")
        batch.drop_column("original_status")
        batch.drop_column("correction_reason")
        batch.drop_column("is_late")
        batch.drop_column("recorded_at")
        batch.drop_column("verified_at")
        batch.drop_column("rfid_scanned_at")
        batch.drop_column("school_class_id")
        batch.drop_column("course_id")
        batch.drop_column("attendance_session_id")
    with op.batch_alter_table("verification_sessions") as batch:
        batch.drop_index("ix_verification_sessions_attendance_session_id")
        batch.drop_constraint("fk_verification_attendance_session", type_="foreignkey")
        batch.drop_column("attendance_session_id")
        batch.drop_column("rfid_scanned_at")
    op.drop_table("rfid_card_events")
    op.drop_index("uq_open_session_class", table_name="attendance_sessions")
    op.drop_index("uq_open_session_classroom", table_name="attendance_sessions")
    op.drop_table("attendance_sessions")
    op.drop_table("timetable_entries")
    op.drop_table("teacher_course_assignments")
    op.drop_table("teacher_class_assignments")
    op.drop_table("enrollments")
    op.drop_table("student_class_assignments")
    op.drop_table("courses")
    op.drop_table("school_classes")
