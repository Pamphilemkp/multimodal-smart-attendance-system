from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import StudentDetail, StudentIn, StudentOut, StudentPage, StudentUpdate
from app.services import catalog, removal

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/students", response_model=StudentPage)
def list_students(
    q: str | None = None,
    is_active: bool | None = None,
    class_name: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = catalog.list_students(db, q, is_active, class_name, sort, order, page, page_size)
    return StudentPage(
        items=[catalog.pack_student(db, row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/students", response_model=StudentOut, status_code=201)
def create_student(body: StudentIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.pack_student(db, catalog.create_student(db, body, user.id))


@router.get("/students/{student_id}", response_model=StudentDetail)
def get_student(student_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    student = catalog.get_student(db, student_id)
    return catalog.student_detail(db, student)


@router.put("/students/{student_id}", response_model=StudentOut)
@router.patch("/students/{student_id}", response_model=StudentOut)
def update_student(student_id: int, body: StudentUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.pack_student(db, catalog.update_student(db, student_id, body, user.id))


@router.delete("/students/{student_id}", status_code=204)
def delete_student(student_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_student(db, student_id, user.id)


@router.post("/students/{student_id}/deactivate", response_model=StudentOut)
def deactivate_student(student_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.pack_student(db, catalog.deactivate_student(db, student_id, user.id))
