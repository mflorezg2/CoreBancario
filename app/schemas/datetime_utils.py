from datetime import datetime, timezone

from zoneinfo import ZoneInfo

from app.core.config import get_settings

_settings = get_settings()
_local_tz = ZoneInfo(_settings.timezone)


def to_local_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_local_tz)


def to_local_datetime_required(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_local_tz)