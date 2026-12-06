"""University > Campus > Building > Floor > Room > Device.

Children can only be created under an ACTIVE parent. A parent cannot be deactivated while it
still has ACTIVE children, so a device can never end up in an active room whose floor, building,
campus or university is switched off. Existing buildings and rooms that predate the hierarchy
have no campus or floor and keep working.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.codes import optional_short_code
from app.core.errors import AppError
from app.core.timeutil import utcnow
from app.models import Building, Campus, Classroom, DeviceNode, Floor, University
from app.services.audit import write_audit


def _commit(db: Session, row, actor_id: int, action: str, entity: str, detail: dict, conflict: str):
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(conflict, 409) from exc
    write_audit(db, actor_id, action, entity, row.id, detail)
    db.commit()
    db.refresh(row)
    return row


def _active_parent(db: Session, model, row_id: int, label: str):
    parent = db.get(model, row_id)
    if parent is None or not parent.is_active:
        raise AppError(f"{label} not found", 404)
    return parent


# ---- universities -------------------------------------------------------------------------


def list_universities(db: Session):
    return list(db.scalars(select(University).order_by(University.name, University.id)))


def create_university(db: Session, data, actor_id: int):
    row = University(name=data.name, code=optional_short_code(data.code), is_active=True, created_at=utcnow(), updated_at=utcnow())
    db.add(row)
    return _commit(db, row, actor_id, "university.created", "university", {"code": row.code}, "University code already exists")


def update_university(db: Session, row_id: int, data, actor_id: int):
    row = db.get(University, row_id)
    if row is None:
        raise AppError("University not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "university.updated", "university", {"fields": ",".join(sorted(changes))}, "University code already exists")


def set_university_active(db: Session, row_id: int, active: bool, actor_id: int):
    row = db.get(University, row_id)
    if row is None:
        raise AppError("University not found", 404)
    if not active and db.scalar(select(Campus.id).where(Campus.university_id == row.id, Campus.is_active.is_(True))) is not None:
        raise AppError("Deactivate this university's active campuses first", 409)
    row.is_active = active
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "university.activated" if active else "university.deactivated", "university", {"code": row.code}, "conflict")


# ---- campuses -----------------------------------------------------------------------------


def list_campuses(db: Session, university_id: int | None = None):
    stmt = select(Campus).order_by(Campus.name, Campus.id)
    if university_id is not None:
        stmt = stmt.where(Campus.university_id == university_id)
    return list(db.scalars(stmt))


def create_campus(db: Session, data, actor_id: int):
    _active_parent(db, University, data.university_id, "University")
    row = Campus(university_id=data.university_id, name=data.name, code=optional_short_code(data.code), address=data.address, is_active=True, created_at=utcnow(), updated_at=utcnow())
    db.add(row)
    return _commit(db, row, actor_id, "campus.created", "campus", {"code": row.code}, "Campus code already exists")


def update_campus(db: Session, row_id: int, data, actor_id: int):
    row = db.get(Campus, row_id)
    if row is None:
        raise AppError("Campus not found", 404)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("university_id") is not None:
        _active_parent(db, University, changes["university_id"], "University")
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    for key, value in changes.items():
        if key == "university_id" and value is None:
            continue
        setattr(row, key, value)
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "campus.updated", "campus", {"fields": ",".join(sorted(changes))}, "Campus code already exists")


def set_campus_active(db: Session, row_id: int, active: bool, actor_id: int):
    row = db.get(Campus, row_id)
    if row is None:
        raise AppError("Campus not found", 404)
    if active:
        _active_parent(db, University, row.university_id, "University")
    elif db.scalar(select(Building.id).where(Building.campus_id == row.id, Building.is_active.is_(True))) is not None:
        raise AppError("Deactivate this campus's active buildings first", 409)
    row.is_active = active
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "campus.activated" if active else "campus.deactivated", "campus", {"code": row.code}, "conflict")


# ---- floors -------------------------------------------------------------------------------


def list_floors(db: Session, building_id: int | None = None):
    stmt = select(Floor).order_by(Floor.building_id, Floor.level)
    if building_id is not None:
        stmt = stmt.where(Floor.building_id == building_id)
    return list(db.scalars(stmt))


def create_floor(db: Session, data, actor_id: int):
    _active_parent(db, Building, data.building_id, "Building")
    row = Floor(building_id=data.building_id, level=data.level, name=data.name, is_active=True, created_at=utcnow(), updated_at=utcnow())
    db.add(row)
    return _commit(db, row, actor_id, "floor.created", "floor", {"level": row.level}, "That building already has a floor at this level")


def update_floor(db: Session, row_id: int, data, actor_id: int):
    row = db.get(Floor, row_id)
    if row is None:
        raise AppError("Floor not found", 404)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is not None:
            setattr(row, key, value)
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "floor.updated", "floor", {"fields": ",".join(sorted(changes))}, "That building already has a floor at this level")


def set_floor_active(db: Session, row_id: int, active: bool, actor_id: int):
    row = db.get(Floor, row_id)
    if row is None:
        raise AppError("Floor not found", 404)
    if active:
        _active_parent(db, Building, row.building_id, "Building")
    elif db.scalar(select(Classroom.id).where(Classroom.floor_id == row.id, Classroom.is_active.is_(True))) is not None:
        raise AppError("Deactivate this floor's active rooms first", 409)
    row.is_active = active
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "floor.activated" if active else "floor.deactivated", "floor", {"level": row.level}, "conflict")


def set_building_active(db: Session, row_id: int, active: bool, actor_id: int):
    """Activating needs an active campus (when linked); deactivating needs no active floors."""
    row = db.get(Building, row_id)
    if row is None:
        raise AppError("Building not found", 404)
    if active and row.campus_id is not None:
        _active_parent(db, Campus, row.campus_id, "Campus")
    if not active and db.scalar(select(Floor.id).where(Floor.building_id == row.id, Floor.is_active.is_(True))) is not None:
        raise AppError("Deactivate this building's active floors first", 409)
    row.is_active = active
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "building.activated" if active else "building.deactivated", "building", {"code": row.code}, "conflict")


def set_room_active(db: Session, row_id: int, active: bool, actor_id: int):
    row = db.get(Classroom, row_id)
    if row is None:
        raise AppError("Room not found", 404)
    if active:
        if row.floor_id is not None:
            _active_parent(db, Floor, row.floor_id, "Floor")
        if row.building_id is not None:
            _active_parent(db, Building, row.building_id, "Building")
    elif db.scalar(select(DeviceNode.id).where(DeviceNode.classroom_id == row.id, DeviceNode.is_active.is_(True))) is not None:
        raise AppError("This room still has an active device. Move or deactivate the device first.", 409)
    row.is_active = active
    row.updated_at = utcnow()
    return _commit(db, row, actor_id, "classroom.activated" if active else "classroom.deactivated", "classroom", {"code": row.code}, "conflict")


# ---- read models --------------------------------------------------------------------------


def location_path(db: Session, room: Classroom | None) -> str | None:
    """'University / Campus / Building / Floor / Room' for whatever links exist."""
    if room is None:
        return None
    parts: list[str] = []
    building = db.get(Building, room.building_id) if room.building_id else None
    campus = db.get(Campus, building.campus_id) if building and building.campus_id else None
    university = db.get(University, campus.university_id) if campus else None
    floor = db.get(Floor, room.floor_id) if room.floor_id else None
    for part in (university, campus, building, floor):
        if part is not None:
            parts.append(part.name)
    parts.append(room.name)
    return " / ".join(parts)


def tree(db: Session) -> dict:
    universities = list(db.scalars(select(University).order_by(University.name)))
    campuses = list(db.scalars(select(Campus).order_by(Campus.name)))
    buildings = list(db.scalars(select(Building).order_by(Building.name)))
    floors = list(db.scalars(select(Floor).order_by(Floor.level)))
    rooms = list(db.scalars(select(Classroom).order_by(Classroom.name)))
    devices = list(db.scalars(select(DeviceNode).order_by(DeviceNode.device_id)))

    def room_node(room):
        return {
            "id": room.id, "name": room.name, "code": room.code, "is_active": room.is_active,
            "devices": [{"id": d.id, "device_id": d.device_id, "name": d.name, "device_mode": d.device_mode, "is_active": d.is_active} for d in devices if d.classroom_id == room.id],
        }

    def building_node(building):
        building_floors = [f for f in floors if f.building_id == building.id]
        return {
            "id": building.id, "name": building.name, "code": building.code, "is_active": building.is_active,
            "floors": [
                {"id": f.id, "level": f.level, "name": f.name, "is_active": f.is_active,
                 "rooms": [room_node(r) for r in rooms if r.floor_id == f.id]}
                for f in building_floors
            ],
            "rooms_without_floor": [room_node(r) for r in rooms if r.building_id == building.id and r.floor_id is None],
        }

    linked_buildings = {b.id for b in buildings if b.campus_id}
    return {
        "universities": [
            {"id": u.id, "name": u.name, "code": u.code, "is_active": u.is_active,
             "campuses": [
                 {"id": c.id, "name": c.name, "code": c.code, "address": c.address, "is_active": c.is_active,
                  "buildings": [building_node(b) for b in buildings if b.campus_id == c.id]}
                 for c in campuses if c.university_id == u.id
             ]}
            for u in universities
        ],
        "unlinked_buildings": [building_node(b) for b in buildings if b.id not in linked_buildings],
        "unlinked_rooms": [room_node(r) for r in rooms if r.building_id is None],
    }
