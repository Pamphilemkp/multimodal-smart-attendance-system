from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token, hash_device_key, tokens_match
from app.core.timeutil import utcnow
from app.db.session import get_db
from app.models import DeviceNode, User

_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass
class DevicePrincipal:
    id: int
    device_id: str
    # True only for the development simulator: an administrator acting for a device whose mode is "simulation".
    simulated: bool = False
    actor_user_id: int | None = None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("access_token")
    payload = decode_access_token(token) if token else None
    if not payload or not str(payload.get("sub", "")).isdigit():
        raise HTTPException(status_code=401, detail="Authentication required")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "administrator":
        raise HTTPException(status_code=403, detail="Administrator permission is required")
    return user


def require_csrf(request: Request) -> None:
    if request.method not in _UNSAFE:
        return
    if request.url.path.startswith("/api/v1/device"):
        return
    cookie = request.cookies.get("csrf_token")
    header = request.headers.get("x-csrf-token")
    if not tokens_match(cookie, header):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def get_current_device(request: Request, db: Session = Depends(get_db)) -> DevicePrincipal:
    raw = request.headers.get("x-device-key", "")
    if not raw:
        simulated = _simulated_principal(request, db)
        if simulated is not None:
            return simulated
        raise HTTPException(status_code=401, detail="Device API key is required")
    matched = db.scalar(
        select(DeviceNode).where(DeviceNode.api_key_hash == hash_device_key(raw), DeviceNode.is_active.is_(True))
    )
    if matched is None:
        raise HTTPException(status_code=401, detail="Device authentication failed")
    matched.last_seen_at = utcnow()
    db.commit()
    return DevicePrincipal(id=matched.id, device_id=matched.device_id)


def _simulated_principal(request: Request, db: Session) -> DevicePrincipal | None:
    """Let the laptop simulator call the real device routes without a device key.

    This is available only when the simulator is enabled (never in production), only for
    a signed-in administrator with a valid CSRF token on unsafe methods, and only for an
    active device whose mode is "simulation". A physical device can never be impersonated.
    It does not move last_seen_at or last_heartbeat_at, so a simulation never looks like
    a connected terminal.
    """
    named = request.headers.get("x-simulated-device", "").strip()
    if not named:
        return None
    if not get_settings().simulation_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    user = get_current_user(request, db)
    if user.role != "administrator":
        raise HTTPException(status_code=403, detail="Administrator permission is required")
    if request.method in _UNSAFE:
        if not tokens_match(request.cookies.get("csrf_token"), request.headers.get("x-csrf-token")):
            raise HTTPException(status_code=403, detail="CSRF validation failed")
    device = db.scalar(select(DeviceNode).where(DeviceNode.device_id == named, DeviceNode.is_active.is_(True)))
    if device is None:
        raise HTTPException(status_code=401, detail="Device authentication failed")
    if (device.device_mode or "physical") != "simulation":
        raise HTTPException(status_code=403, detail="Only a device marked as simulation can be driven from the laptop")
    return DevicePrincipal(id=device.id, device_id=device.device_id, simulated=True, actor_user_id=user.id)
