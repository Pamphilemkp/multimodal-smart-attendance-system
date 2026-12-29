from fastapi import APIRouter

from app.api.v1.routes import (
    academic,
    attendance,
    auth,
    classrooms,
    dashboard,
    dev,
    device_gateway,
    devices,
    face,
    health,
    locations,
    physical,
    rfid,
    settings,
    structure,
    students,
    system,
    users,
    verification,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(students.router, tags=["students"])
api_router.include_router(face.router, tags=["face"])
api_router.include_router(rfid.router, tags=["rfid"])
api_router.include_router(classrooms.router, tags=["classrooms"])
api_router.include_router(locations.router, tags=["locations"])
api_router.include_router(academic.router, tags=["academics"])
api_router.include_router(structure.router, tags=["structure"])
api_router.include_router(devices.router, tags=["devices"])
api_router.include_router(verification.router, tags=["verification"])
api_router.include_router(device_gateway.router, prefix="/device", tags=["device"])
api_router.include_router(attendance.router, tags=["attendance"])
api_router.include_router(physical.router, tags=["physical"])
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(users.router, tags=["users"])
api_router.include_router(system.router, tags=["system"])
api_router.include_router(dev.router, tags=["development"])
