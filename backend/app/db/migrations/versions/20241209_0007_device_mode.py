"""Label a device as a simulation record or a physical terminal.

Revision ID: 0007_device_mode
Revises: 0006_class_room
Create Date: 2024-12-09

Additive only. Existing rows become physical. An administrator can change
the mode. No table is dropped and no attendance row is rewritten.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_device_mode"
down_revision: Union[str, Sequence[str], None] = "0006_class_room"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("device_nodes") as batch:
        batch.add_column(sa.Column("device_mode", sa.String(length=16), nullable=False, server_default="physical"))


def downgrade() -> None:
    with op.batch_alter_table("device_nodes") as batch:
        batch.drop_column("device_mode")
