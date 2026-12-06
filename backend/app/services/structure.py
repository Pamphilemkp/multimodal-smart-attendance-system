"""Faculties, departments, programs, academic years, and semesters.

AcademicUnit is the faculty or school table. A department sits inside one
faculty or school. A program sits inside one department. A course is a
subject. A class (SchoolClass) is a teaching group such as cu111 or st202.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.codes import optional_short_code
from app.core.errors import AppError
from app.core.timeutil import utcnow
from app.models import AcademicUnit, AcademicYear, Department, Program, Semester
from app.services.audit import write_audit

UNIT_KINDS = {"faculty", "school", "institute", "vocational_school"}
DEGREE_LEVELS = {"associate", "undergraduate", "master", "doctoral", "certificate"}
TERMS = {"fall", "spring", "summer"}


def require_active(db: Session, model, row_id: int | None, label: str):
    if row_id is None:
        raise AppError(f"{label} not found", 404)
    row = db.get(model, row_id)
    if row is None or not row.is_active:
        raise AppError(f"{label} not found", 404)
    return row


def _choice(value, allowed: set[str], message: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    cleaned = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned not in allowed:
        raise AppError(message, 422)
    return cleaned


def _dates(starts_on, ends_on) -> None:
    if starts_on and ends_on and starts_on > ends_on:
        raise AppError("The start date must be on or before the end date", 422)


def _flush(db: Session, message: str) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(message, 409) from exc


def _touch(row) -> None:
    row.updated_at = utcnow()


def _reject_same_name(db: Session, model, name: str, message: str, exclude_id: int | None = None, **filters) -> None:
    cleaned = (name or "").strip()
    if not cleaned:
        return
    stmt = select(model)
    for key, value in filters.items():
        stmt = stmt.where(getattr(model, key) == value)
    folded = cleaned.casefold()
    for row in db.scalars(stmt).all():
        if exclude_id is not None and row.id == exclude_id:
            continue
        if (row.name or "").strip().casefold() == folded:
            raise AppError(message, 409)


def create_unit(db: Session, name: str, code: str | None, unit_kind: str | None, actor_id: int) -> AcademicUnit:
    _reject_same_name(db, AcademicUnit, name, "A faculty or school with this name already exists")
    row = AcademicUnit(
        name=name.strip(),
        code=optional_short_code(code),
        unit_kind=_choice(unit_kind, UNIT_KINDS, "Kind must be faculty, school, institute, or vocational_school"),
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    _flush(db, "Faculty or school code already exists")
    write_audit(db, actor_id, "academic_unit.created", "academic_unit", row.id, {"code": row.code, "unit_kind": row.unit_kind})
    db.commit()
    db.refresh(row)
    return row


def update_unit(db: Session, unit_id: int, changes: dict, actor_id: int) -> AcademicUnit:
    row = db.get(AcademicUnit, unit_id)
    if row is None:
        raise AppError("Faculty or school not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
        _reject_same_name(db, AcademicUnit, changes["name"], "A faculty or school with this name already exists", exclude_id=row.id)
    if "unit_kind" in changes:
        changes["unit_kind"] = _choice(changes["unit_kind"], UNIT_KINDS, "Kind must be faculty, school, institute, or vocational_school")
    for key, value in changes.items():
        setattr(row, key, value)
    _touch(row)
    _flush(db, "Faculty or school code already exists")
    write_audit(db, actor_id, "academic_unit.updated", "academic_unit", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_unit(db: Session, unit_id: int, actor_id: int) -> AcademicUnit:
    row = db.get(AcademicUnit, unit_id)
    if row is None:
        raise AppError("Faculty or school not found", 404)
    row.is_active = False
    _touch(row)
    write_audit(db, actor_id, "academic_unit.deactivated", "academic_unit", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def get_unit(db: Session, unit_id: int) -> AcademicUnit:
    row = db.get(AcademicUnit, unit_id)
    if row is None:
        raise AppError("Faculty or school not found", 404)
    return row


def list_units(db: Session, is_active: bool | None = None) -> list[AcademicUnit]:
    stmt = select(AcademicUnit)
    if is_active is not None:
        stmt = stmt.where(AcademicUnit.is_active.is_(is_active))
    return list(db.scalars(stmt.order_by(AcademicUnit.name, AcademicUnit.id)).all())


def create_department(db: Session, academic_unit_id: int, name: str, code: str | None, actor_id: int) -> Department:
    require_active(db, AcademicUnit, academic_unit_id, "Faculty or school")
    _reject_same_name(
        db,
        Department,
        name,
        "A department with this name already exists in that faculty",
        academic_unit_id=academic_unit_id,
    )
    row = Department(
        academic_unit_id=academic_unit_id,
        name=name.strip(),
        code=optional_short_code(code),
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    _flush(db, "Department code already exists")
    write_audit(db, actor_id, "department.created", "department", row.id, {"code": row.code, "academic_unit_id": academic_unit_id})
    db.commit()
    db.refresh(row)
    return row


def update_department(db: Session, department_id: int, changes: dict, actor_id: int) -> Department:
    row = db.get(Department, department_id)
    if row is None:
        raise AppError("Department not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
        unit_id = changes.get("academic_unit_id", row.academic_unit_id)
        _reject_same_name(
            db,
            Department,
            changes["name"],
            "A department with this name already exists in that faculty",
            exclude_id=row.id,
            academic_unit_id=unit_id,
        )
    if "academic_unit_id" in changes:
        if changes["academic_unit_id"] is None:
            raise AppError("A department belongs to a faculty or school", 422)
        require_active(db, AcademicUnit, changes["academic_unit_id"], "Faculty or school")
    for key, value in changes.items():
        setattr(row, key, value)
    _touch(row)
    _flush(db, "Department code already exists")
    write_audit(db, actor_id, "department.updated", "department", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_department(db: Session, department_id: int, actor_id: int) -> Department:
    row = db.get(Department, department_id)
    if row is None:
        raise AppError("Department not found", 404)
    row.is_active = False
    _touch(row)
    write_audit(db, actor_id, "department.deactivated", "department", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def get_department(db: Session, department_id: int) -> Department:
    row = db.get(Department, department_id)
    if row is None:
        raise AppError("Department not found", 404)
    return row


def list_departments(db: Session, academic_unit_id: int | None = None, is_active: bool | None = None) -> list[Department]:
    stmt = select(Department)
    if academic_unit_id is not None:
        stmt = stmt.where(Department.academic_unit_id == academic_unit_id)
    if is_active is not None:
        stmt = stmt.where(Department.is_active.is_(is_active))
    return list(db.scalars(stmt.order_by(Department.name, Department.id)).all())


def create_program(db: Session, department_id: int, name: str, code: str | None, degree_level: str | None, actor_id: int) -> Program:
    require_active(db, Department, department_id, "Department")
    level = _choice(
        degree_level,
        DEGREE_LEVELS,
        "Program level must be associate, undergraduate, master, doctoral, or certificate",
    )
    if level is None:
        raise AppError("Program level is required", 422)
    _reject_same_name(
        db,
        Program,
        name,
        "A program with this name already exists in that department",
        department_id=department_id,
    )
    row = Program(
        department_id=department_id,
        name=name.strip(),
        code=optional_short_code(code),
        degree_level=level,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    _flush(db, "Program code already exists")
    write_audit(db, actor_id, "program.created", "program", row.id, {"code": row.code, "department_id": department_id})
    db.commit()
    db.refresh(row)
    return row


def update_program(db: Session, program_id: int, changes: dict, actor_id: int) -> Program:
    row = db.get(Program, program_id)
    if row is None:
        raise AppError("Program not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
        department_id = changes.get("department_id", row.department_id)
        _reject_same_name(
            db,
            Program,
            changes["name"],
            "A program with this name already exists in that department",
            exclude_id=row.id,
            department_id=department_id,
        )
    if "department_id" in changes:
        if changes["department_id"] is None:
            raise AppError("A program belongs to a department", 422)
        require_active(db, Department, changes["department_id"], "Department")
    if "degree_level" in changes:
        changes["degree_level"] = _choice(
            changes["degree_level"],
            DEGREE_LEVELS,
            "Program level must be associate, undergraduate, master, doctoral, or certificate",
        )
    for key, value in changes.items():
        setattr(row, key, value)
    _touch(row)
    _flush(db, "Program code already exists")
    write_audit(db, actor_id, "program.updated", "program", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_program(db: Session, program_id: int, actor_id: int) -> Program:
    row = db.get(Program, program_id)
    if row is None:
        raise AppError("Program not found", 404)
    row.is_active = False
    _touch(row)
    write_audit(db, actor_id, "program.deactivated", "program", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def get_program(db: Session, program_id: int) -> Program:
    row = db.get(Program, program_id)
    if row is None:
        raise AppError("Program not found", 404)
    return row


def list_programs(db: Session, department_id: int | None = None, is_active: bool | None = None) -> list[Program]:
    stmt = select(Program)
    if department_id is not None:
        stmt = stmt.where(Program.department_id == department_id)
    if is_active is not None:
        stmt = stmt.where(Program.is_active.is_(is_active))
    return list(db.scalars(stmt.order_by(Program.name, Program.id)).all())


def create_year(db: Session, name: str, code: str | None, starts_on, ends_on, actor_id: int) -> AcademicYear:
    _dates(starts_on, ends_on)
    row = AcademicYear(
        name=name.strip(),
        code=optional_short_code(code),
        starts_on=starts_on,
        ends_on=ends_on,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    _flush(db, "Academic year code already exists")
    write_audit(db, actor_id, "academic_year.created", "academic_year", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def update_year(db: Session, year_id: int, changes: dict, actor_id: int) -> AcademicYear:
    row = db.get(AcademicYear, year_id)
    if row is None:
        raise AppError("Academic year not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
    starts_on = changes.get("starts_on", row.starts_on)
    ends_on = changes.get("ends_on", row.ends_on)
    _dates(starts_on, ends_on)
    for key, value in changes.items():
        setattr(row, key, value)
    _touch(row)
    _flush(db, "Academic year code already exists")
    write_audit(db, actor_id, "academic_year.updated", "academic_year", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_year(db: Session, year_id: int, actor_id: int) -> AcademicYear:
    row = db.get(AcademicYear, year_id)
    if row is None:
        raise AppError("Academic year not found", 404)
    row.is_active = False
    _touch(row)
    write_audit(db, actor_id, "academic_year.deactivated", "academic_year", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def get_year(db: Session, year_id: int) -> AcademicYear:
    row = db.get(AcademicYear, year_id)
    if row is None:
        raise AppError("Academic year not found", 404)
    return row


def list_years(db: Session, is_active: bool | None = None) -> list[AcademicYear]:
    stmt = select(AcademicYear)
    if is_active is not None:
        stmt = stmt.where(AcademicYear.is_active.is_(is_active))
    return list(db.scalars(stmt.order_by(AcademicYear.starts_on.desc(), AcademicYear.name)).all())


def create_semester(db: Session, academic_year_id: int, name: str, code: str | None, starts_on, ends_on, term: str | None, actor_id: int) -> Semester:
    require_active(db, AcademicYear, academic_year_id, "Academic year")
    _dates(starts_on, ends_on)
    chosen = _choice(term, TERMS, "Term must be fall, spring, or summer")
    if chosen is None:
        raise AppError("Term must be fall, spring, or summer", 422)
    row = Semester(
        academic_year_id=academic_year_id,
        name=name.strip(),
        code=optional_short_code(code),
        starts_on=starts_on,
        ends_on=ends_on,
        term=chosen,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    _flush(db, "Semester code already exists")
    write_audit(db, actor_id, "semester.created", "semester", row.id, {"code": row.code, "term": row.term})
    db.commit()
    db.refresh(row)
    return row


def update_semester(db: Session, semester_id: int, changes: dict, actor_id: int) -> Semester:
    row = db.get(Semester, semester_id)
    if row is None:
        raise AppError("Semester not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
    if "academic_year_id" in changes:
        if changes["academic_year_id"] is None:
            raise AppError("A semester belongs to an academic year", 422)
        require_active(db, AcademicYear, changes["academic_year_id"], "Academic year")
    if "term" in changes:
        changes["term"] = _choice(changes["term"], TERMS, "Term must be fall, spring, or summer")
    starts_on = changes.get("starts_on", row.starts_on)
    ends_on = changes.get("ends_on", row.ends_on)
    _dates(starts_on, ends_on)
    for key, value in changes.items():
        setattr(row, key, value)
    _touch(row)
    _flush(db, "Semester code already exists")
    write_audit(db, actor_id, "semester.updated", "semester", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_semester(db: Session, semester_id: int, actor_id: int) -> Semester:
    row = db.get(Semester, semester_id)
    if row is None:
        raise AppError("Semester not found", 404)
    row.is_active = False
    _touch(row)
    write_audit(db, actor_id, "semester.deactivated", "semester", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def get_semester(db: Session, semester_id: int) -> Semester:
    row = db.get(Semester, semester_id)
    if row is None:
        raise AppError("Semester not found", 404)
    return row


def list_semesters(db: Session, academic_year_id: int | None = None, is_active: bool | None = None) -> list[Semester]:
    stmt = select(Semester)
    if academic_year_id is not None:
        stmt = stmt.where(Semester.academic_year_id == academic_year_id)
    if is_active is not None:
        stmt = stmt.where(Semester.is_active.is_(is_active))
    return list(db.scalars(stmt.order_by(Semester.starts_on, Semester.name)).all())
