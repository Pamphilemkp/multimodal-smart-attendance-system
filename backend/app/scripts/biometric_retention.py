"""Retention helper for biometric data. DRY RUN unless --apply is given.

    python -m app.scripts.biometric_retention --inactive-days 365            # list what would go
    python -m app.scripts.biometric_retention --inactive-days 365 --apply    # delete it

Rule implemented: a student who has been DEACTIVATED for at least N days has their face templates
deleted and their biometric consent marked revoked. Attendance history, the student row, RFID card
rows and audit history are NOT touched. The school must set N (and approve this rule) itself; no
default is assumed, which is why --inactive-days is required.

Output lists student numbers and counts only: never templates, photos or scores.
"""

from __future__ import annotations

import argparse
from datetime import timedelta

from sqlalchemy import delete, select

from app.core.result_codes import CONSENT_PURPOSE
from app.core.timeutil import utcnow
from app.db.session import get_session_factory
from app.models import BiometricConsent, FaceTemplate, Student
from app.services import profile_photo
from app.services.audit import write_audit


def run(inactive_days: int, apply: bool) -> list[tuple[str, int]]:
    cutoff = utcnow() - timedelta(days=inactive_days)
    session = get_session_factory()()
    found: list[tuple[str, int]] = []
    try:
        students = session.scalars(select(Student).where(Student.is_active.is_(False), Student.updated_at <= cutoff)).all()
        for student in students:
            templates = session.scalars(select(FaceTemplate.id).where(FaceTemplate.student_id == student.id)).all()
            consents = session.scalars(select(BiometricConsent).where(BiometricConsent.student_id == student.id, BiometricConsent.is_active.is_(True), BiometricConsent.purpose == CONSENT_PURPOSE)).all()
            if not templates and not consents:
                continue
            found.append((student.student_number, len(templates)))
            if apply:
                session.execute(delete(FaceTemplate).where(FaceTemplate.student_id == student.id))
                profile_photo.delete_photo(student.id)
                for consent in consents:
                    consent.is_active = False
                    consent.revoked_at = utcnow()
                write_audit(session, None, "face.retention_deleted", "student", student.id, {"templates_deleted": len(templates), "inactive_days": inactive_days})
        if apply:
            session.commit()
        return found
    finally:
        session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inactive-days", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.inactive_days < 0:
        raise SystemExit("--inactive-days must be zero or more")
    rows = run(args.inactive_days, args.apply)
    verb = "Deleted" if args.apply else "Would delete"
    for number, count in rows:
        print(f"{verb} {count} template(s) for student {number}")
    print(f"{len(rows)} student(s) affected." + ("" if args.apply else " Dry run: nothing was changed. Add --apply to delete."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
