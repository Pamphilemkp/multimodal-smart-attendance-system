from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.devices.cameras import read_upload
from app.models import User
from app.schemas.dto import FaceEnrollOut, FaceStatusOut
from app.services import face_service
from app.services.runtime import get_runtime

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/students/{student_id}/face/status", response_model=FaceStatusOut)
def status(student_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return face_service.face_status(db, student_id)


@router.post("/students/{student_id}/face/enroll", response_model=FaceEnrollOut, status_code=201)
def enroll(
    student_id: int,
    image: UploadFile = File(...),
    consent_acknowledged: str = Form(...),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    runtime = get_runtime(db)
    data = read_upload(image, runtime.max_image_bytes)
    accepted = consent_acknowledged.strip().lower() in {"true", "yes", "1"}
    return face_service.enroll_face(db, student_id, data, image.filename, image.content_type, accepted, user.id)


@router.delete("/students/{student_id}/face", response_model=FaceStatusOut)
def delete_face(student_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return face_service.delete_enrollment(db, student_id, user.id)
