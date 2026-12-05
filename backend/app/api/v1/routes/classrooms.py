from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import BuildingIn, BuildingOut, BuildingUpdate, ClassroomIn, ClassroomOut, ClassroomPage, ClassroomUpdate
from app.services import catalog, removal

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/buildings", response_model=list[BuildingOut])
def list_buildings(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.list_buildings(db)


@router.post("/buildings", response_model=BuildingOut, status_code=201)
def create_building(body: BuildingIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.create_building(db, body, user.id)


@router.patch("/buildings/{building_id}", response_model=BuildingOut)
def update_building(building_id: int, body: BuildingUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.update_building(db, building_id, body, user.id)


@router.delete("/buildings/{building_id}", status_code=204)
def delete_building(building_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_building(db, building_id, user.id)


@router.post("/buildings/{building_id}/deactivate", response_model=BuildingOut)
def deactivate_building(building_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.deactivate_building(db, building_id, user.id)


@router.get("/classrooms", response_model=ClassroomPage)
def list_classrooms(
    q: str | None = None,
    is_active: bool | None = None,
    sort: str = "code",
    order: str = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total, page, page_size, pages = catalog.list_classrooms(db, q, is_active, sort, order, page, page_size)
    return ClassroomPage(items=rows, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/classrooms", response_model=ClassroomOut, status_code=201)
def create_classroom(body: ClassroomIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.create_classroom(db, body, user.id)


@router.get("/classrooms/{classroom_id}", response_model=ClassroomOut)
def get_classroom(classroom_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return catalog.get_classroom(db, classroom_id)


@router.patch("/classrooms/{classroom_id}", response_model=ClassroomOut)
def update_classroom(classroom_id: int, body: ClassroomUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.update_classroom(db, classroom_id, body, user.id)


@router.delete("/classrooms/{classroom_id}", status_code=204)
def delete_classroom(classroom_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    removal.remove_classroom(db, classroom_id, user.id)


@router.post("/classrooms/{classroom_id}/deactivate", response_model=ClassroomOut)
def deactivate_classroom(classroom_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return catalog.deactivate_classroom(db, classroom_id, user.id)
