from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import (
    AcademicUnitIn,
    AcademicUnitOut,
    AcademicUnitUpdate,
    AcademicYearIn,
    AcademicYearOut,
    AcademicYearUpdate,
    DepartmentIn,
    DepartmentOut,
    DepartmentUpdate,
    ProgramIn,
    ProgramOut,
    ProgramUpdate,
    SemesterIn,
    SemesterOut,
    SemesterUpdate,
)
from app.services import removal, structure

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/academic-units", response_model=list[AcademicUnitOut])
def list_units(is_active: bool | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.list_units(db, is_active)


@router.post("/academic-units", response_model=AcademicUnitOut, status_code=201)
def create_unit(body: AcademicUnitIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.create_unit(db, body.name, body.code, body.unit_kind, user.id)


@router.get("/academic-units/{unit_id}", response_model=AcademicUnitOut)
def get_unit(unit_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.get_unit(db, unit_id)


@router.patch("/academic-units/{unit_id}", response_model=AcademicUnitOut)
def update_unit(unit_id: int, body: AcademicUnitUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.update_unit(db, unit_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/academic-units/{unit_id}", status_code=204)
def delete_unit(unit_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_unit(db, unit_id, user.id)


@router.post("/academic-units/{unit_id}/deactivate", response_model=AcademicUnitOut)
def deactivate_unit(unit_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.deactivate_unit(db, unit_id, user.id)


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    academic_unit_id: int | None = None,
    is_active: bool | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return structure.list_departments(db, academic_unit_id, is_active)


@router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.create_department(db, body.academic_unit_id, body.name, body.code, user.id)


@router.get("/departments/{department_id}", response_model=DepartmentOut)
def get_department(department_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.get_department(db, department_id)


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
def update_department(department_id: int, body: DepartmentUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.update_department(db, department_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/departments/{department_id}", status_code=204)
def delete_department(department_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_department(db, department_id, user.id)


@router.post("/departments/{department_id}/deactivate", response_model=DepartmentOut)
def deactivate_department(department_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.deactivate_department(db, department_id, user.id)


@router.get("/programs", response_model=list[ProgramOut])
def list_programs(
    department_id: int | None = None,
    is_active: bool | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return structure.list_programs(db, department_id, is_active)


@router.post("/programs", response_model=ProgramOut, status_code=201)
def create_program(body: ProgramIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.create_program(db, body.department_id, body.name, body.code, body.degree_level, user.id)


@router.get("/programs/{program_id}", response_model=ProgramOut)
def get_program(program_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.get_program(db, program_id)


@router.patch("/programs/{program_id}", response_model=ProgramOut)
def update_program(program_id: int, body: ProgramUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.update_program(db, program_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/programs/{program_id}", status_code=204)
def delete_program(program_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_program(db, program_id, user.id)


@router.post("/programs/{program_id}/deactivate", response_model=ProgramOut)
def deactivate_program(program_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.deactivate_program(db, program_id, user.id)


@router.get("/academic-years", response_model=list[AcademicYearOut])
def list_years(is_active: bool | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.list_years(db, is_active)


@router.post("/academic-years", response_model=AcademicYearOut, status_code=201)
def create_year(body: AcademicYearIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.create_year(db, body.name, body.code, body.starts_on, body.ends_on, user.id)


@router.get("/academic-years/{year_id}", response_model=AcademicYearOut)
def get_year(year_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.get_year(db, year_id)


@router.patch("/academic-years/{year_id}", response_model=AcademicYearOut)
def update_year(year_id: int, body: AcademicYearUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.update_year(db, year_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/academic-years/{year_id}", status_code=204)
def delete_year(year_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_year(db, year_id, user.id)


@router.post("/academic-years/{year_id}/deactivate", response_model=AcademicYearOut)
def deactivate_year(year_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.deactivate_year(db, year_id, user.id)


@router.get("/semesters", response_model=list[SemesterOut])
def list_semesters(
    academic_year_id: int | None = None,
    is_active: bool | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return structure.list_semesters(db, academic_year_id, is_active)


@router.post("/semesters", response_model=SemesterOut, status_code=201)
def create_semester(body: SemesterIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.create_semester(db, body.academic_year_id, body.name, body.code, body.starts_on, body.ends_on, body.term, user.id)


@router.get("/semesters/{semester_id}", response_model=SemesterOut)
def get_semester(semester_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return structure.get_semester(db, semester_id)


@router.patch("/semesters/{semester_id}", response_model=SemesterOut)
def update_semester(semester_id: int, body: SemesterUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.update_semester(db, semester_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/semesters/{semester_id}", status_code=204)
def delete_semester(semester_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_semester(db, semester_id, user.id)


@router.post("/semesters/{semester_id}/deactivate", response_model=SemesterOut)
def deactivate_semester(semester_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return structure.deactivate_semester(db, semester_id, user.id)
