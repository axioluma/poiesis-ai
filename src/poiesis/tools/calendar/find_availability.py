"""
Calendar availability finder tool for Organizer agent (TASK-033).
Scans for open gaps in the local calendar to schedule focused work or meetings.
"""
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.calendar.common import (
    TimeSlot,
    get_db,
    parse_datetime_or_relative,
)
from poiesis.tools.calendar.read_events import list_events

logger = get_logger("tools.calendar.find_availability")


async def find_free_slots(
    date: Optional[Union[str, datetime]] = None,
    duration_minutes: int = 60,
    count: int = 3,
    work_start_hour: int = 9,
    work_end_hour: int = 18,
    days_ahead: int = 7,
    db: Optional[Database] = None,
) -> List[TimeSlot]:
    """
    Search calendar for free, unbooked time slots of at least duration_minutes length.
    Searches during daylight hours (e.g. 9:00 AM to 6:00 PM).
    """
    now = datetime.now(timezone.utc)
    base_dt: datetime = parse_datetime_or_relative(date) if date else now
    if base_dt is None:
        base_dt = now

    free_slots: List[TimeSlot] = []

    # Iterate over consecutive days
    num_days = 1 if (date and "week" not in str(date).lower()) else days_ahead

    for d_offset in range(num_days):
        current_date = (base_dt + timedelta(days=d_offset)).date()

        day_start = datetime.combine(current_date, time(work_start_hour, 0), tzinfo=timezone.utc)
        day_end = datetime.combine(current_date, time(work_end_hour, 0), tzinfo=timezone.utc)

        # Skip if day_end is already in the past
        if day_end <= now:
            continue

        # Adjust start time if today and already past work_start_hour
        actual_start = max(day_start, now)
        # Round up actual_start to next 30-min boundary
        if actual_start.minute > 0:
            actual_start = actual_start + timedelta(minutes=(30 - (actual_start.minute % 30)))
            actual_start = actual_start.replace(second=0, microsecond=0)

        if actual_start >= day_end:
            continue

        # Fetch all events on this day
        events = await list_events(
            start=day_start.isoformat(),
            end=day_end.isoformat(),
            db=db,
        )

        # Build busy intervals
        busy_intervals = []
        for ev in events:
            b_start = max(ev.start_at, day_start)
            b_end = min(ev.end_at, day_end)
            if b_start < b_end:
                busy_intervals.append((b_start, b_end))

        # Sort busy intervals
        busy_intervals.sort(key=lambda x: x[0])

        # Merge overlapping busy intervals
        merged_busy = []
        for b_start, b_end in busy_intervals:
            if not merged_busy:
                merged_busy.append([b_start, b_end])
            else:
                last_start, last_end = merged_busy[-1]
                if b_start <= last_end:
                    merged_busy[-1][1] = max(last_end, b_end)
                else:
                    merged_busy.append([b_start, b_end])

        # Find free gaps
        curr_time = actual_start
        for b_start, b_end in merged_busy:
            if b_start > curr_time:
                gap_mins = int((b_start - curr_time).total_seconds() / 60)
                if gap_mins >= duration_minutes:
                    slot_end = curr_time + timedelta(minutes=duration_minutes)
                    free_slots.append(
                        TimeSlot(
                            start_at=curr_time,
                            end_at=slot_end,
                            duration_minutes=duration_minutes,
                        )
                    )
                    if len(free_slots) >= count:
                        return free_slots
            curr_time = max(curr_time, b_end)

        # Check gap between last busy interval and day_end
        if curr_time < day_end:
            gap_mins = int((day_end - curr_time).total_seconds() / 60)
            if gap_mins >= duration_minutes:
                slot_end = curr_time + timedelta(minutes=duration_minutes)
                free_slots.append(
                    TimeSlot(
                        start_at=curr_time,
                        end_at=slot_end,
                        duration_minutes=duration_minutes,
                    )
                )
                if len(free_slots) >= count:
                    return free_slots

    return free_slots


class FindAvailabilityTool(BaseTool):
    """Tier 1 tool for finding available calendar slots."""
    name: str = "find_availability"
    description: str = "Find free unbooked time slots in the calendar for focused work or meetings."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="find_availability",
        description="Find free unbooked time slots in the calendar for focused work or meetings.",
        parameters={
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Target date or timeframe (e.g. 'tomorrow', 'this week', '2026-09-28').",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Required slot duration in minutes (e.g. 60, 120). Default: 60.",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of available options to return (default: 3).",
                },
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        date: Optional[str] = None,
        duration_minutes: int = 60,
        count: int = 3,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            slots = await find_free_slots(
                date=date,
                duration_minutes=duration_minutes,
                count=count,
                db=self.db,
            )
            formatted = [s.format_slot() for s in slots]
            summary = "; ".join(formatted) if formatted else "No free slots found matching criteria."
            return ToolResult(
                status="success",
                data={
                    "slots": [s.model_dump(mode="json") for s in slots],
                    "count": len(slots),
                    "summary": summary,
                    "message": f"Found {len(slots)} available slots: {summary}",
                },
            )
        except Exception as exc:
            logger.error("Error finding calendar availability", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
