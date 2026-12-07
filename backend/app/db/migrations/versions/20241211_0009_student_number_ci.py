"""Case-insensitive uniqueness for student numbers.

Revision ID: 0009_student_number_ci
Revises: 0008_integrity_indexes
Create Date: 2024-12-11

Additive. Creates one unique expression index on upper(student_number). If existing rows would
violate it (for example "S001" and "s001"), the index is skipped with a printed message and no
row is changed, merged or deleted: run `python -m app.scripts.integrity_report`, resolve the
listed students by hand, then run `alembic upgrade head` again.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_student_number_ci"
down_revision: Union[str, Sequence[str], None] = "0008_integrity_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NAME = "uq_students_number_upper"


def _present(bind) -> bool:
    if bind.dialect.name == "sqlite":
        return bind.execute(sa.text("SELECT 1 FROM sqlite_master WHERE type='index' AND name=:n"), {"n": NAME}).first() is not None
    return bind.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname = :n"), {"n": NAME}).first() is not None


def upgrade() -> None:
    bind = op.get_bind()
    if _present(bind):
        return
    duplicate = bind.execute(sa.text("SELECT 1 FROM students GROUP BY upper(student_number) HAVING COUNT(*) > 1")).first()
    if duplicate is not None:
        print(f"[0009] SKIPPED {NAME}: student numbers that differ only by case exist. Resolve them, then run alembic upgrade head again.")
        return
    bind.execute(sa.text(f"CREATE UNIQUE INDEX {NAME} ON students (upper(student_number))"))
    print(f"[0009] created {NAME}")


def downgrade() -> None:
    bind = op.get_bind()
    if _present(bind):
        bind.execute(sa.text(f"DROP INDEX {NAME}"))
