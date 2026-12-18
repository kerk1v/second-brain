from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.preferences.router import Preferences


def _parse_time(value: str) -> time:
    hour, minute = value.split(":", 1)
    return time(int(hour), int(minute))


def is_quiet_now(local_now: datetime, prefs: Preferences) -> bool:
    if not prefs.quiet_hours_enabled:
        return False
    start = _parse_time(prefs.quiet_hours_start)
    end = _parse_time(prefs.quiet_hours_end)
    if start == end:
        return False
    current = local_now.time()
    if start > end:
        return current >= start or current < end
    return start <= current < end


def next_delivery_time(now_utc: datetime, prefs: Preferences) -> datetime:
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=UTC)
    tz = ZoneInfo(prefs.timezone)
    local_now = now_utc.astimezone(tz)
    if not is_quiet_now(local_now, prefs):
        return now_utc.astimezone(UTC)
    end = _parse_time(prefs.quiet_hours_end)
    end_local = local_now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    if end_local <= local_now:
        end_local += timedelta(days=1)
    return end_local.astimezone(UTC)
