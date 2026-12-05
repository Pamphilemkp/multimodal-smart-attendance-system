from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import RFIDIn, RFIDOut, RFIDPage, RFIDUpdate, RfidEventOut
from app.services import catalog, removal

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/rfid-cards", response_model=RFIDPage)
def list_cards(
    q: str | None = None,
    student_id: int | None = None,
    is_active: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = catalog.list_cards(db, q, student_id, is_active, page, page_size)
    return RFIDPage(items=rows, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/rfid-cards", response_model=RFIDOut, status_code=201)
def assign_card(body: RFIDIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.assign_card(db, body.student_id, body.card_uid, body.replace, user.id)


@router.patch("/rfid-cards/{card_id}", response_model=RFIDOut)
def update_card(card_id: int, body: RFIDUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.update_card(db, card_id, body, user.id)


@router.get("/rfid-cards/{card_id}/history", response_model=list[RfidEventOut])
def history(card_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.card_history(db, card_id)


@router.delete("/rfid-cards/{card_id}", status_code=204)
def delete_card(card_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_card(db, card_id, user.id)


@router.post("/rfid-cards/{card_id}/deactivate", response_model=RFIDOut)
def deactivate_card(card_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.deactivate_card(db, card_id, user.id)
