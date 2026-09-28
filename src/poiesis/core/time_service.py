"""
Centralized TimeService and timezone management (TASK-033A).
Ensures all time calculations, relative phrases, and deadline comparisons
occur in the user's configured local timezone while persisted as UTC.
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional, Union
from zoneinfo import ZoneInfo

from poiesis.config import settings
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger

logger = get_logger("core.time_service")


class TimeService:
    """
    Centralized temporal engine.
    Ensures relative phrases ('today', 'tomorrow', 'Friday at 5 PM') are calculated
    in the user's local timezone, while stored timestamps remain in UTC.
    """

    def __init__(
        self,
        timezone_str: Optional[str] = None,
        db: Optional[Database] = None,
    ) -> None:
        self._default_tz_str = timezone_str or settings.USER_TIMEZONE
        self.db = db
        try:
            self._tz = ZoneInfo(self._default_tz_str)
        except Exception as exc:
            logger.warning("Invalid timezone string, falling back to UTC", tz=self._default_tz_str, error=str(exc))
            self._tz = ZoneInfo("UTC")

    @property
    def user_timezone(self) -> ZoneInfo:
        """Return the active user timezone."""
        return self._tz

    def set_timezone(self, tz_name: str) -> None:
        """Dynamically update user timezone."""
        try:
            self._tz = ZoneInfo(tz_name)
            self._default_tz_str = tz_name
            logger.info("Timezone updated", tz=tz_name)
        except Exception as exc:
            logger.error("Failed to set timezone", tz=tz_name, error=str(exc))
            raise ValueError(f"Invalid timezone: '{tz_name}'") from exc

    def now(self) -> datetime:
        """Current UTC datetime with explicit timezone info."""
        return datetime.now(timezone.utc)

    def local_now(self) -> datetime:
        """Current datetime in user's local timezone."""
        return datetime.now(self.user_timezone)

    def today(self) -> date:
        """Today's date in user's local timezone."""
        return self.local_now().date()

    def to_utc(self, dt: datetime) -> datetime:
        """Convert a local (or naive) datetime to UTC."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=self.user_timezone)
        return dt.astimezone(timezone.utc)

    def from_utc(self, dt: datetime) -> datetime:
        """Convert a UTC (or naive) datetime to the user's local timezone."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(self.user_timezone)

    def end_of_day_utc(self, target_date: date) -> datetime:
        """Return the UTC datetime corresponding to 23:59:59 at the end of the given date in local time."""
        local_eod = datetime.combine(target_date, time(23, 59, 59), tzinfo=self.user_timezone)
        return local_eod.astimezone(timezone.utc)

    def parse_user_time(
        self,
        text: str,
        reference: Optional[datetime] = None,
    ) -> Optional[datetime]:
        """
        Parse natural language temporal expressions into UTC datetime:
        - 'today', 'tonight' -> end of today in local timezone, converted to UTC
        - 'tomorrow' -> end of tomorrow in local timezone, converted to UTC
        - weekday names -> target day at 18:00 (6:00 PM) local timezone, converted to UTC
        """
        ref_local = self.from_utc(reference) if reference else self.local_now()
        clean = text.lower().strip()

        if clean in {"today", "tonight"}:
            return self.end_of_day_utc(ref_local.date())

        if clean in {"tomorrow"}:
            target_date = ref_local.date() + timedelta(days=1)
            return self.end_of_day_utc(target_date)

        weekdays = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }
        for day_name, day_idx in weekdays.items():
            if day_name in clean:
                days_ahead = (day_idx - ref_local.weekday()) % 7
                if days_ahead == 0:
                    days_ahead = 7
                target_date = ref_local.date() + timedelta(days=days_ahead)
                local_time = datetime.combine(target_date, time(18, 0, 0), tzinfo=self.user_timezone)
                return local_time.astimezone(timezone.utc)

        return None

    def get_temporal_context_prompt(self) -> str:
        """Generate human-readable temporal ground truth for LLM prompts."""
        l_now = self.local_now()
        day_name = l_now.strftime("%A")
        date_str = l_now.strftime("%B %d, %Y")
        time_str = l_now.strftime("%I:%M %p")
        tz_str = str(self.user_timezone)
        return (
            f"Current Temporal Context:\n"
            f"- Today: {day_name}, {date_str}\n"
            f"- Current Local Time: {time_str}\n"
            f"- Timezone: {tz_str}"
        )


_global_time_service: Optional[TimeService] = None


def get_time_service() -> TimeService:
    """Singleton getter for TimeService."""
    global _global_time_service
    if _global_time_service is None:
        _global_time_service = TimeService()
    return _global_time_service
