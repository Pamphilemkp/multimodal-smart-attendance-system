"""University > Campus > Building > Floor > Room hierarchy.

Revision ID: 0010_locations
Revises: 0009_student_number_ci
Create Date: 2024-12-12

Additive. Creates universities, campuses and floors, and adds two NULLABLE link columns:
buildings.campus_id and classrooms.floor_id. No existing building, room, device, class or
attendance row is changed, moved or deleted. Rooms and devices that predate the hierarchy keep
working and simply show no campus or floor until an administrator links them.

The columns are added with a plain ALTER TABLE ... ADD COLUMN so SQLite never has to rebuild
the buildings or classrooms tables (rebuilding tables that other tables reference is the risky
part of SQLite migrations).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_locations"
down_revision: Union[str, Sequence[str], None] = "0009_student_number_ci"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(bind, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "universities" not in tables:
        op.create_table(
            "universities",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("code", sa.String(64), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_universities_code", "universities", ["code"], unique=True)
    if "campuses" not in tables:
        op.create_table(
            "campuses",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("university_id", sa.Integer(), sa.ForeignKey("universities.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("code", sa.String(64), nullable=True),
            sa.Column("address", sa.String(300), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_campuses_code", "campuses", ["code"], unique=True)
        op.create_index("ix_campuses_university_id", "campuses", ["university_id"])
    if "floors" not in tables:
        op.create_table(
            "floors",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("building_id", sa.Integer(), sa.ForeignKey("buildings.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("level", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("building_id", "level", name="uq_floor_building_level"),
        )
        op.create_index("ix_floors_building_id", "floors", ["building_id"])
    if "campus_id" not in _columns(bind, "buildings"):
        op.execute("ALTER TABLE buildings ADD COLUMN campus_id INTEGER REFERENCES campuses(id) ON DELETE SET NULL")
        op.create_index("ix_buildings_campus_id", "buildings", ["campus_id"])
    if "floor_id" not in _columns(bind, "classrooms"):
        op.execute("ALTER TABLE classrooms ADD COLUMN floor_id INTEGER REFERENCES floors(id) ON DELETE SET NULL")
        op.create_index("ix_classrooms_floor_id", "classrooms", ["floor_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite cannot drop a column that carries a foreign key without rebuilding tables that
        # other tables reference, and a dropped parent table would leave dangling references that
        # make later writes fail. The safe downgrade therefore only clears the new links and
        # keeps the (empty-of-meaning) tables and columns. The real rollback is the pre-upgrade
        # backup. Running `alembic upgrade head` again is safe: every step checks first.
        op.execute("UPDATE buildings SET campus_id = NULL")
        op.execute("UPDATE classrooms SET floor_id = NULL")
        print("[0010] SQLite downgrade cleared campus/floor links and kept the tables. Restore the backup for a full rollback.")
        return
    op.drop_index("ix_classrooms_floor_id", table_name="classrooms")
    op.drop_column("classrooms", "floor_id")
    op.drop_index("ix_buildings_campus_id", table_name="buildings")
    op.drop_column("buildings", "campus_id")
    op.drop_table("floors")
    op.drop_table("campuses")
    op.drop_table("universities")
