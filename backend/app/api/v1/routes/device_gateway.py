from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import DevicePrincipal, get_current_device
from app.core.rate_limit import enforce_device_limit
from app.db.session import get_db
from app.devices.cameras import read_upload
from app.schemas.dto import DeviceStatusOut, RfidScanIn
from app.services.runtime import get_runtime
from app.services.verification_service import capture_and_verify, get_device_status, process_scan, submit_image

router = APIRouter()


@router.post("/rfid/scans", response_model=DeviceStatusOut)
def rfid_scan(body: RfidScanIn, device: DevicePrincipal = Depends(get_current_device), db: Session = Depends(get_db)):
    if body.device_id != device.device_id:
        raise HTTPException(status_code=403, detail="device_id does not match the authenticated device")
    enforce_device_limit(device.id, "scan")
    return process_scan(db, device.id, body.event_id, body.card_uid)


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
