"""Store the meeting place on the class.

Revision ID: 0006_class_room
Revises: 0005_optional_codes
Create Date: 2024-12-08

Additive only. school_classes.classroom_id is nullable and points at the
existing classrooms row. Devices, attendance, and timetable rows keep their
own classroom_id values. No table is dropped.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_class_room"
down_revision: Union[str, Sequence[str], None] = "0005_optional_codes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("school_classes") as batch:
        batch.add_column(sa.Column("classroom_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_school_classes_classroom_id",
            "classrooms",
            ["classroom_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_school_classes_classroom_id", ["classroom_id"])


def downgrade() -> None:
    with op.batch_alter_table("school_classes") as batch:
        batch.drop_index("ix_school_classes_classroom_id")
        batch.drop_constraint("fk_school_classes_classroom_id", type_="foreignkey")
        batch.drop_column("classroom_id")
