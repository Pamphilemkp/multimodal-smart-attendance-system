from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import PageMeta, UserCreate, UserOut, UserUpdate
from app.services import catalog, removal
from pydantic import BaseModel

router = APIRouter(dependencies=[Depends(require_csrf)])


class UserPage(PageMeta):
    items: list[UserOut]


@router.get("/users", response_model=UserPage)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = catalog.list_users(db, page, page_size)
    return UserPage(items=rows, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.create_user(db, body, user.id)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.update_user(db, user_id, body, user)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_user(db, user_id, user)


@router.post("/users/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(user_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.deactivate_user(db, user_id, user)
