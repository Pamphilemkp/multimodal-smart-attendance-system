"""School timezone loading and daylight-saving transitions for Asia/Nicosia."""

from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.core.timeutil import combine_local, local_date, require_zone, to_zone


def test_asia_nicosia_zone_loads():
    zone = require_zone("Asia/Nicosia")
    assert str(zone) == "Asia/Nicosia"


def test_unknown_timezone_is_rejected():
    with pytest.raises(ValueError):
        require_zone("Mars/Olympus")


def test_spring_forward_2026_nicosia():
    # EU rule: 2026-03-29 01:00 UTC, clocks jump from 03:00 EET to 04:00 EEST.
    before = datetime(2026, 3, 29, 0, 30, tzinfo=timezone.utc)
    after = datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc)
    assert to_zone(before, "Asia/Nicosia").utcoffset() == timedelta(hours=2)
    assert to_zone(after, "Asia/Nicosia").utcoffset() == timedelta(hours=3)
    assert to_zone(before, "Asia/Nicosia").strftime("%H:%M") == "02:30"
    assert to_zone(after, "Asia/Nicosia").strftime("%H:%M") == "04:30"
    assert local_date(before, "Asia/Nicosia") == date(2026, 3, 29)
    assert local_date(after, "Asia/Nicosia") == date(2026, 3, 29)


def test_fall_back_2026_nicosia():
    # 2026-10-25 01:00 UTC, clocks return from 04:00 EEST to 03:00 EET.
    before = datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc)
    after = datetime(2026, 10, 25, 1, 30, tzinfo=timezone.utc)
    assert to_zone(before, "Asia/Nicosia").utcoffset() == timedelta(hours=3)
    assert to_zone(after, "Asia/Nicosia").utcoffset() == timedelta(hours=2)
    assert to_zone(before, "Asia/Nicosia").strftime("%H:%M") == "03:30"
    assert to_zone(after, "Asia/Nicosia").strftime("%H:%M") == "03:30"
    assert local_date(before, "Asia/Nicosia") == date(2026, 10, 25)
    # 18:00 UTC is still 21:00 the previous evening in Nicosia (EEST, UTC+3).
    assert local_date(datetime(2026, 10, 24, 18, 0, tzinfo=timezone.utc), "Asia/Nicosia") == date(2026, 10, 24)
    # 21:30 UTC has already crossed midnight in Nicosia.
    assert local_date(datetime(2026, 10, 24, 21, 30, tzinfo=timezone.utc), "Asia/Nicosia") == date(2026, 10, 25)


def test_combine_local_uses_zone_not_a_fixed_offset():
    winter = combine_local(date(2026, 1, 15), datetime.strptime("10:00", "%H:%M").time(), "Asia/Nicosia")
    summer = combine_local(date(2026, 7, 15), datetime.strptime("10:00", "%H:%M").time(), "Asia/Nicosia")
    assert winter.tzinfo == timezone.utc
    assert summer.tzinfo == timezone.utc
    assert winter.hour == 8
    assert summer.hour == 7


def test_settings_reject_unknown_timezone_and_bad_grace():
    from cryptography.fernet import Fernet

    from app.core.config import Settings

    common = dict(
        environment="test",
        secret_key="test-secret-key-value-0123456789abc",
        jwt_secret="test-jwt-secret-value-0123456789abc",
        face_embedding_key=Fernet.generate_key().decode(),
        database_url="sqlite://",
        cors_origins="http://localhost:3000",
        school_timezone="Asia/Nicosia",
    )
    bad_zone = dict(common)
    bad_zone["school_timezone"] = "Not/AZone"
    with pytest.raises(ValidationError):
        Settings(**bad_zone)
    with pytest.raises(ValidationError):
        Settings(**common, late_grace_minutes=999)
