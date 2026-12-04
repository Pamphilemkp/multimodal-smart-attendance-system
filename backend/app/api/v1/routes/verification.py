from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.db.session import get_db
from app.devices.cameras import read_upload
from app.models import User
from app.schemas.dto import DeviceStatusOut, VerificationOut
from app.services.runtime import get_runtime
from app.services.verification_service import capture_and_verify, get_device_status, staff_status, submit_image

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/verification/{session_id}", response_model=VerificationOut)
def get_session(session_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return staff_status(db, session_id)


@router.post("/verification/{session_id}/image", response_model=DeviceStatusOut)
def post_image(
    session_id: int,
    image: UploadFile = File(...),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    runtime = get_runtime(db)
    data = read_upload(image, runtime.max_image_bytes)
    return submit_image(db, session_id, data, image.filename, image.content_type)


@router.post("/verification/{session_id}/capture", response_model=DeviceStatusOut)
async def capture(session_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return await capture_and_verify(db, session_id)
