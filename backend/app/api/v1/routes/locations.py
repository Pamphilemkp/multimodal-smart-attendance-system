from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.db.session import get_db
from app.models import User
from app.schemas.dto import CampusIn, CampusOut, CampusUpdate, FloorIn, FloorOut, FloorUpdate, UniversityIn, UniversityOut, UniversityUpdate
from app.services import locations as svc

router = APIRouter(dependencies=[Depends(require_csrf)])


@router.get("/locations/tree")
def location_tree(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.tree(db)


@router.get("/universities", response_model=list[UniversityOut])
def list_universities(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_universities(db)


@router.post("/universities", response_model=UniversityOut, status_code=201)
def create_university(body: UniversityIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.create_university(db, body, user.id)


@router.patch("/universities/{row_id}", response_model=UniversityOut)
def update_university(row_id: int, body: UniversityUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.update_university(db, row_id, body, user.id)


@router.post("/universities/{row_id}/deactivate", response_model=UniversityOut)
def deactivate_university(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_university_active(db, row_id, False, user.id)


@router.post("/universities/{row_id}/activate", response_model=UniversityOut)
def activate_university(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_university_active(db, row_id, True, user.id)


@router.get("/campuses", response_model=list[CampusOut])
def list_campuses(university_id: int | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_campuses(db, university_id)


@router.post("/campuses", response_model=CampusOut, status_code=201)
def create_campus(body: CampusIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.create_campus(db, body, user.id)


@router.patch("/campuses/{row_id}", response_model=CampusOut)
def update_campus(row_id: int, body: CampusUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.update_campus(db, row_id, body, user.id)


@router.post("/campuses/{row_id}/deactivate", response_model=CampusOut)
def deactivate_campus(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_campus_active(db, row_id, False, user.id)


@router.post("/campuses/{row_id}/activate", response_model=CampusOut)
def activate_campus(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_campus_active(db, row_id, True, user.id)


@router.get("/floors", response_model=list[FloorOut])
def list_floors(building_id: int | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.list_floors(db, building_id)


@router.post("/floors", response_model=FloorOut, status_code=201)
def create_floor(body: FloorIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.create_floor(db, body, user.id)


@router.patch("/floors/{row_id}", response_model=FloorOut)
def update_floor(row_id: int, body: FloorUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.update_floor(db, row_id, body, user.id)


@router.post("/floors/{row_id}/deactivate", response_model=FloorOut)
def deactivate_floor(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_floor_active(db, row_id, False, user.id)


@router.post("/floors/{row_id}/activate", response_model=FloorOut)
def activate_floor(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.set_floor_active(db, row_id, True, user.id)


@router.post("/buildings/{row_id}/activate")
def activate_building(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from app.schemas.dto import BuildingOut

    return BuildingOut.model_validate(svc.set_building_active(db, row_id, True, user.id))


@router.post("/classrooms/{row_id}/activate")
def activate_room(row_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    from app.schemas.dto import ClassroomOut

    return ClassroomOut.model_validate(svc.set_room_active(db, row_id, True, user.id))
