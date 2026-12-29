from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import DevicePrincipal, get_current_device
from app.core.rate_limit import enforce_device_limit
from app.db.session import get_db
from app.core.timeutil import utcnow
from app.devices.cameras import read_upload
from app.models import DeviceNode
from app.schemas.dto import DeviceStatusOut, HeartbeatIn, RfidScanIn
from app.services.physical import store_device_status
from app.services.runtime import get_runtime
from app.services.verification_service import capture_and_verify, get_device_status, process_scan, submit_image

router = APIRouter()


@router.post("/rfid/scans", response_model=DeviceStatusOut)
def rfid_scan(body: RfidScanIn, device: DevicePrincipal = Depends(get_current_device), db: Session = Depends(get_db)):
    if body.device_id != device.device_id:
        raise HTTPException(status_code=403, detail="device_id does not match the authenticated device")
    enforce_device_limit(device.id, "scan")
    if device.simulated:
        return process_scan(
            db, device.id, body.event_id, body.card_uid, source="development_simulation", actor_user_id=device.actor_user_id
        )
    return process_scan(db, device.id, body.event_id, body.card_uid)


@router.post("/heartbeat")
def heartbeat(
    body: HeartbeatIn | None = None,
    device: DevicePrincipal = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    """Physical terminals call this on a timer. It is the only call that moves last_heartbeat_at."""
    row = db.get(DeviceNode, device.id)
    now = utcnow()
    if not device.simulated and row is not None:
        row.last_heartbeat_at = now
        db.commit()
        if body is not None:
            store_device_status(db, row.device_id, body.model_dump(exclude_none=True))
    return {
        "status": "ok",
        "device_id": device.device_id,
        "server_time": now,
        "simulated": device.simulated,
        "recorded": not device.simulated,
    }


@router.get("/sessions/{session_id}", response_model=DeviceStatusOut)
def poll_session(session_id: int, device: DevicePrincipal = Depends(get_current_device), db: Session = Depends(get_db)):
    return get_device_status(db, session_id, device.id)


@router.post("/sessions/{session_id}/image", response_model=DeviceStatusOut)
def post_image(
    session_id: int,
    image: UploadFile = File(...),
    device: DevicePrincipal = Depends(get_current_device),
    db: Session = Depends(get_db),
):
    enforce_device_limit(device.id, "image")
    runtime = get_runtime(db)
    data = read_upload(image, runtime.max_image_bytes)
    return submit_image(db, session_id, data, image.filename, image.content_type, device.id)


@router.post("/sessions/{session_id}/capture", response_model=DeviceStatusOut)
async def capture(session_id: int, device: DevicePrincipal = Depends(get_current_device), db: Session = Depends(get_db)):
    enforce_device_limit(device.id, "image")
    return await capture_and_verify(db, session_id, device.id)
