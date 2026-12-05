from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.recognition.factory import get_recognition_adapter

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready", "database": False})
    recognition = get_recognition_adapter().status()
    return {
        "status": "ready",
        "database": True,
        "recognition_operational": recognition.operational,
        "recognition_message": recognition.message,
    }
