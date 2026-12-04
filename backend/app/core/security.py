"""Password hashing, browser tokens, device key hashes, and embedding encryption."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.timeutil import utcnow

_PRODUCTION_HASHER = PasswordHasher()
_TEST_HASHER = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


def _hasher() -> PasswordHasher:
    if get_settings().environment == "test":
        return _TEST_HASHER
    return _PRODUCTION_HASHER


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher().verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_device_api_key() -> str:
    return secrets.token_urlsafe(32)


def hash_device_key(raw_key: str) -> str:
    material = f"{get_settings().secret_key}:{raw_key}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def device_key_matches(raw_key: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_device_key(raw_key), stored_hash)


def create_access_token(user_id: int, role: str) -> str:
    settings = get_settings()
    expire = utcnow() + timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": str(user_id), "role": role, "type": "access", "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def tokens_match(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False
    return hmac.compare_digest(left, right)


def encrypt_embedding(embedding: bytes) -> str:
    fernet = Fernet(get_settings().face_embedding_key.encode("utf-8"))
    return fernet.encrypt(embedding).decode("utf-8")


def decrypt_embedding(token: str) -> bytes:
    fernet = Fernet(get_settings().face_embedding_key.encode("utf-8"))
    try:
        return fernet.decrypt(token.encode("utf-8"))
    except InvalidToken as exc:
        raise ValueError("Embedding could not be decrypted") from exc
