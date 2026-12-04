from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_token, new_csrf_token, new_refresh_token, verify_password
from app.core.timeutil import as_utc, utcnow
from app.models import RefreshToken, User
from app.services.audit import write_audit

_dummy_hash: str | None = None


def _dummy() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        from app.core.security import hash_password

        _dummy_hash = hash_password("dummy-password-value")
    return _dummy_hash


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        verify_password(password, _dummy())
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return user


def issue_session(db: Session, user: User) -> tuple[str, str, str]:
    from app.core.security import create_access_token

    access = create_access_token(user.id, user.role)
    refresh = new_refresh_token()
    csrf = new_csrf_token()
    settings = get_settings()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
            created_at=utcnow(),
        )
    )
    write_audit(db, user.id, "auth.login", "user", user.id, {"email": user.email})
    db.commit()
    return access, refresh, csrf


def rotate_refresh(db: Session, raw_token: str | None) -> tuple[User, str, str, str] | None:
    if not raw_token:
        return None
    from app.core.security import create_access_token

    token_hash = hash_token(raw_token)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is None:
        return None
    if row.revoked_at is not None:
        _revoke_all(db, row.user_id)
        db.commit()
        return None
    expires = as_utc(row.expires_at)
    if expires is None or expires <= utcnow():
        return None
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    row.revoked_at = utcnow()
    access = create_access_token(user.id, user.role)
    refresh = new_refresh_token()
    csrf = new_csrf_token()
    settings = get_settings()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
            created_at=utcnow(),
        )
    )
    db.commit()
    return user, access, refresh, csrf


def revoke_refresh(db: Session, raw_token: str | None, actor_id: int | None) -> None:
    if raw_token:
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        if row is not None and row.revoked_at is None:
            row.revoked_at = utcnow()
    if actor_id is not None:
        write_audit(db, actor_id, "auth.logout", "user", actor_id, None)
    db.commit()


def _revoke_all(db: Session, user_id: int) -> None:
    rows = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))).all()
    now = utcnow()
    for row in rows:
        row.revoked_at = now


def set_auth_cookies(response, access: str, refresh: str, csrf: str) -> None:
    settings = get_settings()
    response.set_cookie(
        "access_token",
        access,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_minutes * 60,
        path="/",
    )
    response.set_cookie(
        "refresh_token",
        refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_days * 86400,
        path="/api/v1/auth",
    )
    response.set_cookie(
        "csrf_token",
        csrf,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_days * 86400,
        path="/",
    )


def clear_auth_cookies(response) -> None:
    settings = get_settings()
    response.delete_cookie("access_token", path="/", secure=settings.cookie_secure, samesite=settings.cookie_samesite)
    response.delete_cookie("refresh_token", path="/api/v1/auth", secure=settings.cookie_secure, samesite=settings.cookie_samesite)
    response.delete_cookie("csrf_token", path="/", secure=settings.cookie_secure, samesite=settings.cookie_samesite)
