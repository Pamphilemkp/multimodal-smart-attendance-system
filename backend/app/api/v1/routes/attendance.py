from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import AttendanceCorrectionIn, AttendanceOut, AttendancePage, ManualAttendanceIn, TodaySummary
from app.services import attendance_service

router = APIRouter(dependencies=[Depends(require_csrf)])


def _filters(student_id, classroom_id, device_id, method, on_date, date_from, date_to, course_id, school_class_id, status, teacher_user_id, attendance_session_id, source=None):
    filters = {}
    if source:
        filters["source"] = source
    if student_id:
        filters["student_id"] = student_id
    if classroom_id:
        filters["classroom_id"] = classroom_id
    if device_id:
        filters["device_id"] = device_id
    if method:
        filters["method"] = method
    if on_date:
        filters["on_date"] = on_date
    if date_from:
        filters["date_from"] = date_from
    if date_to:
        filters["date_to"] = date_to
    if course_id:
        filters["course_id"] = course_id
    if school_class_id:
        filters["school_class_id"] = school_class_id
    if status:
        filters["status"] = status
    if teacher_user_id:
        filters["teacher_user_id"] = teacher_user_id
    if attendance_session_id:
        filters["attendance_session_id"] = attendance_session_id
    return filters


@router.get("/attendance", response_model=AttendancePage)
def list_attendance(
    student_id: int | None = None,
    classroom_id: int | None = None,
    device_id: str | None = None,
    method: str | None = None,
    on_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    course_id: int | None = None,
    school_class_id: int | None = None,
    status: str | None = None,
    teacher_user_id: int | None = None,
    attendance_session_id: int | None = None,
    source: str | None = Query(None, pattern="^(physical|simulation|manual)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = _filters(
        student_id, classroom_id, device_id, method, on_date, date_from, date_to, course_id, school_class_id, status, teacher_user_id, attendance_session_id, source
    )
    items, total, page, page_size, pages = attendance_service.list_attendance(db, filters, page, page_size)
    return AttendancePage(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.get("/attendance/summary/today", response_model=TodaySummary)
def today(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.today_summary(db)


@router.get("/attendance/reports/daily")
def daily(on_date: date, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.daily_report(db, on_date)


@router.get("/attendance/reports/classroom")
def by_classroom(classroom_id: int, on_date: date, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.classroom_report(db, classroom_id, on_date)


@router.get("/attendance/reports/students/{student_id}")
def student_history(
    student_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return attendance_service.student_history(db, student_id, page, page_size)


@router.get("/attendance/export")
def export_csv(
    student_id: int | None = None,
    classroom_id: int | None = None,
    device_id: str | None = None,
    method: str | None = None,
    on_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    course_id: int | None = None,
    school_class_id: int | None = None,
    status: str | None = None,
    teacher_user_id: int | None = None,
    attendance_session_id: int | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = _filters(
        student_id, classroom_id, device_id, method, on_date, date_from, date_to, course_id, school_class_id, status, teacher_user_id, attendance_session_id
    )
    body = attendance_service.export_csv(db, filters)
    return Response(
        content="\ufeff" + body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=attendance.csv"},
    )


@router.post("/attendance/manual", response_model=AttendanceOut, status_code=201)
def manual(body: ManualAttendanceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.manual_attendance(
        db, body.student_id, body.classroom_id, body.reason, body.attendance_date, user, body.attendance_session_id
    )


@router.patch("/attendance/{record_id}/correction", response_model=AttendanceOut)
def correct(record_id: int, body: AttendanceCorrectionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.correct_attendance(db, record_id, body.status, body.reason, user)


@router.get("/attendance/{record_id}", response_model=AttendanceOut)
def get_record(record_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return attendance_service.get_attendance(db, record_id)
