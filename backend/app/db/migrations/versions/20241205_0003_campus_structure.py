"""Campus buildings and academic structure.

Revision ID: 0003_structure
Revises: 0002_academic
Create Date: 2024-12-05

Additive only. New tables are empty. Existing classrooms, courses,
classes, users, and attendance rows keep their values. New foreign keys
are nullable.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_structure"
down_revision: Union[str, Sequence[str], None] = "0002_academic"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "buildings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_buildings_code"),
    )
    op.create_index("ix_buildings_code", "buildings", ["code"], unique=True)

    op.create_table(
        "academic_units",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_academic_units_code"),
    )
    op.create_index("ix_academic_units_code", "academic_units", ["code"], unique=True)

    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("academic_unit_id", sa.Integer(), sa.ForeignKey("academic_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_departments_code"),
    )
    op.create_index("ix_departments_code", "departments", ["code"], unique=True)
    op.create_index("ix_departments_academic_unit_id", "departments", ["academic_unit_id"])

    op.create_table(
        "academic_years",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_academic_years_code"),
    )
    op.create_index("ix_academic_years_code", "academic_years", ["code"], unique=True)

    op.create_table(
        "programs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_programs_code"),
    )
    op.create_index("ix_programs_code", "programs", ["code"], unique=True)
    op.create_index("ix_programs_department_id", "programs", ["department_id"])

    op.create_table(
        "semesters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("academic_year_id", sa.Integer(), sa.ForeignKey("academic_years.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_semesters_code"),
    )
    op.create_index("ix_semesters_code", "semesters", ["code"], unique=True)
    op.create_index("ix_semesters_academic_year_id", "semesters", ["academic_year_id"])

    with op.batch_alter_table("classrooms") as batch:
        batch.add_column(sa.Column("building_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_classrooms_building_id", "buildings", ["building_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_classrooms_building_id", ["building_id"])

    with op.batch_alter_table("courses") as batch:
        batch.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("program_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("semester_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_courses_department_id", "departments", ["department_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_courses_program_id", "programs", ["program_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_courses_semester_id", "semesters", ["semester_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_courses_department_id", ["department_id"])
        batch.create_index("ix_courses_program_id", ["program_id"])
        batch.create_index("ix_courses_semester_id", ["semester_id"])

    with op.batch_alter_table("school_classes") as batch:
        batch.add_column(sa.Column("program_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_school_classes_program_id", "programs", ["program_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_school_classes_program_id", ["program_id"])


def downgrade() -> None:
    with op.batch_alter_table("school_classes") as batch:
        batch.drop_index("ix_school_classes_program_id")
        batch.drop_constraint("fk_school_classes_program_id", type_="foreignkey")
        batch.drop_column("program_id")
    with op.batch_alter_table("courses") as batch:
        batch.drop_index("ix_courses_semester_id")
        batch.drop_index("ix_courses_program_id")
        batch.drop_index("ix_courses_department_id")
        batch.drop_constraint("fk_courses_semester_id", type_="foreignkey")
        batch.drop_constraint("fk_courses_program_id", type_="foreignkey")
        batch.drop_constraint("fk_courses_department_id", type_="foreignkey")
        batch.drop_column("semester_id")
        batch.drop_column("program_id")
        batch.drop_column("department_id")
    with op.batch_alter_table("classrooms") as batch:
        batch.drop_index("ix_classrooms_building_id")
        batch.drop_constraint("fk_classrooms_building_id", type_="foreignkey")
        batch.drop_column("building_id")
    op.drop_index("ix_semesters_academic_year_id", table_name="semesters")
    op.drop_index("ix_semesters_code", table_name="semesters")
    op.drop_table("semesters")
    op.drop_index("ix_programs_department_id", table_name="programs")
    op.drop_index("ix_programs_code", table_name="programs")
    op.drop_table("programs")
    op.drop_index("ix_academic_years_code", table_name="academic_years")
    op.drop_table("academic_years")
    op.drop_index("ix_departments_academic_unit_id", table_name="departments")
    op.drop_index("ix_departments_code", table_name="departments")
    op.drop_table("departments")
    op.drop_index("ix_academic_units_code", table_name="academic_units")
    op.drop_table("academic_units")
    op.drop_index("ix_buildings_code", table_name="buildings")
    op.drop_table("buildings")
