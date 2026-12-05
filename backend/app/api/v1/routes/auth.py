from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.config import get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import new_csrf_token
from app.db.session import get_db
from app.models import User
from app.schemas.dto import AuthUser, CsrfOut, LoginIn, LoginOut
from app.services.auth_service import authenticate, clear_auth_cookies, issue_session, revoke_refresh, rotate_refresh, set_auth_cookies

router = APIRouter(dependencies=[Depends(require_csrf)])


def _auth_user(user: User) -> AuthUser:
    settings = get_settings()
    return AuthUser(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        features={"dev_rfid_simulation": settings.simulation_enabled},
    )


@router.get("/csrf", response_model=CsrfOut)
def csrf(request: Request, response: Response):
    token = request.cookies.get("csrf_token") or new_csrf_token()
    if request.cookies.get("csrf_token") != token:
        settings = get_settings()
        response.set_cookie(
            "csrf_token",
            token,
            httponly=False,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            max_age=settings.refresh_token_days * 86400,
            path="/",
        )
    return CsrfOut(csrf_token=token)


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    host = request.client.host if request.client else "unknown"
    allowed, retry_after = login_rate_limiter.allow(host, settings.login_rate_limit_attempts, settings.login_rate_limit_window_seconds)
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many login attempts", headers={"Retry-After": str(retry_after)})
    user = authenticate(db, str(body.email), body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    access, refresh, csrf_token = issue_session(db, user)
    set_auth_cookies(response, access, refresh, csrf_token)
    return LoginOut(user=_auth_user(user), csrf_token=csrf_token)


@router.post("/refresh", response_model=LoginOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    rotated = rotate_refresh(db, request.cookies.get("refresh_token"))
    if rotated is None:
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Authentication required")
    user, access, refresh_token, csrf_token = rotated
    set_auth_cookies(response, access, refresh_token, csrf_token)
    return LoginOut(user=_auth_user(user), csrf_token=csrf_token)


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    revoke_refresh(db, request.cookies.get("refresh_token"), user.id)
    clear_auth_cookies(response)
    return {"status": "signed_out"}


@router.get("/me", response_model=AuthUser)
def me(user: User = Depends(get_current_user)):
    return _auth_user(user)
