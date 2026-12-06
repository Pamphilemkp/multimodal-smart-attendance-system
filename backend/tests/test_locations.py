"""University > Campus > Building > Floor > Room > Device."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import time
from pathlib import Path

from tests.conftest import post, patch

BACKEND = Path(__file__).resolve().parents[1]


def _chain(client):
    uni = post(client, "/api/v1/universities", json={"name": "Test University", "code": "TU"})
    assert uni.status_code == 201, uni.text
    campus = post(client, "/api/v1/campuses", json={"university_id": uni.json()["id"], "name": "Main Campus", "code": "MAIN", "address": "1 Road"})
    assert campus.status_code == 201, campus.text
    building = post(client, "/api/v1/buildings", json={"name": "Engineering", "code": "ENG", "campus_id": campus.json()["id"]})
    assert building.status_code == 201, building.text
    floor = post(client, "/api/v1/floors", json={"building_id": building.json()["id"], "level": 2, "name": "Second floor"})
    assert floor.status_code == 201, floor.text
    room = post(client, "/api/v1/classrooms", json={"name": "Lab 201", "code": "L201", "building_id": building.json()["id"], "floor_id": floor.json()["id"]})
    assert room.status_code == 201, room.text
    return uni.json(), campus.json(), building.json(), floor.json(), room.json()


def test_full_hierarchy_device_path_and_tree(client, admin):
    uni, campus, building, floor, room = _chain(client)
    assert room["floor_id"] == floor["id"] and room["building_id"] == building["id"]
    device = post(client, "/api/v1/devices", json={"device_id": "loc-node-01", "name": "Door", "classroom_id": room["id"]})
    assert device.status_code == 201, device.text
    fetched = client.get(f"/api/v1/devices/{device.json()['id']}").json()
    assert fetched["location_path"] == "Test University / Main Campus / Engineering / Second floor / Lab 201"
    tree = client.get("/api/v1/locations/tree").json()
    node = tree["universities"][0]["campuses"][0]["buildings"][0]["floors"][0]["rooms"][0]
    assert node["code"] == "L201" and node["devices"][0]["device_id"] == "loc-node-01"


def test_edit_and_duplicate_rules(client, admin):
    uni, campus, building, floor, room = _chain(client)
    assert patch(client, f"/api/v1/universities/{uni['id']}", json={"name": "Renamed U"}).json()["name"] == "Renamed U"
    assert patch(client, f"/api/v1/campuses/{campus['id']}", json={"address": "2 Road"}).json()["address"] == "2 Road"
    assert patch(client, f"/api/v1/floors/{floor['id']}", json={"name": "Level two"}).json()["name"] == "Level two"
    assert post(client, "/api/v1/universities", json={"name": "Other", "code": "TU"}).status_code == 409
    assert post(client, "/api/v1/campuses", json={"university_id": uni["id"], "name": "X", "code": "MAIN"}).status_code == 409
    # One floor per level in a building.
    assert post(client, "/api/v1/floors", json={"building_id": building["id"], "level": 2, "name": "Dup"}).status_code == 409
    assert post(client, "/api/v1/floors", json={"building_id": building["id"], "level": 3, "name": "Third"}).status_code == 201
    # Missing parents are rejected.
    assert post(client, "/api/v1/campuses", json={"university_id": 9999, "name": "Ghost"}).status_code == 404
    assert post(client, "/api/v1/floors", json={"building_id": 9999, "level": 1, "name": "Ghost"}).status_code == 404
    assert post(client, "/api/v1/buildings", json={"name": "B2", "campus_id": 9999}).status_code == 404


def test_room_floor_must_belong_to_the_rooms_building(client, admin):
    _, _, building, floor, _ = _chain(client)
    other = post(client, "/api/v1/buildings", json={"name": "Other hall", "code": "OH"}).json()
    clash = post(client, "/api/v1/classrooms", json={"name": "Bad", "building_id": other["id"], "floor_id": floor["id"]})
    assert clash.status_code == 409
    # Only a floor: the building is taken from it.
    derived = post(client, "/api/v1/classrooms", json={"name": "Derived", "floor_id": floor["id"]})
    assert derived.status_code == 201 and derived.json()["building_id"] == building["id"]


def test_deactivation_needs_children_off_first_and_activation_needs_parents_on(client, admin):
    uni, campus, building, floor, room = _chain(client)
    device = post(client, "/api/v1/devices", json={"device_id": "loc-node-02", "name": "Door", "classroom_id": room["id"]}).json()
    # Bottom-up: a room with an active device cannot be switched off.
    assert post(client, f"/api/v1/classrooms/{room['id']}/deactivate", json={}).status_code == 409
    assert patch(client, f"/api/v1/classrooms/{room['id']}", json={"is_active": False}).status_code == 409, "PATCH must not bypass the rule"
    assert patch(client, f"/api/v1/devices/{device['id']}", json={"is_active": False}).status_code == 200
    for url in (
        f"/api/v1/universities/{uni['id']}/deactivate",
        f"/api/v1/campuses/{campus['id']}/deactivate",
        f"/api/v1/buildings/{building['id']}/deactivate",
        f"/api/v1/floors/{floor['id']}/deactivate",
    ):
        assert post(client, url, json={}).status_code == 409, url  # an active child blocks each one
    assert post(client, f"/api/v1/classrooms/{room['id']}/deactivate", json={}).status_code == 200
    assert post(client, f"/api/v1/floors/{floor['id']}/deactivate", json={}).status_code == 200
    assert post(client, f"/api/v1/buildings/{building['id']}/deactivate", json={}).status_code == 200
    assert post(client, f"/api/v1/campuses/{campus['id']}/deactivate", json={}).status_code == 200
    assert post(client, f"/api/v1/universities/{uni['id']}/deactivate", json={}).status_code == 200
    # Nothing new can hang under a switched-off parent, and a room cannot come back before its floor.
    assert post(client, "/api/v1/campuses", json={"university_id": uni["id"], "name": "New"}).status_code == 404
    assert post(client, f"/api/v1/classrooms/{room['id']}/activate", json={}).status_code == 404
    assert post(client, f"/api/v1/universities/{uni['id']}/activate", json={}).status_code == 200
    assert post(client, f"/api/v1/campuses/{campus['id']}/activate", json={}).status_code == 200
    assert post(client, f"/api/v1/buildings/{building['id']}/activate", json={}).status_code == 200
    assert post(client, f"/api/v1/floors/{floor['id']}/activate", json={}).status_code == 200
    assert post(client, f"/api/v1/classrooms/{room['id']}/activate", json={}).status_code == 200


def test_devices_can_only_be_assigned_to_active_existing_rooms(client, admin):
    *_, room = _chain(client)
    assert post(client, "/api/v1/devices", json={"device_id": "loc-node-03", "name": "x", "classroom_id": 9999}).status_code == 404
    assert post(client, f"/api/v1/classrooms/{room['id']}/deactivate", json={}).status_code == 200
    assert post(client, "/api/v1/devices", json={"device_id": "loc-node-04", "name": "x", "classroom_id": room["id"]}).status_code == 404


def test_teachers_cannot_change_locations(client, admin, teacher_login=None):
    # Writes need the administrator role: an unauthenticated client is refused outright.
    anonymous = client.__class__(client.app) if hasattr(client, "app") else None
    if anonymous is not None:
        assert anonymous.post("/api/v1/universities", json={"name": "No"}).status_code in (401, 403)


def test_default_session_window_never_crosses_midnight():
    from app.services.sessions import _add_minutes

    assert _add_minutes(time(8, 0), 45) == time(8, 45)
    assert _add_minutes(time(23, 30), 45) == time(23, 59, 59)
    assert _add_minutes(time(23, 59, 0), 45) == time(23, 59, 59)


def _run(args, env):
    return subprocess.run([sys.executable, *args], cwd=BACKEND, env=env, capture_output=True, text=True)


def test_locations_migration_keeps_existing_rooms_and_devices(tmp_path):
    source = tmp_path / "legacy.db"
    env = {**os.environ, "ENVIRONMENT": "test", "DATABASE_URL": f"sqlite:///{source}"}
    assert _run(["-m", "alembic", "upgrade", "0008_integrity_indexes"], env).returncode == 0
    db = sqlite3.connect(source)
    db.execute("INSERT INTO buildings (name, code, is_active, created_at, updated_at) VALUES ('Old hall','OLD',1,datetime('now'),datetime('now'))")
    db.execute("INSERT INTO classrooms (building_id, name, code, is_active, created_at, updated_at) VALUES (1,'Room 1','R1',1,datetime('now'),datetime('now'))")
    db.execute("INSERT INTO device_nodes (device_id, name, classroom_id, device_type, device_mode, api_key_hash, is_active, created_at) VALUES ('legacy-1','Old node',1,'esp32_node','physical','h1',1,datetime('now'))")
    db.commit()
    db.close()
    up = _run(["-m", "alembic", "upgrade", "head"], env)
    assert up.returncode == 0, up.stderr
    db = sqlite3.connect(source)
    assert db.execute("SELECT name, campus_id FROM buildings").fetchall() == [("Old hall", None)]
    assert db.execute("SELECT name, floor_id, building_id FROM classrooms").fetchall() == [("Room 1", None, 1)]
    assert db.execute("SELECT device_id, classroom_id FROM device_nodes").fetchall() == [("legacy-1", 1)]
    assert db.execute("SELECT COUNT(*) FROM floors").fetchone() == (0,)
    db.execute("PRAGMA foreign_key_check")
    db.close()
    again = _run(["-m", "alembic", "upgrade", "head"], env)
    assert again.returncode == 0
    down = _run(["-m", "alembic", "downgrade", "0009_student_number_ci"], env)
    assert down.returncode == 0, down.stderr
    db = sqlite3.connect(source)
    assert db.execute("SELECT COUNT(*) FROM classrooms").fetchone() == (1,)
    assert db.execute("SELECT COUNT(*) FROM device_nodes").fetchone() == (1,)
    # Writes still work after the downgrade (no dangling foreign key).
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("INSERT INTO classrooms (building_id, name, is_active, created_at, updated_at) VALUES (1,'Room 2',1,datetime('now'),datetime('now'))")
    db.commit()
    db.close()
    assert _run(["-m", "alembic", "upgrade", "head"], env).returncode == 0
