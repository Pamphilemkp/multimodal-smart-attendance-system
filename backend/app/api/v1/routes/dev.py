from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_csrf
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models import DeviceNode, User
from app.schemas.dto import DeviceStatusOut, RfidScanIn
from app.services.verification_service import process_scan

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.post("/dev/rfid/simulate", response_model=DeviceStatusOut)
def simulate(body: RfidScanIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not get_settings().simulation_enabled:
        raise AppError("Development RFID simulation is disabled", 404)
    device = db.scalar(select(DeviceNode).where(DeviceNode.device_id == body.device_id, DeviceNode.is_active.is_(True)))
    if device is None:
        raise AppError("Device not found", 404)
    return process_scan(db, device.id, body.event_id, body.card_uid)
