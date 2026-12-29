from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import (
    AssignmentIn,
    AttendanceSessionOut,
    CancelSessionIn,
    CourseIn,
    CourseOut,
    CourseUpdate,
    EnrollmentIn,
    EnrollmentTransferIn,
    EnrollmentOut,
    EnrollmentUpdate,
    OpenSessionIn,
    PageMeta,
    SchoolClassIn,
    SchoolClassOut,
    SchoolClassUpdate,
    StudentClassOut,
    StudentClassUpdate,
    TeacherClassOut,
    TeacherClassUpdate,
    TeacherCourseIn,
    TeacherCourseOut,
    TeacherCourseUpdate,
    TimetableIn,
    TimetableOut,
    TimetableUpdate,
)
from app.services import academic, removal, sessions
from app.services.runtime import get_runtime

router = APIRouter(dependencies=[Depends(require_csrf)])


class SchoolClassPage(PageMeta):
    items: list[SchoolClassOut]


class CoursePage(PageMeta):
    items: list[CourseOut]


@router.get("/school-classes", response_model=SchoolClassPage)
def list_classes(
    q: str | None = None,
    is_active: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = academic.list_school_classes(db, q, is_active, page, page_size)
    return SchoolClassPage(
        items=academic.pack_school_classes(db, rows),
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/school-classes", response_model=SchoolClassOut, status_code=201)
def create_class(body: SchoolClassIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = academic.create_school_class(
        db,
        body.name,
        body.code,
        user.id,
        body.program_id,
        body.room_name,
        body.device_id,
    )
    return academic.pack_school_classes(db, [row])[0]


@router.put("/school-classes/{class_id}", response_model=SchoolClassOut)
@router.patch("/school-classes/{class_id}", response_model=SchoolClassOut)
def update_class(class_id: int, body: SchoolClassUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = academic.update_school_class(db, class_id, body.model_dump(exclude_unset=True), user.id)
    return academic.pack_school_classes(db, [row])[0]


@router.delete("/school-classes/{class_id}", status_code=204)
def delete_class(class_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_school_class(db, class_id, user.id)


@router.post("/school-classes/{class_id}/deactivate", response_model=SchoolClassOut)
def deactivate_class(class_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = academic.deactivate_school_class(db, class_id, user.id)
    return academic.pack_school_classes(db, [row])[0]


@router.get("/student-class-assignments", response_model=list[StudentClassOut])
def list_memberships(
    school_class_id: int | None = None,
    student_id: int | None = None,
    active_only: bool = True,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic.list_student_classes(db, school_class_id, student_id, active_only)


@router.post("/school-classes/{class_id}/students", response_model=StudentClassOut, status_code=201)
def assign_student(class_id: int, body: AssignmentIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.student_id is None:
        from app.core.errors import AppError

        raise AppError("student_id is required", 422)
    return academic.assign_student_class(db, class_id, body.student_id, user.id)


@router.patch("/student-class-assignments/{assignment_id}", response_model=StudentClassOut)
def update_membership(assignment_id: int, body: StudentClassUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_student_class(db, assignment_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/student-class-assignments/{assignment_id}", status_code=204)
def delete_membership(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_membership(db, assignment_id, user.id)


@router.post("/student-class-assignments/{assignment_id}/deactivate", response_model=StudentClassOut)
def end_membership(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.end_student_class(db, assignment_id, user.id)


@router.get("/courses", response_model=CoursePage)
def list_courses(
    q: str | None = None,
    is_active: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = academic.list_courses(db, q, is_active, page, page_size)
    return CoursePage(items=rows, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(body: CourseIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.create_course(
        db,
        body.code,
        body.name,
        body.description,
        user.id,
        body.department_id,
        body.program_id,
        body.semester_id,
    )


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(course_id: int, body: CourseUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_course(db, course_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_course(db, course_id, user.id)


@router.post("/courses/{course_id}/deactivate", response_model=CourseOut)
def deactivate_course(course_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.deactivate_course(db, course_id, user.id)


@router.get("/enrollments", response_model=list[EnrollmentOut])
def list_enrollments(
    course_id: int | None = None,
    school_class_id: int | None = None,
    student_id: int | None = None,
    active_only: bool = True,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic.list_enrollments(db, course_id, school_class_id, student_id, active_only)


@router.post("/courses/{course_id}/enrollments", response_model=EnrollmentOut, status_code=201)
def enroll(course_id: int, body: EnrollmentIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.enroll_student(db, course_id, body.school_class_id, body.student_id, user.id)


@router.post("/enrollments/{enrollment_id}/transfer", response_model=EnrollmentOut)
def transfer_enrollment(enrollment_id: int, body: EnrollmentTransferIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.transfer_enrollment(db, enrollment_id, body.school_class_id, user.id)


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentOut)
def update_enrollment(enrollment_id: int, body: EnrollmentUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_enrollment(db, enrollment_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/enrollments/{enrollment_id}", status_code=204)
def delete_enrollment(enrollment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_enrollment(db, enrollment_id, user.id)


@router.post("/enrollments/{enrollment_id}/deactivate", response_model=EnrollmentOut)
def end_enrollment(enrollment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.end_enrollment(db, enrollment_id, user.id)


@router.get("/teacher-class-assignments", response_model=list[TeacherClassOut])
def list_teacher_classes(
    user_id: int | None = None,
    school_class_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "administrator":
        user_id = user.id
    return academic.list_teacher_classes(db, user_id, school_class_id)


@router.post("/teacher-class-assignments", response_model=TeacherClassOut, status_code=201)
def assign_teacher_class(body: AssignmentIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.user_id is None or body.school_class_id is None:
        from app.core.errors import AppError

        raise AppError("user_id and school_class_id are required", 422)
    return academic.assign_teacher_class(db, body.user_id, body.school_class_id, user.id)


@router.patch("/teacher-class-assignments/{assignment_id}", response_model=TeacherClassOut)
def update_teacher_class(assignment_id: int, body: TeacherClassUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_teacher_class(db, assignment_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/teacher-class-assignments/{assignment_id}", status_code=204)
def delete_teacher_class(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_teacher_class(db, assignment_id, user.id)


@router.post("/teacher-class-assignments/{assignment_id}/deactivate", response_model=TeacherClassOut)
def end_teacher_class(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.end_teacher_class(db, assignment_id, user.id)


@router.get("/teacher-course-assignments", response_model=list[TeacherCourseOut])
def list_teacher_courses(
    user_id: int | None = None,
    course_id: int | None = None,
    school_class_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "administrator":
        user_id = user.id
    return academic.list_teacher_courses(db, user_id, course_id, school_class_id)


@router.post("/teacher-course-assignments", response_model=TeacherCourseOut, status_code=201)
def assign_teacher_course(body: TeacherCourseIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.assign_teacher_course(db, body.user_id, body.course_id, body.school_class_id, user.id)


@router.patch("/teacher-course-assignments/{assignment_id}", response_model=TeacherCourseOut)
def update_teacher_course(assignment_id: int, body: TeacherCourseUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_teacher_course(db, assignment_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/teacher-course-assignments/{assignment_id}", status_code=204)
def delete_teacher_course(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_teacher_course(db, assignment_id, user.id)


@router.post("/teacher-course-assignments/{assignment_id}/deactivate", response_model=TeacherCourseOut)
def end_teacher_course(assignment_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.end_teacher_course(db, assignment_id, user.id)


@router.get("/timetable", response_model=list[TimetableOut])
def list_timetable(
    school_class_id: int | None = None,
    teacher_user_id: int | None = None,
    classroom_id: int | None = None,
    day_of_week: int | None = None,
    active_only: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "administrator" and teacher_user_id is None and school_class_id is None:
        teacher_user_id = user.id
    return academic.list_timetable(db, school_class_id, teacher_user_id, classroom_id, day_of_week, active_only)


@router.post("/timetable", response_model=TimetableOut, status_code=201)
def create_timetable(body: TimetableIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.create_timetable(db, body, user.id)


@router.patch("/timetable/{entry_id}", response_model=TimetableOut)
def update_timetable(entry_id: int, body: TimetableUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.update_timetable(db, entry_id, body.model_dump(exclude_unset=True), user.id)


@router.delete("/timetable/{entry_id}", status_code=204)
def delete_timetable(entry_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_timetable(db, entry_id, user.id)


@router.post("/timetable/{entry_id}/deactivate", response_model=TimetableOut)
def deactivate_timetable(entry_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return academic.deactivate_timetable(db, entry_id, user.id)


@router.get("/attendance-sessions", response_model=list[AttendanceSessionOut])
def list_sessions(
    status: str | None = None,
    on_date: date | None = None,
    school_class_id: int | None = None,
    course_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = sessions.list_sessions(db, user, status, on_date, school_class_id, course_id)
    return [sessions.pack_session(db, row) for row in rows]


@router.post("/attendance-sessions/open", response_model=AttendanceSessionOut)
def open_session(body: OpenSessionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row, _created = sessions.open_session(db, user, body)
    return sessions.pack_session(db, row)


@router.post("/attendance-sessions/{session_id}/close", response_model=AttendanceSessionOut)
def close_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sessions.pack_session(db, sessions.close_session(db, user, session_id))


@router.post("/attendance-sessions/{session_id}/reopen", response_model=AttendanceSessionOut)
def reopen_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sessions.pack_session(db, sessions.reopen_session(db, user, session_id))


@router.post("/attendance-sessions/{session_id}/cancel", response_model=AttendanceSessionOut)
def cancel_session(session_id: int, body: CancelSessionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sessions.pack_session(db, sessions.cancel_session(db, user, session_id, body.reason))


@router.get("/attendance-sessions/{session_id}", response_model=AttendanceSessionOut)
def get_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return sessions.pack_session(db, sessions.get_session(db, user, session_id))


@router.get("/attendance-sessions/{session_id}/activity")
def activity(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    payload = sessions.session_activity(db, user, session_id)
    zone = get_runtime(db).school_timezone
    from app.services.attendance_service import _one

    return {
        "session": sessions.pack_session(db, payload["session"]),
        "attendance": [_one(db, record) for record in payload["records"]],
        "verifications": [sessions.pack_check(db, item, zone) for item in payload["checks"]],
        "roster": payload["roster"],
    }


@router.get("/teaching/today")
def teaching_today(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    board = sessions.teaching_board(db, user)
    zone = board["timezone"]
    def pack_entry(entry):
        from app.models import Classroom, Course, SchoolClass

        course = db.get(Course, entry.course_id)
        school_class = db.get(SchoolClass, entry.school_class_id)
        room_id = school_class.classroom_id if school_class is not None and school_class.classroom_id is not None else entry.classroom_id
        room = db.get(Classroom, room_id)
        teacher = db.get(User, entry.teacher_user_id)
        return {
            "id": entry.id,
            "course_id": entry.course_id,
            "course_code": course.code if course else "",
            "course_name": course.name if course else "",
            "school_class_id": entry.school_class_id,
            "school_class_code": school_class.code if school_class else "",
            "school_class_name": school_class.name if school_class else "",
            "teacher_user_id": entry.teacher_user_id,
            "teacher_name": teacher.full_name if teacher else "",
            "classroom_id": room_id,
            "classroom_code": room.code if room else "",
            "classroom_name": room.name if room else "",
            "day_of_week": entry.day_of_week,
            "start_time": entry.start_time.strftime("%H:%M"),
            "end_time": entry.end_time.strftime("%H:%M"),
            "valid_from": entry.valid_from,
            "valid_until": entry.valid_until,
        }

    return {
        "timezone": zone,
        "school_today": board["school_today"],
        "weekday": board["weekday"],
        "open_sessions": [sessions.pack_session(db, row) for row in board["open_sessions"]],
        "week": [
            {"date": day["date"], "weekday": day["weekday"], "entries": [pack_entry(entry) for entry in day["entries"]]}
            for day in board["week"]
        ],
    }
