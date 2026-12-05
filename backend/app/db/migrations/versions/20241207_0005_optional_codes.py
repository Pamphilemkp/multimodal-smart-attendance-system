"""Optional short codes for records that are identified by name.

Revision ID: 0005_optional_codes
Revises: 0004_ciu
Create Date: 2024-12-07

Additive only. Existing code values stay. New rows may leave the code null.
School class codes stay required. Unique codes still reject a repeated
non-null value. SQLite allows more than one NULL in a unique column.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_optional_codes"
down_revision: Union[str, Sequence[str], None] = "0004_ciu"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = (
    "academic_units",
    "departments",
    "programs",
    "academic_years",
    "semesters",
    "courses",
    "buildings",
    "classrooms",
)


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table) as batch:
            batch.alter_column("code", existing_type=sa.String(length=64), nullable=True)


def downgrade() -> None:
    for table in reversed(_TABLES):
        with op.batch_alter_table(table) as batch:
            batch.alter_column("code", existing_type=sa.String(length=64), nullable=False)
