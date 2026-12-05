"""School-timezone helpers. The machine clock is UTC; reports use Asia/Nicosia by default."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def require_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {name}") from exc


def to_zone(moment: datetime, zone_name: str) -> datetime:
    return as_utc(moment).astimezone(require_zone(zone_name))


def local_date(moment: datetime, zone_name: str) -> date:
    return to_zone(moment, zone_name).date()


def period_key(moment: datetime, zone_name: str) -> str:
    """Daily attendance period in the school timezone.

    The key is the local calendar date. One attendance row is allowed per
    student, classroom, and this key. A later multi-period day can change the
    key format without a new table.
    """
    return local_date(moment, zone_name).isoformat()


def day_bounds(local_day: date, zone_name: str) -> tuple[datetime, datetime]:
    start = datetime.combine(local_day, time.min, tzinfo=require_zone(zone_name))
    end = start + timedelta(days=1)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def format_local(moment: datetime, zone_name: str) -> str:
    return to_zone(moment, zone_name).strftime("%Y-%m-%d %H:%M:%S")


def combine_local(day: date, clock: time, zone_name: str) -> datetime:
    """School-local wall time to timezone-aware UTC. DST comes from the IANA zone."""
    zone = require_zone(zone_name)
    local = datetime.combine(day, clock, tzinfo=zone)
    return local.astimezone(timezone.utc)


def weekday_name(day_index: int) -> str:
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    if day_index < 0 or day_index > 6:
        raise ValueError("day_of_week must be 0 (Monday) through 6 (Sunday)")
    return names[day_index]
