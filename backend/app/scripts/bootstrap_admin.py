"""Create the first administrator. The password comes from the environment or a prompt."""

from __future__ import annotations

import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.core.timeutil import utcnow
from app.db.session import get_session_factory
from app.models import User


def main() -> int:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    full_name = os.environ.get("ADMIN_FULL_NAME", "").strip() or "School Administrator"
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not email:
        if not sys.stdin.isatty():
            print("ADMIN_EMAIL is required.", file=sys.stderr)
            return 1
        email = input("Admin email: ").strip().lower()
    if not password:
        if not sys.stdin.isatty():
            print("ADMIN_PASSWORD is required when there is no interactive prompt.", file=sys.stderr)
            return 1
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match.", file=sys.stderr)
            return 1
    if len(password) < 12:
        print("Password must be at least 12 characters.", file=sys.stderr)
        return 1
    if "@" not in email:
        print("Admin email is not valid.", file=sys.stderr)
        return 1
    db = get_session_factory()()
    try:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            print("An account with that email already exists. The password was not changed.")
            return 0
        db.add(
            User(
                full_name=full_name,
                email=email,
                password_hash=hash_password(password),
                role="administrator",
                is_active=True,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
        db.commit()
    finally:
        db.close()
    print(f"Administrator created for {email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
