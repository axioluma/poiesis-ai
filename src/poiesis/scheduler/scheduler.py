"""
AsyncIOScheduler setup, SQLite job persistence, and missed job recovery (TASK-037, TASK-037A).
Provides reliable scheduling for:
- Reminders (one-time and recurring)
- Routines (RRULE-driven recurring habits)
- Deadline warnings (proactive alerts prior to task due dates)
- Meeting notifications (proactive alerts prior to calendar events)

All jobs survive application restarts via the `scheduler_jobs` SQLite table.
Offline gaps apply configurable missed-job policies (2-hour staleness window).
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Union
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger

from poiesis.config import settings
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SchedulerTriggered
from poiesis.core.time_service import TimeService, get_time_service
from poiesis.database.connection import Database
from poiesis.database.models import JobStatus, JobType, SchedulerJobModel
from poiesis.observability.logging import get_logger
from poiesis.scheduler.jobs import (
    JobExecutionResult,
    execute_deadline_job,
    execute_meeting_job,
    execute_reminder_job,
    execute_routine_job,
)
from poiesis.tools.routines.common import compute_next_run

logger = get_logger("scheduler")

_SCHEDULER_INSTANCE: Optional["PoiesisScheduler"] = None


def get_scheduler() -> Optional["PoiesisScheduler"]:
    """Retrieve the active global PoiesisScheduler singleton if initialized."""
    return _SCHEDULER_INSTANCE


def set_scheduler(scheduler: Optional["PoiesisScheduler"]) -> None:
    """Set the active global PoiesisScheduler singleton."""
    global _SCHEDULER_INSTANCE
    _SCHEDULER_INSTANCE = scheduler


class PoiesisScheduler:
    """
    Central scheduler orchestrating AsyncIOScheduler with persistent SQLite backing.
    Handles startup recovery, missed job staleness thresholds, and voice event dispatch.
    """

    def __init__(
        self,
        db: Optional[Database] = None,
        event_bus: Optional[EventBus] = None,
        time_service: Optional[TimeService] = None,
        notification_handler: Optional[Callable[[str], Coroutine[Any, Any, None]]] = None,
        staleness_threshold_hours: Optional[float] = None,
    ) -> None:
        self.db = db or Database(settings.SQLITE_PATH)
        self.event_bus = event_bus or EventBus()
        self.time_service = time_service or get_time_service()
        self.notification_handler = notification_handler
        self._custom_staleness_hours = staleness_threshold_hours

        self.scheduler: Optional[AsyncIOScheduler] = None
        self._is_running: bool = False
        self._lock = asyncio.Lock()
        set_scheduler(self)

    @property
    def is_running(self) -> bool:
        """Whether the scheduler runtime is currently active."""
        return self._is_running

    async def get_staleness_threshold_hours(self) -> float:
        """
        Retrieve the configurable staleness threshold in hours.
        Reads from `user_config` table if present, else falls back to instance or settings.
        """
        if self._custom_staleness_hours is not None:
            return float(self._custom_staleness_hours)

        try:
            async with self.db.transaction() as conn:
                cursor = await conn.execute(
                    "SELECT value FROM user_config WHERE key = 'staleness_threshold_hours';"
                )
                row = await cursor.fetchone()
                if row and row[0]:
                    return float(row[0])
        except Exception as exc:
            logger.debug("Failed reading staleness_threshold_hours from user_config", error=str(exc))

        return float(getattr(settings, "SCHEDULER_STALENESS_THRESHOLD_HOURS", 2.0))

    async def set_staleness_threshold_hours(self, hours: float) -> None:
        """Update and persist the staleness threshold in user_config."""
        self._custom_staleness_hours = hours
        async with self.db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO user_config (key, value, updated_at)
                VALUES ('staleness_threshold_hours', ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
                """,
                (str(hours),),
            )
        logger.info("Scheduler staleness threshold updated", hours=hours)

    async def start(self) -> None:
        """
        Start the AsyncIOScheduler runtime and execute startup job recovery (TASK-037A).
        """
        async with self._lock:
            if self._is_running:
                return

            if self.db._connection is None:
                await self.db.connect()

            self.scheduler = AsyncIOScheduler()
            self.scheduler.start()
            self._is_running = True
            logger.info("AsyncIOScheduler started")

            # Execute startup recovery and missed job policy
            recovery_summary = await self.recover_jobs()
            logger.info("Scheduler startup recovery completed", summary=recovery_summary)

    async def stop(self) -> None:
        """Gracefully shut down the scheduler."""
        async with self._lock:
            if not self._is_running:
                return

            if self.scheduler and self.scheduler.running:
                self.scheduler.shutdown(wait=False)
                self.scheduler = None

            self._is_running = False
            logger.info("AsyncIOScheduler stopped")

    def _normalize_trigger_utc(self, trigger_dt: Union[datetime, str]) -> datetime:
        """Ensure trigger datetime is timezone-aware UTC."""
        if isinstance(trigger_dt, str):
            dt = datetime.fromisoformat(trigger_dt)
        else:
            dt = trigger_dt

        if dt.tzinfo is None:
            # Assume user's local timezone if naive
            dt = dt.replace(tzinfo=self.time_service.user_timezone)
        return dt.astimezone(timezone.utc)

    async def schedule_reminder(
        self,
        reminder_id: str,
        remind_at: Union[datetime, str],
        is_recurring: bool = False,
        recurrence_rule: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> str:
        """
        Schedule a one-time or recurring reminder (TASK-034, TASK-037).
        Persists entry in `scheduler_jobs` and registers APScheduler DateTrigger.
        """
        trigger_utc = self._normalize_trigger_utc(remind_at)
        target_job_id = job_id or str(uuid4())

        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'reminder';",
                (reminder_id,),
            )
            existing = await cursor.fetchone()
            if existing:
                target_job_id = existing[0]
                await conn.execute(
                    """
                    UPDATE scheduler_jobs
                    SET trigger_at = ?, is_recurring = ?, status = 'active'
                    WHERE id = ?;
                    """,
                    (trigger_utc.isoformat(), 1 if is_recurring else 0, target_job_id),
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
                    VALUES (?, 'reminder', ?, ?, ?, 'active');
                    """,
                    (target_job_id, reminder_id, trigger_utc.isoformat(), 1 if is_recurring else 0),
                )

        if self._is_running and self.scheduler:
            self._register_apscheduler_job(
                job_id=target_job_id,
                job_type="reminder",
                entity_id=reminder_id,
                trigger_utc=trigger_utc,
            )

        logger.info(
            "Scheduled reminder job",
            job_id=target_job_id,
            reminder_id=reminder_id,
            trigger_at=trigger_utc.isoformat(),
        )
        return target_job_id

    async def schedule_routine(
        self,
        routine_id: str,
        rrule: str,
        job_id: Optional[str] = None,
    ) -> str:
        """
        Schedule next occurrence for a routine (TASK-032, TASK-037).
        Computes next occurrence from recurrence rule, persists, and registers.
        """
        next_run_utc = compute_next_run(rrule)
        target_job_id = job_id or str(uuid4())

        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'routine';",
                (routine_id,),
            )
            existing = await cursor.fetchone()
            if existing:
                target_job_id = existing[0]
                await conn.execute(
                    """
                    UPDATE scheduler_jobs
                    SET trigger_at = ?, is_recurring = 1, status = 'active'
                    WHERE id = ?;
                    """,
                    (next_run_utc.isoformat(), target_job_id),
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
                    VALUES (?, 'routine', ?, ?, 1, 'active');
                    """,
                    (target_job_id, routine_id, next_run_utc.isoformat()),
                )

        if self._is_running and self.scheduler:
            self._register_apscheduler_job(
                job_id=target_job_id,
                job_type="routine",
                entity_id=routine_id,
                trigger_utc=next_run_utc,
            )

        logger.info(
            "Scheduled routine job",
            job_id=target_job_id,
            routine_id=routine_id,
            trigger_at=next_run_utc.isoformat(),
        )
        return target_job_id

    async def schedule_deadline_check(
        self,
        task_id: str,
        due_at: Union[datetime, str],
        job_id: Optional[str] = None,
    ) -> str:
        """
        Schedule a deadline warning job 24 hours prior to task due date (TASK-038).
        If due_at is less than 24 hours away, schedules for immediate warning.
        """
        due_utc = self._normalize_trigger_utc(due_at)
        now_utc = self.time_service.now()

        # Fire 24 hours before due date, or halfway if sooner
        target_trigger = due_utc - timedelta(hours=24)
        if target_trigger <= now_utc:
            # If already within 24 hours, fire in 2 seconds (or immediately)
            target_trigger = now_utc + timedelta(seconds=2)

        target_job_id = job_id or str(uuid4())

        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'deadline';",
                (task_id,),
            )
            existing = await cursor.fetchone()
            if existing:
                target_job_id = existing[0]
                await conn.execute(
                    """
                    UPDATE scheduler_jobs
                    SET trigger_at = ?, is_recurring = 0, status = 'active'
                    WHERE id = ?;
                    """,
                    (target_trigger.isoformat(), target_job_id),
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
                    VALUES (?, 'deadline', ?, ?, 0, 'active');
                    """,
                    (target_job_id, task_id, target_trigger.isoformat()),
                )

        if self._is_running and self.scheduler:
            self._register_apscheduler_job(
                job_id=target_job_id,
                job_type="deadline",
                entity_id=task_id,
                trigger_utc=target_trigger,
            )

        logger.info(
            "Scheduled deadline warning job",
            job_id=target_job_id,
            task_id=task_id,
            trigger_at=target_trigger.isoformat(),
        )
        return target_job_id

    async def schedule_meeting_notification(
        self,
        event_id: str,
        start_at: Union[datetime, str],
        minutes_before: int = 10,
        job_id: Optional[str] = None,
    ) -> str:
        """
        Schedule a proactive calendar meeting alert 10 minutes prior to event start (TASK-038).
        """
        start_utc = self._normalize_trigger_utc(start_at)
        trigger_utc = start_utc - timedelta(minutes=minutes_before)
        target_job_id = job_id or str(uuid4())

        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'meeting_notification';",
                (event_id,),
            )
            existing = await cursor.fetchone()
            if existing:
                target_job_id = existing[0]
                await conn.execute(
                    """
                    UPDATE scheduler_jobs
                    SET trigger_at = ?, is_recurring = 0, status = 'active'
                    WHERE id = ?;
                    """,
                    (trigger_utc.isoformat(), target_job_id),
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
                    VALUES (?, 'meeting_notification', ?, ?, 0, 'active');
                    """,
                    (target_job_id, event_id, trigger_utc.isoformat()),
                )

        if self._is_running and self.scheduler:
            self._register_apscheduler_job(
                job_id=target_job_id,
                job_type="meeting_notification",
                entity_id=event_id,
                trigger_utc=trigger_utc,
            )

        logger.info(
            "Scheduled meeting alert job",
            job_id=target_job_id,
            event_id=event_id,
            trigger_at=trigger_utc.isoformat(),
        )
        return target_job_id

    def _register_apscheduler_job(
        self,
        job_id: str,
        job_type: str,
        entity_id: str,
        trigger_utc: datetime,
    ) -> None:
        """Register or replace a job in the active AsyncIOScheduler."""
        if not self.scheduler:
            return

        try:
            self.scheduler.remove_job(job_id)
        except Exception:
            pass

        self.scheduler.add_job(
            func=self._dispatch_job,
            trigger=DateTrigger(run_date=trigger_utc, timezone=timezone.utc),
            id=job_id,
            args=[job_id, job_type, entity_id],
            replace_existing=True,
            misfire_grace_time=3600,
        )

    async def cancel_job(self, job_id: str) -> bool:
        """
        Cancel a scheduled job by its job ID. Removes from APScheduler and marks cancelled in DB.
        """
        removed = False
        if self.scheduler:
            try:
                self.scheduler.remove_job(job_id)
                removed = True
            except Exception:
                pass

        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE scheduler_jobs SET status = 'cancelled' WHERE id = ?;",
                (job_id,),
            )
            db_affected = cursor.rowcount > 0

        logger.info("Cancelled job", job_id=job_id, removed_active=removed, db_affected=db_affected)
        return removed or db_affected

    async def cancel_by_entity(self, entity_id: str, job_type: Optional[str] = None) -> int:
        """
        Cancel all scheduled jobs associated with an entity ID (e.g. when reminder is deleted).
        """
        cancelled_count = 0
        async with self.db.transaction() as conn:
            if job_type:
                cursor = await conn.execute(
                    "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = ? AND status = 'active';",
                    (entity_id, job_type),
                )
            else:
                cursor = await conn.execute(
                    "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND status = 'active';",
                    (entity_id,),
                )
            rows = await cursor.fetchall()
            for r in rows:
                jid = r[0]
                if self.scheduler:
                    try:
                        self.scheduler.remove_job(jid)
                    except Exception:
                        pass
                await conn.execute("UPDATE scheduler_jobs SET status = 'cancelled' WHERE id = ?;", (jid,))
                cancelled_count += 1

        logger.info("Cancelled jobs by entity", entity_id=entity_id, count=cancelled_count)
        return cancelled_count

    async def reschedule_job(self, job_id: str, new_trigger: Union[datetime, str]) -> bool:
        """
        Reschedule a job to a new trigger datetime.
        """
        trigger_utc = self._normalize_trigger_utc(new_trigger)
        async with self.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT job_type, entity_id FROM scheduler_jobs WHERE id = ?;",
                (job_id,),
            )
            row = await cursor.fetchone()
            if not row:
                return False

            job_type, entity_id = row[0], row[1]
            await conn.execute(
                "UPDATE scheduler_jobs SET trigger_at = ?, status = 'active' WHERE id = ?;",
                (trigger_utc.isoformat(), job_id),
            )

        if self._is_running and self.scheduler:
            self._register_apscheduler_job(
                job_id=job_id,
                job_type=job_type,
                entity_id=entity_id,
                trigger_utc=trigger_utc,
            )

        logger.info("Rescheduled job", job_id=job_id, new_trigger=trigger_utc.isoformat())
        return True

    async def get_job(self, job_id: str) -> Optional[SchedulerJobModel]:
        """Fetch job model by job ID."""
        async with self.db.transaction() as conn:
            cursor = await conn.execute("SELECT * FROM scheduler_jobs WHERE id = ?;", (job_id,))
            row = await cursor.fetchone()
            if row:
                return SchedulerJobModel.from_row(dict(row))
        return None

    async def list_jobs(self, status: Optional[str] = "active") -> List[SchedulerJobModel]:
        """List jobs matching optional status filter."""
        async with self.db.transaction() as conn:
            if status:
                cursor = await conn.execute(
                    "SELECT * FROM scheduler_jobs WHERE status = ? ORDER BY trigger_at ASC;",
                    (status,),
                )
            else:
                cursor = await conn.execute("SELECT * FROM scheduler_jobs ORDER BY trigger_at ASC;")
            rows = await cursor.fetchall()
            return [SchedulerJobModel.from_row(dict(r)) for r in rows]

    async def _dispatch_job(
        self,
        job_id: str,
        job_type: str,
        entity_id: str,
        is_missed: bool = False,
    ) -> Optional[JobExecutionResult]:
        """
        Callback invoked when a scheduled job triggers.
        Executes business logic, emits SchedulerTriggered event, and dispatches voice.
        """
        logger.info(
            "Executing scheduled job",
            job_id=job_id,
            job_type=job_type,
            entity_id=entity_id,
            is_missed=is_missed,
        )

        result: Optional[JobExecutionResult] = None

        try:
            if job_type == "reminder":
                result = await execute_reminder_job(
                    job_id=job_id,
                    reminder_id=entity_id,
                    db=self.db,
                    is_missed=is_missed,
                )
            elif job_type == "routine":
                result = await execute_routine_job(
                    job_id=job_id,
                    routine_id=entity_id,
                    db=self.db,
                )
                # For recurring routines, schedule the next occurrence
                if result and not result.skipped and result.details:
                    rrule = result.details.get("recurrence_rule") or "FREQ=DAILY;BYHOUR=7;BYMINUTE=0"
                    next_run = compute_next_run(rrule)
                    async with self.db.transaction() as conn:
                        await conn.execute(
                            "UPDATE scheduler_jobs SET trigger_at = ?, status = 'active' WHERE id = ?;",
                            (next_run.isoformat(), job_id),
                        )
                        await conn.execute(
                            "UPDATE routines SET next_run_at = ? WHERE id = ?;",
                            (next_run.isoformat(), entity_id),
                        )
                    if self._is_running and self.scheduler:
                        self._register_apscheduler_job(job_id, job_type, entity_id, next_run)

            elif job_type == "deadline":
                result = await execute_deadline_job(
                    job_id=job_id,
                    task_id=entity_id,
                    db=self.db,
                )
            elif job_type == "meeting_notification":
                result = await execute_meeting_job(
                    job_id=job_id,
                    event_id=entity_id,
                    db=self.db,
                )
            else:
                logger.warning("Unknown job type triggered", job_type=job_type, job_id=job_id)
                return None

            if result and not result.skipped and result.spoken_text:
                # 1. Publish Event to EventBus
                await self.event_bus.publish(
                    SchedulerTriggered(
                        job_id=job_id,
                        job_type=job_type,
                        payload={
                            "spoken_text": result.spoken_text,
                            "entity_id": entity_id,
                            "is_missed": is_missed,
                            "details": result.details or {},
                        },
                    )
                )

                # 2. Invoke notification handler if attached (e.g. voice pipeline speaker)
                if self.notification_handler:
                    try:
                        await self.notification_handler(result.spoken_text)
                    except Exception as spk_err:
                        logger.error("Error speaking scheduled notification", error=str(spk_err))

            return result

        except Exception as exc:
            logger.error("Error dispatching scheduled job", job_id=job_id, error=str(exc))
            return None

    async def recover_jobs(self) -> Dict[str, int]:
        """
        Startup recovery sequence for missed and pending jobs (TASK-037A).
        1. Loads all active scheduler_jobs from SQLite.
        2. Compares trigger_at with current UTC time.
        3. If trigger_at > now -> schedules normally in APScheduler.
        4. If trigger_at <= now -> applies per-job-type missed job policy.
        """
        now_utc = self.time_service.now()
        staleness_hours = await self.get_staleness_threshold_hours()
        staleness_delta = timedelta(hours=staleness_hours)

        summary = {
            "future_scheduled": 0,
            "missed_delivered": 0,
            "missed_skipped_stale": 0,
            "routines_recalculated": 0,
            "deadlines_checked": 0,
            "meetings_checked": 0,
        }

        # Clean up any past expired one-time reminders in SQLite (lifecycle garbage collection)
        async with self.db.transaction() as conn:
            await conn.execute(
                "UPDATE reminders SET is_done = 1 WHERE is_done = 0 AND is_recurring = 0 AND datetime(remind_at) < datetime(?);",
                (now_utc.isoformat(),),
            )
            cursor = await conn.execute(
                "SELECT * FROM scheduler_jobs WHERE status = 'active' ORDER BY trigger_at ASC;"
            )
            rows = await cursor.fetchall()

        for r in rows:
            row_dict = dict(r)
            job_id = row_dict["id"]
            job_type = row_dict["job_type"]
            entity_id = row_dict["entity_id"]
            trigger_at_raw = row_dict["trigger_at"]
            is_recurring = bool(row_dict.get("is_recurring", 0))

            try:
                trigger_utc = self._normalize_trigger_utc(trigger_at_raw)
            except Exception:
                continue

            # Case A: Future Job -> Schedule normally
            if trigger_utc > now_utc:
                if self._is_running and self.scheduler:
                    self._register_apscheduler_job(job_id, job_type, entity_id, trigger_utc)
                summary["future_scheduled"] += 1
                continue

            # Case B: Past / Missed Job -> Apply missed job policy
            overdue_duration = now_utc - trigger_utc

            if job_type == "reminder":
                if not is_recurring:
                    if overdue_duration < staleness_delta:
                        # Missed within 2 hours: deliver with "You had a reminder" phrasing
                        await self._dispatch_job(job_id, job_type, entity_id, is_missed=True)
                        summary["missed_delivered"] += 1
                    else:
                        # Stale (> 2 hours): skip and mark completed
                        async with self.db.transaction() as conn:
                            await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))
                            await conn.execute("UPDATE reminders SET is_done = 1 WHERE id = ?;", (entity_id,))
                        summary["missed_skipped_stale"] += 1
                else:
                    # Recurring reminder: notify if < 2 hours, then compute next run
                    if overdue_duration < staleness_delta:
                        await self._dispatch_job(job_id, job_type, entity_id, is_missed=True)
                        summary["missed_delivered"] += 1

                    # Recalculate next occurrence from recurrence rule
                    async with self.db.transaction() as conn:
                        rem_cur = await conn.execute("SELECT recurrence_rule FROM reminders WHERE id = ?;", (entity_id,))
                        rem_row = await rem_cur.fetchone()
                        rrule = rem_row[0] if rem_row and rem_row[0] else "FREQ=DAILY;BYHOUR=7;BYMINUTE=0"

                    next_run = compute_next_run(rrule)
                    async with self.db.transaction() as conn:
                        await conn.execute(
                            "UPDATE scheduler_jobs SET trigger_at = ?, status = 'active' WHERE id = ?;",
                            (next_run.isoformat(), job_id),
                        )
                    if self._is_running and self.scheduler:
                        self._register_apscheduler_job(job_id, job_type, entity_id, next_run)
                    summary["routines_recalculated"] += 1

            elif job_type == "routine":
                # Routines: do NOT fire missed occurrence retroactively. Recalculate next occurrence.
                async with self.db.transaction() as conn:
                    rout_cur = await conn.execute("SELECT recurrence_rule FROM routines WHERE id = ?;", (entity_id,))
                    rout_row = await rout_cur.fetchone()
                    rrule = rout_row[0] if rout_row and rout_row[0] else "FREQ=DAILY;BYHOUR=7;BYMINUTE=0"

                next_run = compute_next_run(rrule)
                async with self.db.transaction() as conn:
                    await conn.execute(
                        "UPDATE scheduler_jobs SET trigger_at = ?, status = 'active' WHERE id = ?;",
                        (next_run.isoformat(), job_id),
                    )
                    await conn.execute(
                        "UPDATE routines SET next_run_at = ? WHERE id = ?;",
                        (next_run.isoformat(), entity_id),
                    )
                if self._is_running and self.scheduler:
                    self._register_apscheduler_job(job_id, job_type, entity_id, next_run)
                summary["routines_recalculated"] += 1

            elif job_type == "deadline":
                # Deadline check: fire immediately if task is still open and deadline hasn't passed
                async with self.db.transaction() as conn:
                    task_cur = await conn.execute("SELECT status, due_at FROM tasks WHERE id = ?;", (entity_id,))
                    task_row = await task_cur.fetchone()

                if task_row and task_row[0] != "done":
                    due_raw = task_row[1]
                    due_dt = self._normalize_trigger_utc(due_raw) if due_raw else None
                    if due_dt and due_dt > now_utc:
                        await self._dispatch_job(job_id, job_type, entity_id)
                        summary["deadlines_checked"] += 1
                    else:
                        async with self.db.transaction() as conn:
                            await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))
                else:
                    async with self.db.transaction() as conn:
                        await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))

            elif job_type == "meeting_notification":
                # Meeting notification: skip if meeting started > 5 minutes ago; fire if < 15 min before start
                async with self.db.transaction() as conn:
                    ev_cur = await conn.execute("SELECT start_at FROM calendar_events WHERE id = ?;", (entity_id,))
                    ev_row = await ev_cur.fetchone()

                if ev_row and ev_row[0]:
                    start_dt = self._normalize_trigger_utc(ev_row[0])
                    # If meeting started more than 5 minutes ago -> skip
                    if (now_utc - start_dt) > timedelta(minutes=5):
                        async with self.db.transaction() as conn:
                            await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))
                    # If meeting is in future or started <= 5 minutes ago
                    elif (start_dt - now_utc) <= timedelta(minutes=15):
                        await self._dispatch_job(job_id, job_type, entity_id)
                        summary["meetings_checked"] += 1
                    else:
                        # Reschedule for 10 minutes before
                        trig = start_dt - timedelta(minutes=10)
                        if trig > now_utc:
                            if self._is_running and self.scheduler:
                                self._register_apscheduler_job(job_id, job_type, entity_id, trig)
                            summary["future_scheduled"] += 1
                else:
                    async with self.db.transaction() as conn:
                        await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))

        return summary
