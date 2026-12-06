"""Students, classrooms, devices, RFID cards, and staff accounts."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.codes import optional_short_code
from app.core.errors import AppError
from app.core.security import generate_device_api_key, hash_device_key, hash_password
from app.core.timeutil import as_utc, format_local, utcnow
from app.core.uid import normalize_card_uid
from app.models import (
    AcademicUnit,
    Building,
    Classroom,
    Department,
    DeviceEvent,
    DeviceNode,
    Program,
    RFIDCard,
    RfidCardEvent,
    SchoolClass,
    Student,
    User,
)
from app.services.audit import write_audit
from app.services.listing import contains, paginate, sort_column
from app.services.runtime import get_runtime
from app.services.structure import require_active


def _student_membership(db: Session, department_id: int | None, program_id: int | None):
    department = require_active(db, Department, department_id, "Department") if department_id is not None else None
    program = require_active(db, Program, program_id, "Program") if program_id is not None else None
    if department is not None and program is not None and program.department_id != department.id:
        raise AppError("That program does not belong to the selected department", 422)
    if program is not None and department is None:
        department = db.get(Department, program.department_id)
    return department, program


def pack_student(db: Session, student: Student) -> dict:
    department = db.get(Department, student.department_id) if student.department_id else None
    program = db.get(Program, student.program_id) if student.program_id else None
    faculty = db.get(AcademicUnit, department.academic_unit_id) if department else None
    return {
        "id": student.id,
        "student_number": student.student_number,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "class_name": student.class_name,
        "department_id": student.department_id,
        "program_id": student.program_id,
        "department_name": department.name if department else None,
        "program_name": program.name if program else None,
        "faculty_name": faculty.name if faculty else None,
        "email": student.email,
        "is_active": student.is_active,
        "created_at": student.created_at,
        "updated_at": student.updated_at,
    }


def _email_taken(db: Session, email: str | None, exclude_id: int | None = None) -> bool:
    if not email:
        return False
    stmt = select(Student.id).where(func.lower(Student.email) == email.lower())
    if exclude_id is not None:
        stmt = stmt.where(Student.id != exclude_id)
    return db.scalar(stmt) is not None


def _number_taken(db: Session, number: str | None, exclude_id: int | None = None) -> bool:
    if not number:
        return False
    stmt = select(Student.id).where(func.upper(Student.student_number) == number.strip().upper())
    if exclude_id is not None:
        stmt = stmt.where(Student.id != exclude_id)
    return db.scalar(stmt) is not None


def _student_conflict(db: Session, exc: IntegrityError) -> AppError:
    text = str(getattr(exc, "orig", exc)).lower()
    if "email" in text:
        return AppError("A student with this email already exists", 409)
    return AppError("Student number already exists", 409)


def create_student(db: Session, data, actor_id: int) -> Student:
    department, program = _student_membership(db, data.department_id, data.program_id)
    if _email_taken(db, str(data.email).strip() if data.email else None):
        raise AppError("A student with this email already exists", 409)
    if _number_taken(db, data.student_number):
        raise AppError("Student number already exists", 409)
    legacy = (data.class_name or "").strip()
    if department is not None:
        legacy = department.name
    student = Student(
        student_number=data.student_number.strip(),
        first_name=data.first_name.strip(),
        last_name=data.last_name.strip(),
        class_name=legacy,
        department_id=department.id if department else None,
        program_id=program.id if program else None,
        email=str(data.email).strip().lower() if data.email else None,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(student)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _student_conflict(db, exc) from exc
    write_audit(db, actor_id, "student.created", "student", student.id, {"student_number": student.student_number})
    db.commit()
    db.refresh(student)
    return student


def update_student(db: Session, student_id: int, data, actor_id: int) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("student_number") and _number_taken(db, changes["student_number"], exclude_id=student.id):
        raise AppError("Student number already exists", 409)
    if "email" in changes:
        changes["email"] = str(changes["email"]).strip().lower() if changes["email"] else None
        if _email_taken(db, changes["email"], exclude_id=student.id):
            raise AppError("A student with this email already exists", 409)
    if "class_name" in changes and not changes["class_name"]:
        changes.pop("class_name")
    if "department_id" in changes or "program_id" in changes:
        department_id = changes["department_id"] if "department_id" in changes else student.department_id
        program_id = changes["program_id"] if "program_id" in changes else student.program_id
        department, program = _student_membership(db, department_id, program_id)
        changes["department_id"] = department.id if department else None
        changes["program_id"] = program.id if program else None
    for key, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(student, key, value)
    student.updated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _student_conflict(db, exc) from exc
    write_audit(db, actor_id, "student.updated", "student", student.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(student)
    return student


def deactivate_student(db: Session, student_id: int, actor_id: int) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    student.is_active = False
    student.updated_at = utcnow()
    write_audit(db, actor_id, "student.deactivated", "student", student.id, {"student_number": student.student_number})
    db.commit()
    db.refresh(student)
    return student


def list_students(db: Session, q: str | None, is_active: bool | None, class_name: str | None, sort: str, order: str, page: int, page_size: int):
    stmt = select(Student)
    if q:
        department_match = (
            select(Department.id)
            .where(Department.id == Student.department_id, contains(Department.name, q) | contains(Department.code, q))
            .exists()
        )
        program_match = (
            select(Program.id)
            .where(Program.id == Student.program_id, contains(Program.name, q) | contains(Program.code, q))
            .exists()
        )
        stmt = stmt.where(
            contains(Student.student_number, q)
            | contains(Student.first_name, q)
            | contains(Student.last_name, q)
            | contains(Student.class_name, q)
            | contains(Student.email, q)
            | department_match
            | program_match
        )
    if is_active is not None:
        stmt = stmt.where(Student.is_active.is_(is_active))
    if class_name:
        stmt = stmt.where(contains(Student.class_name, class_name))
    stmt = stmt.order_by(sort_column(Student, sort, order, {"student_number", "first_name", "last_name", "class_name", "created_at"}))
    return paginate(db, stmt, page, page_size)


def get_student(db: Session, student_id: int) -> Student:
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    return student


def student_detail(db: Session, student: Student) -> dict:
    from app.models import BiometricConsent, FaceTemplate

    card = db.scalar(select(RFIDCard).where(RFIDCard.student_id == student.id, RFIDCard.is_active.is_(True)))
    templates = db.scalars(select(FaceTemplate).where(FaceTemplate.student_id == student.id, FaceTemplate.is_active.is_(True))).all()
    consent = db.scalar(
        select(BiometricConsent).where(
            BiometricConsent.student_id == student.id,
            BiometricConsent.is_active.is_(True),
            BiometricConsent.purpose == "attendance_verification",
        )
    )
    payload = pack_student(db, student)
    payload.update(
        {
        "active_card_uid": card.card_uid if card else None,
        "face_enrolled": bool(templates) and consent is not None,
        "active_template_count": len(templates),
        "consent_active": consent is not None,
        }
    )
    return payload


def _require_building(db: Session, building_id: int | None) -> None:
    if building_id is None:
        return
    building = db.get(Building, building_id)
    if building is None or not building.is_active:
        raise AppError("Building not found", 404)


def _require_campus(db: Session, campus_id: int | None) -> None:
    if campus_id is None:
        return
    from app.models import Campus

    campus = db.get(Campus, campus_id)
    if campus is None or not campus.is_active:
        raise AppError("Campus not found", 404)


def _resolve_floor(db: Session, floor_id: int | None, building_id: int | None) -> int | None:
    """A room's floor must be an active floor of the room's building. Returns the building id to store."""
    if floor_id is None:
        return building_id
    from app.models import Floor

    floor = db.get(Floor, floor_id)
    if floor is None or not floor.is_active:
        raise AppError("Floor not found", 404)
    if building_id is not None and building_id != floor.building_id:
        raise AppError("That floor belongs to a different building", 409)
    return floor.building_id


def create_building(db: Session, data, actor_id: int) -> Building:
    _require_campus(db, data.campus_id)
    row = Building(
        campus_id=data.campus_id,
        name=data.name.strip(),
        code=optional_short_code(data.code),
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Building code already exists", 409) from exc
    write_audit(db, actor_id, "building.created", "building", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def update_building(db: Session, building_id: int, data, actor_id: int) -> Building:
    row = db.get(Building, building_id)
    if row is None:
        raise AppError("Building not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("campus_id") is not None:
        _require_campus(db, changes["campus_id"])
    if "is_active" in changes:
        from app.services.locations import set_building_active

        wanted = changes.pop("is_active")
        if wanted is not None and wanted != row.is_active:
            set_building_active(db, building_id, wanted, actor_id)
            row = db.get(Building, building_id)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
    for key, value in changes.items():
        setattr(row, key, value.strip() if isinstance(value, str) else value)
    row.updated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Building code already exists", 409) from exc
    write_audit(db, actor_id, "building.updated", "building", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_building(db: Session, building_id: int, actor_id: int) -> Building:
    row = db.get(Building, building_id)
    if row is None:
        raise AppError("Building not found", 404)
    from app.services.locations import set_building_active

    return set_building_active(db, building_id, False, actor_id)


def list_buildings(db: Session) -> list[Building]:
    return list(db.scalars(select(Building).order_by(Building.name, Building.id)).all())


def create_classroom(db: Session, data, actor_id: int) -> Classroom:
    _require_building(db, data.building_id)
    building_id = _resolve_floor(db, data.floor_id, data.building_id)
    room = Classroom(
        floor_id=data.floor_id,
        name=data.name.strip(),
        code=optional_short_code(data.code),
        location=(data.location or "").strip() or None,
        building_id=building_id,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(room)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Room code already exists", 409) from exc
    write_audit(db, actor_id, "classroom.created", "classroom", room.id, {"code": room.code})
    db.commit()
    db.refresh(room)
    return room


def update_classroom(db: Session, classroom_id: int, data, actor_id: int) -> Classroom:
    room = db.get(Classroom, classroom_id)
    if room is None:
        raise AppError("Room not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "location" in changes:
        changes["location"] = (changes["location"] or "").strip() or None
    if "is_active" in changes:
        from app.services.locations import set_room_active

        wanted = changes.pop("is_active")
        if wanted is not None and wanted != room.is_active:
            set_room_active(db, classroom_id, wanted, actor_id)
            room = db.get(Classroom, classroom_id)
    if "building_id" in changes:
        _require_building(db, changes["building_id"])
    if changes.get("floor_id") is not None:
        changes["building_id"] = _resolve_floor(db, changes["floor_id"], changes.get("building_id", room.building_id))
    elif changes.get("building_id") is not None and changes["building_id"] != room.building_id and "floor_id" not in changes:
        changes["floor_id"] = None  # moving to another building drops a floor of the old one
    for key, value in changes.items():
        setattr(room, key, value.strip() if isinstance(value, str) else value)
    room.updated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Room code already exists", 409) from exc
    write_audit(db, actor_id, "classroom.updated", "classroom", room.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(room)
    return room


def deactivate_classroom(db: Session, classroom_id: int, actor_id: int) -> Classroom:
    room = db.get(Classroom, classroom_id)
    if room is None:
        raise AppError("Room not found", 404)
    from app.services.locations import set_room_active

    return set_room_active(db, classroom_id, False, actor_id)


def list_classrooms(db: Session, q: str | None, is_active: bool | None, sort: str, order: str, page: int, page_size: int):
    stmt = select(Classroom)
    if q:
        stmt = stmt.where(contains(Classroom.name, q) | contains(Classroom.code, q) | contains(Classroom.location, q))
    if is_active is not None:
        stmt = stmt.where(Classroom.is_active.is_(is_active))
    stmt = stmt.order_by(sort_column(Classroom, sort, order, {"name", "code", "created_at"}))
    return paginate(db, stmt, page, page_size)


def get_classroom(db: Session, classroom_id: int) -> Classroom:
    room = db.get(Classroom, classroom_id)
    if room is None:
        raise AppError("Room not found", 404)
    return room


def _require_classroom(db: Session, classroom_id: int | None) -> None:
    if classroom_id is None:
        return
    room = db.get(Classroom, classroom_id)
    if room is None or not room.is_active:
        raise AppError("Room not found", 404)


def device_payload(db: Session, device: DeviceNode) -> dict:
    runtime = get_runtime(db)
    room = db.get(Classroom, device.classroom_id) if device.classroom_id else None
    from app.services.locations import location_path

    classes = []
    if device.classroom_id:
        classes = db.scalars(select(SchoolClass).where(SchoolClass.classroom_id == device.classroom_id)).all()
    chosen_class = classes[0] if len(classes) == 1 else (sorted(classes, key=lambda item: item.id)[0] if classes else None)
    seen = as_utc(device.last_seen_at)
    mode = (getattr(device, "device_mode", None) or "physical").strip().lower()
    if mode not in {"simulation", "physical"}:
        mode = "physical"
    recent = bool(device.is_active and seen and (utcnow() - seen).total_seconds() <= runtime.device_online_seconds)
    if mode == "simulation":
        link_state = "simulation"
        online = False
    elif not device.is_active:
        link_state = "inactive"
        online = False
    elif recent:
        link_state = "online"
        online = True
    else:
        link_state = "offline"
        online = False
    return {
        "id": device.id,
        "device_id": device.device_id,
        "name": device.name,
        "classroom_id": device.classroom_id,
        "classroom_code": room.code if room else None,
        "location_path": location_path(db, room),
        "classroom_name": room.name if room else None,
        "room_name": room.name if room else None,
        "school_class_id": chosen_class.id if chosen_class is not None else None,
        "school_class_code": chosen_class.code if chosen_class is not None else None,
        "school_class_name": chosen_class.name if chosen_class is not None else None,
        "device_type": device.device_type,
        "device_mode": mode,
        "link_state": link_state,
        "camera_capture_url": device.camera_capture_url,
        "last_seen_at": device.last_seen_at,
        "last_heartbeat_at": getattr(device, "last_heartbeat_at", None),
        "online": online,
        "is_active": device.is_active,
        "created_at": device.created_at,
    }


def _classroom_for_device(db: Session, classroom_id: int | None, school_class_id: int | None) -> int | None:
    """A chosen class owns the room link. The class room is created when it has none yet."""
    if school_class_id is not None:
        from app.services.academic import ensure_class_room

        return ensure_class_room(db, school_class_id)
    _require_classroom(db, classroom_id)
    return classroom_id


def create_device(db: Session, data, actor_id: int) -> tuple[dict, str]:
    classroom_id = _classroom_for_device(db, data.classroom_id, data.school_class_id)
    raw_key = generate_device_api_key()
    device = DeviceNode(
        device_id=data.device_id.strip(),
        name=data.name.strip(),
        classroom_id=classroom_id,
        device_type=data.device_type.strip(),
        device_mode=data.device_mode,
        camera_capture_url=data.camera_capture_url,
        api_key_hash=hash_device_key(raw_key),
        is_active=True,
        created_at=utcnow(),
    )
    db.add(device)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Device id already exists", 409) from exc
    write_audit(db, actor_id, "device.created", "device", device.id, {"device_id": device.device_id})
    db.commit()
    db.refresh(device)
    payload = device_payload(db, device)
    payload["api_key"] = raw_key
    return payload, raw_key


def update_device(db: Session, device_pk: int, data, actor_id: int) -> dict:
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    changes = data.model_dump(exclude_unset=True)
    clear = changes.pop("clear_classroom", False)
    if "school_class_id" in changes and changes["school_class_id"] is not None:
        device.classroom_id = _classroom_for_device(db, None, changes.pop("school_class_id"))
    else:
        changes.pop("school_class_id", None)
        if clear:
            device.classroom_id = None
        if "classroom_id" in changes and changes["classroom_id"] is not None:
            _require_classroom(db, changes["classroom_id"])
            device.classroom_id = changes["classroom_id"]
    for key in ("name", "device_type", "device_mode", "camera_capture_url", "is_active"):
        if key in changes:
            value = changes[key]
            setattr(device, key, value.strip() if isinstance(value, str) else value)
    write_audit(db, actor_id, "device.updated", "device", device.id, {"device_id": device.device_id})
    db.commit()
    db.refresh(device)
    return device_payload(db, device)


def deactivate_device(db: Session, device_pk: int, actor_id: int) -> dict:
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    device.is_active = False
    write_audit(db, actor_id, "device.deactivated", "device", device.id, {"device_id": device.device_id})
    db.commit()
    db.refresh(device)
    return device_payload(db, device)


def rotate_device_key(db: Session, device_pk: int, actor_id: int) -> dict:
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    raw_key = generate_device_api_key()
    device.api_key_hash = hash_device_key(raw_key)
    write_audit(db, actor_id, "device.key_rotated", "device", device.id, {"device_id": device.device_id})
    db.commit()
    db.refresh(device)
    payload = device_payload(db, device)
    payload["api_key"] = raw_key
    return payload


def list_devices(db: Session, q: str | None, is_active: bool | None, classroom_id: int | None, page: int, page_size: int):
    stmt = select(DeviceNode)
    if q:
        stmt = stmt.where(contains(DeviceNode.device_id, q) | contains(DeviceNode.name, q))
    if is_active is not None:
        stmt = stmt.where(DeviceNode.is_active.is_(is_active))
    if classroom_id is not None:
        stmt = stmt.where(DeviceNode.classroom_id == classroom_id)
    stmt = stmt.order_by(DeviceNode.created_at.desc())
    rows, total, page, page_size, pages = paginate(db, stmt, page, page_size)
    return [device_payload(db, row) for row in rows], total, page, page_size, pages


def get_device(db: Session, device_pk: int) -> dict:
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    return device_payload(db, device)


def _card_payload(db: Session, card: RFIDCard) -> dict:
    from app.services.face_service import has_enrolled_face

    student = db.get(Student, card.student_id)
    return {
        "id": card.id,
        "student_id": card.student_id,
        "student_number": student.student_number if student else None,
        "student_name": f"{student.first_name} {student.last_name}" if student else None,
        "card_uid": card.card_uid,
        "is_active": card.is_active,
        "assigned_at": card.assigned_at,
        "face_enrolled": has_enrolled_face(db, card.student_id) if student is not None else False,
    }


def assign_card(db: Session, student_id: int, card_uid: str, replace: bool, actor_id: int) -> dict:
    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    try:
        uid = normalize_card_uid(card_uid)
    except ValueError as exc:
        raise AppError(str(exc), 422) from exc
    existing = db.scalar(select(RFIDCard).where(RFIDCard.card_uid == uid))
    if existing is not None and existing.is_active and existing.student_id != student_id:
        raise AppError("Card UID is already assigned", 409)
    if existing is not None and existing.is_active and existing.student_id == student_id:
        raise AppError("Card is already assigned to this student", 409)
    active_cards = db.scalars(select(RFIDCard).where(RFIDCard.student_id == student_id, RFIDCard.is_active.is_(True))).all()
    other_active = [card for card in active_cards if existing is None or card.id != existing.id]
    if other_active and not replace:
        raise AppError("Student already has an active card", 409)
    if replace:
        for card in other_active:
            card.is_active = False
            _rfid_event(db, card, "replaced", actor_id, "Deactivated because a replacement card was assigned")
            write_audit(db, actor_id, "rfid.deactivated", "rfid_card", card.id, {"card_uid": card.card_uid, "reason": "replaced"})
    if existing is None:
        card = RFIDCard(student_id=student_id, card_uid=uid, is_active=True, assigned_at=utcnow())
        db.add(card)
        db.flush()
        _rfid_event(db, card, "assigned", actor_id, None)
    else:
        previous = existing.student_id
        card = existing
        card.student_id = student_id
        card.is_active = True
        card.assigned_at = utcnow()
        action = "reassigned" if previous != student_id else "assigned"
        _rfid_event(db, card, action, actor_id, None if previous == student_id else f"previous_student_id={previous}")
    write_audit(db, actor_id, "rfid.assigned", "rfid_card", card.id, {"card_uid": uid, "student_id": student_id})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Card UID is already assigned", 409) from exc
    db.refresh(card)
    return _card_payload(db, card)


def update_card(db: Session, card_id: int, data, actor_id: int) -> dict:
    card = db.get(RFIDCard, card_id)
    if card is None:
        raise AppError("RFID card not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if "card_uid" in changes and changes["card_uid"]:
        try:
            uid = normalize_card_uid(changes["card_uid"])
        except ValueError as exc:
            raise AppError(str(exc), 422) from exc
        if uid != card.card_uid:
            taken = db.scalar(select(RFIDCard).where(RFIDCard.card_uid == uid, RFIDCard.id != card.id))
            if taken is not None:
                raise AppError("Card UID is already assigned", 409)
            card.card_uid = uid
    if "student_id" in changes and changes["student_id"] is not None:
        student = db.get(Student, changes["student_id"])
        if student is None or not student.is_active:
            raise AppError("Student not found", 404)
        if changes["student_id"] != card.student_id:
            other = db.scalar(
                select(RFIDCard).where(
                    RFIDCard.student_id == changes["student_id"],
                    RFIDCard.is_active.is_(True),
                    RFIDCard.id != card.id,
                )
            )
            if other is not None and (changes.get("is_active", card.is_active)):
                raise AppError("Student already has an active card", 409)
            card.student_id = changes["student_id"]
            card.assigned_at = utcnow()
    if "is_active" in changes and changes["is_active"] is not None:
        card.is_active = changes["is_active"]
    action = "rfid.updated" if card.is_active else "rfid.deactivated"
    _rfid_event(db, card, "updated" if card.is_active else "deactivated", actor_id, None)
    write_audit(db, actor_id, action, "rfid_card", card.id, {"card_uid": card.card_uid, "student_id": card.student_id})
    db.commit()
    db.refresh(card)
    return _card_payload(db, card)


def deactivate_card(db: Session, card_id: int, actor_id: int) -> dict:
    card = db.get(RFIDCard, card_id)
    if card is None:
        raise AppError("RFID card not found", 404)
    card.is_active = False
    _rfid_event(db, card, "deactivated", actor_id, None)
    write_audit(db, actor_id, "rfid.deactivated", "rfid_card", card.id, {"card_uid": card.card_uid})
    db.commit()
    db.refresh(card)
    return _card_payload(db, card)


def list_cards(db: Session, q: str | None, student_id: int | None, is_active: bool | None, page: int, page_size: int):
    stmt = select(RFIDCard)
    if student_id is not None:
        stmt = stmt.where(RFIDCard.student_id == student_id)
    if is_active is not None:
        stmt = stmt.where(RFIDCard.is_active.is_(is_active))
    if q:
        try:
            uid = normalize_card_uid(q)
            stmt = stmt.where(RFIDCard.card_uid.contains(uid))
        except ValueError:
            stmt = stmt.where(contains(RFIDCard.card_uid, q))
    stmt = stmt.order_by(RFIDCard.assigned_at.desc())
    rows, total, page, page_size, pages = paginate(db, stmt, page, page_size)
    return [_card_payload(db, row) for row in rows], total, page, page_size, pages


def card_history(db: Session, card_id: int) -> list[RfidCardEvent]:
    card = db.get(RFIDCard, card_id)
    if card is None:
        raise AppError("RFID card not found", 404)
    return db.scalars(
        select(RfidCardEvent).where(RfidCardEvent.card_uid == card.card_uid).order_by(RfidCardEvent.created_at.desc())
    ).all()


def device_events(db: Session, device_pk: int, limit: int = 20) -> list[dict]:
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    runtime = get_runtime(db)
    rows = db.scalars(
        select(DeviceEvent).where(DeviceEvent.device_node_id == device.id).order_by(DeviceEvent.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": row.id,
            "event_id": row.event_id,
            "event_type": row.event_type,
            "processing_status": row.processing_status,
            "result_code": row.result_code,
            "created_at": row.created_at,
            "created_at_local": format_local(row.created_at, runtime.school_timezone),
        }
        for row in rows
    ]


def _rfid_event(db: Session, card: RFIDCard, action: str, actor_id: int, note: str | None) -> None:
    db.add(
        RfidCardEvent(
            card_id=card.id,
            card_uid=card.card_uid,
            student_id=card.student_id,
            action=action,
            note=note,
            actor_user_id=actor_id,
            created_at=utcnow(),
        )
    )


def create_user(db: Session, data, actor_id: int) -> User:
    user = User(
        full_name=data.full_name.strip(),
        email=str(data.email).lower(),
        password_hash=hash_password(data.password),
        role=data.role,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Email already exists", 409) from exc
    write_audit(db, actor_id, "user.created", "user", user.id, {"email": user.email, "role": user.role})
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, data, actor: User) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise AppError("User not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("is_active") is False:
        if user.id == actor.id:
            raise AppError("You cannot deactivate your own account", 409)
        if user.role == "administrator" and user.is_active and _active_admin_count(db) <= 1:
            raise AppError("The last administrator cannot be deactivated", 409)
    if "role" in changes and changes["role"] and user.role == "administrator" and changes["role"] != "administrator":
        if _active_admin_count(db) <= 1:
            raise AppError("The last administrator cannot change role", 409)
    for key, value in changes.items():
        setattr(user, key, value.strip() if isinstance(value, str) else value)
    user.updated_at = utcnow()
    write_audit(db, actor.id, "user.updated", "user", user.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(user)
    return user


def deactivate_user(db: Session, user_id: int, actor: User) -> User:
    class _Inactive:
        def model_dump(self, exclude_unset=True):
            return {"is_active": False}

    return update_user(db, user_id, _Inactive(), actor)


def list_users(db: Session, page: int, page_size: int):
    stmt = select(User).order_by(User.created_at.desc())
    return paginate(db, stmt, page, page_size)


def _active_admin_count(db: Session) -> int:
    return len(db.scalars(select(User).where(User.role == "administrator", User.is_active.is_(True))).all())
