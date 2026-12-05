from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import AuditPage, DashboardOut, FailurePage
from app.services import attendance_service, dashboard_service

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/dashboard/summary", response_model=DashboardOut)
def summary(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard_service.summary(db)


@router.get("/audit-logs", response_model=AuditPage)
def audit_logs(
    action: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total, page, page_size, pages = dashboard_service.list_audit(db, page, page_size, action)
    return AuditPage(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.get("/activity/failures", response_model=FailurePage)
def failures(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total, page, page_size, pages = attendance_service.failure_page(db, page, page_size)
    return FailurePage(items=items, total=total, page=page, page_size=page_size, pages=pages)
