"""Database-level uniqueness for emails, enrollments, class membership, and active cards.

Revision ID: 0008_integrity_indexes
Revises: 0007_device_mode
Create Date: 2024-12-10

Additive and data-preserving. Only indexes and one nullable column (device_nodes.last_heartbeat_at) are created. No table, column, or row
is changed or removed.

Each index is created only when the existing rows already satisfy it. If an
existing database already holds rows that would violate a rule, that one index is
skipped and a message is printed. The application still enforces the rule for new
writes, and the System diagnostics page lists every index that is missing so an
administrator can clean the duplicates and re-run `alembic upgrade head`.
Re-running is safe: an existing index is left alone.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_integrity_indexes"
down_revision: Union[str, Sequence[str], None] = "0007_device_mode"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# name, table, index SQL columns, WHERE clause, duplicate-detection SQL
_RULES = (
    (
        "uq_students_email_lower",
        "students",
        "lower(email)",
        "email IS NOT NULL",
        "SELECT 1 FROM students WHERE email IS NOT NULL GROUP BY lower(email) HAVING COUNT(*) > 1",
    ),
    (
        "uq_rfid_one_active_per_student",
        "rfid_cards",
        "student_id",
        "is_active",
        "SELECT 1 FROM rfid_cards WHERE is_active GROUP BY student_id HAVING COUNT(*) > 1",
    ),
    (
        "uq_student_class_active",
        "student_class_assignments",
        "student_id, school_class_id",
        "is_active",
        "SELECT 1 FROM student_class_assignments WHERE is_active GROUP BY student_id, school_class_id HAVING COUNT(*) > 1",
    ),
    (
        "uq_enrollment_active_course",
        "enrollments",
        "student_id, course_id",
        "is_active",
        "SELECT 1 FROM enrollments WHERE is_active GROUP BY student_id, course_id HAVING COUNT(*) > 1",
    ),
    (
        "uq_teacher_class_active",
        "teacher_class_assignments",
        "user_id, school_class_id",
        "is_active",
        "SELECT 1 FROM teacher_class_assignments WHERE is_active GROUP BY user_id, school_class_id HAVING COUNT(*) > 1",
    ),
    (
        "uq_teacher_course_active",
        "teacher_course_assignments",
        "user_id, course_id, school_class_id",
        "is_active",
        "SELECT 1 FROM teacher_course_assignments WHERE is_active GROUP BY user_id, course_id, school_class_id HAVING COUNT(*) > 1",
    ),
)


def _existing_indexes(bind) -> set[str]:
    if bind.dialect.name == "sqlite":
        # SQLAlchemy cannot reflect expression indexes on SQLite. Ask the catalog.
        return {row[0] for row in bind.execute(sa.text("SELECT name FROM sqlite_master WHERE type = 'index'"))}
    inspector = sa.inspect(bind)
    names: set[str] = set()
    for table in inspector.get_table_names():
        for index in inspector.get_indexes(table):
            names.add(index["name"])
    return names


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("device_nodes")}
    if "last_heartbeat_at" not in columns:
        with op.batch_alter_table("device_nodes") as batch:
            batch.add_column(sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True))
    present = _existing_indexes(bind)
    for name, table, columns, where, duplicate_sql in _RULES:
        if name in present:
            continue
        if bind.execute(sa.text(duplicate_sql)).first() is not None:
            print(f"[0008] SKIPPED {name}: existing rows in {table} would violate it. Clean them, then run alembic upgrade head again.")
            continue
        bind.execute(sa.text(f"CREATE UNIQUE INDEX {name} ON {table} ({columns}) WHERE {where}"))
        print(f"[0008] created {name}")


def downgrade() -> None:
    bind = op.get_bind()
    present = _existing_indexes(bind)
    for name, *_ in _RULES:
        if name in present:
            bind.execute(sa.text(f"DROP INDEX {name}"))
    with op.batch_alter_table("device_nodes") as batch:
        batch.drop_column("last_heartbeat_at")
