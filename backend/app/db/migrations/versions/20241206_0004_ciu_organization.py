"""CIU organization labels: faculty kind, program level, semester term, student department.

Revision ID: 0004_ciu
Revises: 0003_structure
Create Date: 2024-12-06

Additive only. New columns are nullable. Existing students, faculties,
departments, programs, semesters, and attendance rows keep their values.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_ciu"
down_revision: Union[str, Sequence[str], None] = "0003_structure"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("academic_units") as batch:
        batch.add_column(sa.Column("unit_kind", sa.String(32), nullable=True))
    with op.batch_alter_table("programs") as batch:
        batch.add_column(sa.Column("degree_level", sa.String(32), nullable=True))
    with op.batch_alter_table("semesters") as batch:
        batch.add_column(sa.Column("term", sa.String(32), nullable=True))
    with op.batch_alter_table("students") as batch:
        batch.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("program_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_students_department_id", "departments", ["department_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_students_program_id", "programs", ["program_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_students_department_id", ["department_id"])
        batch.create_index("ix_students_program_id", ["program_id"])


def downgrade() -> None:
    with op.batch_alter_table("students") as batch:
        batch.drop_index("ix_students_program_id")
        batch.drop_index("ix_students_department_id")
        batch.drop_constraint("fk_students_program_id", type_="foreignkey")
        batch.drop_constraint("fk_students_department_id", type_="foreignkey")
        batch.drop_column("program_id")
        batch.drop_column("department_id")
    with op.batch_alter_table("semesters") as batch:
        batch.drop_column("term")
    with op.batch_alter_table("programs") as batch:
        batch.drop_column("degree_level")
    with op.batch_alter_table("academic_units") as batch:
        batch.drop_column("unit_kind")
