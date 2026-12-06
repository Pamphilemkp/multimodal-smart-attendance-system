from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models import User
from app.services import diagnostics

router = APIRouter()


@router.get("/system/diagnostics")
def system_diagnostics(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Administrator-only. Secrets, keys, and embeddings are never included."""
    return diagnostics.collect(db)
