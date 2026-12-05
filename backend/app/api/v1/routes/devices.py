from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import DeviceCreated, DeviceEventOut, DeviceIn, DeviceOut, DevicePage, DeviceUpdate
from app.services import catalog, removal

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/devices", response_model=DevicePage)
def list_devices(
    q: str | None = None,
    is_active: bool | None = None,
    classroom_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = catalog.list_devices(db, q, is_active, classroom_id, page, page_size)
    return DevicePage(items=rows, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/devices", response_model=DeviceCreated, status_code=201)
def create_device(body: DeviceIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    payload, _key = catalog.create_device(db, body, user.id)
    return payload


@router.get("/devices/{device_pk}", response_model=DeviceOut)
def get_device(device_pk: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.get_device(db, device_pk)


@router.patch("/devices/{device_pk}", response_model=DeviceOut)
def update_device(device_pk: int, body: DeviceUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.update_device(db, device_pk, body, user.id)


@router.delete("/devices/{device_pk}", status_code=204)
def delete_device(device_pk: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_device(db, device_pk, user.id)


@router.post("/devices/{device_pk}/deactivate", response_model=DeviceOut)
def deactivate_device(device_pk: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.deactivate_device(db, device_pk, user.id)


@router.get("/devices/{device_pk}/events", response_model=list[DeviceEventOut])
def device_events(device_pk: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.device_events(db, device_pk)


@router.post("/devices/{device_pk}/rotate-key", response_model=DeviceCreated)
def rotate_key(device_pk: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.rotate_device_key(db, device_pk, user.id)
