from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.db.session import get_db
from app.models import User
from app.services import physical

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/physical/scans")
def physical_scans(
    source: str = Query("physical", pattern="^(physical|simulation|all)$"),
    device_id: str | None = None,
    known: str | None = Query(None, pattern="^(known|unknown)$"),
    on_date: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return physical.scan_log(db, source=source, device_id=device_id, known=known, on_date=on_date, page=page, page_size=page_size)


@router.get("/physical/summary")
def physical_summary(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return physical.summary(db)


@router.get("/physical/readiness")
def physical_readiness(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"devices": physical.readiness(db)}
