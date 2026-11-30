"""
FastAPI Routes for Poiesis Floating HUD Desktop Client (TASK-040, TASK-040A).
Exposes /status, /message, /events (SSE), /confirmation, and /memory.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from poiesis.config import LLMProvider, PrivacyMode
from poiesis.core.context import ExecutionContext
from poiesis.core.events import PrivacyModeChanged
from poiesis.database.models import MemoryCategory
from poiesis.interfaces.api.events_bridge import EventSSEBridge
from poiesis.interfaces.api.models import (
    ConfirmationRequest,
    ConfirmationResponse,
    MemoryItem,
    MemoryListResponse,
    MessageRequest,
    MessageResponse,
    PrivacyModeRequest,
    PrivacyModeResponse,
    StatusResponse,
    ModeRequest,
    TaskItem,
    TaskListResponse,
    CalendarItem,
    CalendarListResponse,
    ReminderItem,
    ReminderListResponse,
    AudioDeviceItem,
    AudioDevicesResponse,
    SelectDeviceRequest,
    SetupStatusResponse,
    SetupCompleteRequest,
    ModelInfoItem,
    ModelsStatusResponse,
    LLMConfigRequest,
    LLMConfigResponse,
    SystemTelemetryResponse,
)
from poiesis.observability.logging import get_logger
from poiesis.observability.system_metrics import get_system_metrics_collector

logger = get_logger("api.routes")
router = APIRouter()


def _resolve_voice_state(app_inst) -> str:
    """Determine current voice activity state from pipeline and confirmation manager."""
    if hasattr(app_inst, "confirmation_manager") and app_inst.confirmation_manager.is_waiting():
        return "waiting_for_confirmation"

    vp = getattr(app_inst, "voice_pipeline", None)
    if vp:
        if getattr(vp, "_is_speaking_tts", False):
            return "speaking"
        if getattr(vp, "_turn_task", None) and not vp._turn_task.done():
            return "processing"
        vad = getattr(vp, "vad", None)
        if vad and getattr(vad, "is_speaking", False):
            return "listening"

    return "idle"


@router.get("/health", tags=["System"])
async def health_check() -> dict:
    """Basic health check endpoint."""
    return {"status": "ok", "service": "poiesis-api"}


@router.post("/ptt/start", tags=["Voice"])
async def ptt_start(request: Request) -> dict:
    """Trigger start of Push-to-Talk speech recording (Spacebar down)."""
    app_inst = request.app.state.poiesis_app
    if hasattr(app_inst, "start_ptt_recording"):
        await app_inst.start_ptt_recording()
    return {"status": "recording", "action": "ptt_start"}


@router.post("/ptt/stop", tags=["Voice"])
async def ptt_stop(request: Request) -> dict:
    """Trigger stop of Push-to-Talk speech recording and finalize STT (Spacebar up)."""
    app_inst = request.app.state.poiesis_app
    if hasattr(app_inst, "stop_ptt_recording"):
        await app_inst.stop_ptt_recording()
    return {"status": "processing", "action": "ptt_stop"}



@router.get("/status", response_model=StatusResponse, tags=["HUD"])
async def get_status(request: Request) -> StatusResponse:
    """
    Retrieve current agent identity, active skin, voice state, and privacy mode.
    Used by the Tauri Floating HUD to configure visual state.
    """
    app_inst = request.app.state.poiesis_app
    agent = app_inst.manager.current_mode or "manager"
    skin = app_inst.skin_manager.get_active_skin(agent)
    voice_state = _resolve_voice_state(app_inst)
    privacy_mode = app_inst.settings.PRIVACY_MODE.value

    vp = getattr(app_inst, "voice_pipeline", None)
    session_id = None
    if vp and hasattr(vp, "session_id") and isinstance(vp.session_id, str):
        session_id = vp.session_id
    if not session_id:
        raw_sess = getattr(request.app.state, "session_id", None)
        session_id = raw_sess if isinstance(raw_sess, str) else str(uuid4())

    avatar_path = skin.avatar_path if isinstance(getattr(skin, "avatar_path", None), str) else None
    accent_color = skin.accent_color if isinstance(getattr(skin, "accent_color", None), str) else None

    return StatusResponse(
        agent=str(agent),
        skin=str(skin.id),
        skin_name=str(skin.name),
        voice_state=voice_state,
        privacy_mode=str(privacy_mode),
        llm_provider=str(getattr(app_inst.settings, "LLM_PROVIDER", LLMProvider.LOCAL).value),
        session_id=session_id,
        avatar_path=avatar_path,
        accent_color=accent_color,
    )


@router.get("/system/telemetry", response_model=SystemTelemetryResponse, tags=["HUD"])
async def get_system_telemetry(request: Request) -> SystemTelemetryResponse:
    """
    Retrieve real-time hardware telemetry: CPU, Memory, GPU compute & VRAM, and Network I/O.
    Used by the Cyberpunk System Status HUD on the frontend.
    """
    collector = get_system_metrics_collector()
    metrics = await collector.get_metrics()
    return SystemTelemetryResponse(**metrics)


@router.post("/mode", response_model=StatusResponse, tags=["HUD"])
async def set_mode(req: ModeRequest, request: Request) -> StatusResponse:
    """
    Directly switch the active agent mode between 'manager' and 'organizer'.
    Emits AgentChanged and SkinChanged events over the EventBus/SSE and returns updated status.
    """
    app_inst = request.app.state.poiesis_app
    target_mode = "organizer" if req.mode.lower() in ("organizer", "organiser", "kooki") else "manager"
    from_mode = app_inst.manager.current_mode or "manager"
    app_inst.manager.current_mode = target_mode

    skin = app_inst.skin_manager.get_active_skin(target_mode)
    if hasattr(app_inst.manager, "_publish_agent_change"):
        await app_inst.manager._publish_agent_change(
            from_agent=from_mode,
            to_agent=target_mode,
            skin_id=skin.id,
            skin_name=skin.name,
            accent_color=skin.accent_color,
        )

    # Clean utterance audio buffer on agent mode switch
    vp = getattr(app_inst, "voice_pipeline", None)
    if vp and hasattr(vp, "stt") and hasattr(vp.stt, "reset_utterance"):
        try:
            vp.stt.reset_utterance()
        except Exception:
            pass

    voice_state = _resolve_voice_state(app_inst)
    privacy_mode = app_inst.settings.PRIVACY_MODE.value
    session_id = getattr(request.app.state, "session_id", str(uuid4()))

    return StatusResponse(
        agent=target_mode,
        skin=str(skin.id),
        skin_name=str(skin.name),
        voice_state=voice_state,
        privacy_mode=str(privacy_mode),
        session_id=session_id,
        avatar_path=skin.avatar_path,
        accent_color=skin.accent_color,
    )


@router.post("/message", response_model=MessageResponse, tags=["Interaction"])
async def send_message(req: MessageRequest, request: Request) -> MessageResponse:
    """
    Send text query from HUD input bar and receive conversational reply.
    """
    app_inst = request.app.state.poiesis_app
    session_id = req.session_id or getattr(request.app.state, "session_id", str(uuid4()))
    ctx = ExecutionContext(session_id=session_id)

    try:
        response = await app_inst.process_text(input_data=req.text, context=ctx)
        return MessageResponse(
            response=response.content,
            agent=response.agent_name,
            session_id=session_id,
        )
    except Exception as exc:
        logger.error("Error processing API message", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/events", tags=["Realtime"])
async def sse_events(request: Request) -> StreamingResponse:
    """
    Server-Sent Events (SSE) stream for real-time updates.
    Pushes transcript updates, voice states, tool execution, and confirmation requests.
    """
    bridge: EventSSEBridge = request.app.state.sse_bridge
    return StreamingResponse(
        bridge.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/confirmation", response_model=ConfirmationResponse, tags=["Interaction"])
async def submit_confirmation(req: ConfirmationRequest, request: Request) -> ConfirmationResponse:
    """
    Submit user verdict on a pending Tier 3 / Tier 4 action confirmation dialog.
    """
    app_inst = request.app.state.poiesis_app
    cm = getattr(app_inst, "confirmation_manager", None)

    if not cm or not cm.is_waiting():
        return ConfirmationResponse(status="ignored", message="No active confirmation pending.")

    # Pass verbal equivalent to confirmation manager
    verdict_text = "yes" if req.confirmed else "cancel"
    cm.handle_input(verdict_text)

    return ConfirmationResponse(status="ok", message=f"Confirmation recorded: {req.confirmed}")


@router.post("/privacy", response_model=PrivacyModeResponse, tags=["Settings"])
async def set_privacy_mode(req: PrivacyModeRequest, request: Request) -> PrivacyModeResponse:
    """
    Set active privacy/intelligence mode ('privacy' | 'balanced' | 'intelligence') (TASK-046).
    Updates settings and emits PrivacyModeChanged event to notify connected clients.
    Takes effect immediately for subsequent requests.
    """
    app_inst = request.app.state.poiesis_app
    valid_modes = {"privacy", "balanced", "intelligence"}
    target = req.mode.lower().strip()
    if target not in valid_modes:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid privacy mode '{req.mode}'. Valid options: {sorted(list(valid_modes))}",
        )

    mode_enum = PrivacyMode(target)
    if hasattr(app_inst, "settings") and app_inst.settings:
        app_inst.settings.PRIVACY_MODE = mode_enum

        # Dynamically rebind active LLM client based on privacy mode
        try:
            from poiesis.config import LLMProvider
            from poiesis.llm.factory import get_llm_client
            if mode_enum == PrivacyMode.PRIVACY:
                app_inst.settings.LLM_PROVIDER = LLMProvider.LOCAL
                new_llm = get_llm_client(provider=LLMProvider.LOCAL)
            elif mode_enum == PrivacyMode.INTELLIGENCE:
                app_inst.settings.LLM_PROVIDER = LLMProvider.CLOUDFLARE
                new_llm = get_llm_client(provider=LLMProvider.CLOUDFLARE)
            else:  # BALANCED
                new_llm = get_llm_client(wrap_firewall=True)

            app_inst.llm = new_llm
            if hasattr(app_inst, "_manager") and app_inst._manager:
                app_inst._manager.llm = new_llm
            if hasattr(app_inst, "_organizer") and app_inst._organizer:
                app_inst._organizer.llm = new_llm
            if hasattr(app_inst, "voice_pipeline") and app_inst.voice_pipeline:
                app_inst.voice_pipeline.llm = new_llm
            logger.info("Re-bound LLM client for privacy mode", mode=target, llm_class=new_llm.__class__.__name__)
        except Exception as exc:
            logger.warning("Could not dynamically rebind LLM client", mode=target, error=str(exc))

    descriptions = {
        "privacy": "Privacy Mode: uses local models. Your data doesn't leave this device.",
        "balanced": "Balanced Mode: local-first with intelligent privacy filters and credential scrubbing.",
        "intelligence": "Intelligence Mode: uses high-reasoning cloud models for maximum AI capability.",
    }
    desc = descriptions.get(target, f"Privacy mode set to {target}")

    if hasattr(app_inst, "event_bus") and app_inst.event_bus:
        await app_inst.event_bus.publish(
            PrivacyModeChanged(mode=target, description=desc)
        )

    logger.info("Updated active privacy mode via API", mode=target)
    return PrivacyModeResponse(
        status="ok",
        privacy_mode=target,
        message=desc,
    )


@router.post("/llm/config", response_model=LLMConfigResponse, tags=["LLM"])
async def set_llm_config(req: LLMConfigRequest, request: Request) -> LLMConfigResponse:
    """
    Update active LLM engine between 'local' (Ollama), 'cloudflare', or 'openrouter' (API Key).
    Dynamically rebinds LLM client across all runtime agents and saves credentials.
    """
    app_inst = request.app.state.poiesis_app
    provider_str = req.provider.lower().strip()
    if provider_str not in ("local", "cloudflare", "openrouter"):
        raise HTTPException(status_code=400, detail="Invalid provider. Must be 'local', 'cloudflare', or 'openrouter'")

    from poiesis.llm.factory import get_llm_client
    now_iso = datetime.now(timezone.utc).isoformat()

    if provider_str == "local":
        app_inst.settings.LLM_PROVIDER = LLMProvider.LOCAL
        if req.local_url:
            app_inst.settings.LOCAL_LLM_URL = req.local_url
        model_name = req.model or "qwen2.5:1.5b"
        app_inst.settings.LLM_MODEL = model_name
        new_llm = get_llm_client(provider=LLMProvider.LOCAL, model=model_name)
    elif provider_str == "openrouter":
        app_inst.settings.LLM_PROVIDER = LLMProvider.OPENROUTER
        if req.openrouter_api_key:
            from pydantic import SecretStr
            app_inst.settings.OPENROUTER_API_KEY = SecretStr(req.openrouter_api_key)
            if hasattr(app_inst, "credential_store") and app_inst.credential_store:
                await app_inst.credential_store.set("OPENROUTER_API_KEY", req.openrouter_api_key)
        model_name = req.model or req.openrouter_model or app_inst.settings.OPENROUTER_MODEL or "meta-llama/llama-3.3-70b-instruct"
        app_inst.settings.OPENROUTER_MODEL = model_name
        app_inst.settings.LLM_MODEL = model_name
        new_llm = get_llm_client(provider=LLMProvider.OPENROUTER, model=model_name)
    else:  # cloudflare
        app_inst.settings.LLM_PROVIDER = LLMProvider.CLOUDFLARE
        if req.cloudflare_account_id:
            app_inst.settings.CLOUDFLARE_ACCOUNT_ID = req.cloudflare_account_id
        if req.cloudflare_api_token:
            from pydantic import SecretStr
            app_inst.settings.CLOUDFLARE_API_TOKEN = SecretStr(req.cloudflare_api_token)
        model_name = req.model or "@cf/meta/llama-3.1-8b-instruct-fp8"
        app_inst.settings.LLM_MODEL = model_name
        new_llm = get_llm_client(provider=LLMProvider.CLOUDFLARE, model=model_name)

    app_inst.llm = new_llm
    if hasattr(app_inst, "_manager") and app_inst._manager:
        app_inst._manager.llm = new_llm
    if hasattr(app_inst, "_organizer") and app_inst._organizer:
        app_inst._organizer.llm = new_llm
    if hasattr(app_inst, "voice_pipeline") and app_inst.voice_pipeline:
        app_inst.voice_pipeline.llm = new_llm

    # Persist in DB
    if hasattr(app_inst, "db") and app_inst.db:
        await app_inst.db.execute(
            "INSERT INTO user_config (key, value, updated_at) VALUES ('llm_provider', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
            (provider_str, now_iso),
        )
        if req.openrouter_api_key:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('openrouter_api_key', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (req.openrouter_api_key, now_iso),
            )
        if req.openrouter_model or (provider_str == "openrouter" and model_name):
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('openrouter_model', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (model_name, now_iso),
            )
        if req.cloudflare_account_id:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('cloudflare_account_id', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (req.cloudflare_account_id, now_iso),
            )

    logger.info("Updated LLM provider configuration", provider=provider_str, model=model_name)
    return LLMConfigResponse(
        status="ok",
        provider=provider_str,
        model=model_name,
        message=f"LLM engine switched to {provider_str.title()} ({model_name})",
    )


@router.get("/memory", response_model=MemoryListResponse, tags=["Memory"])
async def list_memories(
    request: Request,
    query: Optional[str] = Query(default=None, description="Optional search query filter"),
    category: Optional[str] = Query(default=None, description="Optional filter by memory category"),
    limit: int = Query(default=20, ge=1, le=100),
) -> MemoryListResponse:
    """
    Retrieve stored memories for the HUD memory view.
    """
    app_inst = request.app.state.poiesis_app
    cat_enum = None
    if category:
        try:
            cat_enum = MemoryCategory(category.lower().strip())
        except ValueError:
            pass

    try:
        cat_str = cat_enum.value if cat_enum else (category.lower().strip() if category else None)
        if query and query.strip():
            if hasattr(app_inst.memory, "search"):
                memories = await app_inst.memory.search(
                    query=query.strip(),
                    categories=[cat_str] if cat_str else None,
                    limit=limit,
                )
            else:
                memories = await app_inst.memory.list_by_category(category=cat_str, limit=limit)
        elif hasattr(app_inst.memory, "list_by_category"):
            memories = await app_inst.memory.list_by_category(category=cat_str, limit=limit)
        else:
            memories = await app_inst.memory.get_all_memories(category=cat_str, limit=limit)
        items = [
            MemoryItem(
                id=m.id,
                content=m.content,
                category=m.category.value if hasattr(m.category, "value") else str(m.category),
                created_at=m.created_at.isoformat() if hasattr(m, "created_at") and m.created_at else "",
            )
            for m in memories
        ]
        return MemoryListResponse(memories=items, count=len(items))
    except Exception as exc:
        logger.error("Error retrieving memories via API", error=str(exc))
        return MemoryListResponse(memories=[], count=0)


@router.delete("/memory/{memory_id}", tags=["Memory"])
async def delete_memory_by_id(memory_id: str, request: Request) -> dict:
    """
    Delete a specific memory by ID.
    """
    app_inst = request.app.state.poiesis_app
    try:
        if hasattr(app_inst.memory, "delete_memory"):
            success = await app_inst.memory.delete_memory(memory_id)
        elif hasattr(app_inst.memory, "delete"):
            await app_inst.memory.delete(memory_id)
            success = True
        else:
            success = False
        if not success:
            raise HTTPException(status_code=404, detail="Memory not found.")
        return {"status": "ok", "deleted_id": memory_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error deleting memory via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Tasks API (HUD Organizer View)
# ==========================================

@router.get("/tasks", response_model=TaskListResponse, tags=["Tasks"])
async def list_tasks(request: Request) -> TaskListResponse:
    """Retrieve all tasks ordered by status (todo first) and due date."""
    app_inst = request.app.state.poiesis_app
    try:
        query = """
        SELECT id, title, description, status, priority, due_at, completed_at, created_at
        FROM tasks
        ORDER BY CASE WHEN status = 'todo' THEN 0 ELSE 1 END, due_at ASC, created_at DESC;
        """
        rows = await app_inst.db.fetch_all(query)
        tasks = [
            TaskItem(
                id=r["id"],
                title=r["title"],
                description=r["description"],
                status=r["status"],
                priority=r["priority"],
                due_at=r["due_at"],
                completed_at=r["completed_at"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return TaskListResponse(tasks=tasks, count=len(tasks))
    except Exception as exc:
        logger.error("Error retrieving tasks via API", error=str(exc))
        return TaskListResponse(tasks=[], count=0)


@router.delete("/tasks/{task_id}", tags=["Tasks"])
async def delete_task_by_id(task_id: str, request: Request) -> dict:
    """Delete a specific task by ID."""
    app_inst = request.app.state.poiesis_app
    try:
        row = await app_inst.db.fetch_one("SELECT id FROM tasks WHERE id = ?;", (task_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Task not found.")
        await app_inst.db.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
        return {"status": "ok", "deleted_id": task_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error deleting task via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


@router.patch("/tasks/{task_id}/complete", tags=["Tasks"])
async def toggle_task_complete(task_id: str, request: Request) -> dict:
    """Toggle a task between 'todo' and 'done' status."""
    app_inst = request.app.state.poiesis_app
    try:
        row = await app_inst.db.fetch_one("SELECT id, status FROM tasks WHERE id = ?;", (task_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Task not found.")
        current_status = row["status"]
        now_iso = datetime.now(timezone.utc).isoformat()
        if current_status == "done":
            new_status = "todo"
            completed_at = None
        else:
            new_status = "done"
            completed_at = now_iso

        await app_inst.db.execute(
            "UPDATE tasks SET status = ?, completed_at = ?, updated_at = ? WHERE id = ?;",
            (new_status, completed_at, now_iso, task_id),
        )
        return {"status": "ok", "task_id": task_id, "new_status": new_status}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error updating task status via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Schedules / Calendar API (HUD Organizer View)
# ==========================================

@router.get("/schedules", response_model=CalendarListResponse, tags=["Schedules"])
async def list_schedules(request: Request) -> CalendarListResponse:
    """Retrieve all scheduled calendar events ordered chronologically."""
    app_inst = request.app.state.poiesis_app
    try:
        query = """
        SELECT id, title, description, start_at, end_at, location, is_all_day, created_at
        FROM calendar_events
        ORDER BY start_at ASC;
        """
        rows = await app_inst.db.fetch_all(query)
        events = [
            CalendarItem(
                id=r["id"],
                title=r["title"],
                description=r["description"],
                start_at=r["start_at"],
                end_at=r["end_at"],
                location=r["location"],
                is_all_day=bool(r["is_all_day"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return CalendarListResponse(events=events, count=len(events))
    except Exception as exc:
        logger.error("Error retrieving calendar events via API", error=str(exc))
        return CalendarListResponse(events=[], count=0)


@router.delete("/schedules/{event_id}", tags=["Schedules"])
async def delete_schedule_by_id(event_id: str, request: Request) -> dict:
    """Delete a calendar event by ID."""
    app_inst = request.app.state.poiesis_app
    try:
        row = await app_inst.db.fetch_one("SELECT id FROM calendar_events WHERE id = ?;", (event_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Calendar event not found.")
        await app_inst.db.execute("DELETE FROM calendar_events WHERE id = ?;", (event_id,))
        return {"status": "ok", "deleted_id": event_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error deleting calendar event via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Reminders API (HUD Organizer View)
# ==========================================

@router.get("/reminders", response_model=ReminderListResponse, tags=["Reminders"])
async def list_reminders(request: Request) -> ReminderListResponse:
    """Retrieve all reminders ordered by completion status and reminder time."""
    app_inst = request.app.state.poiesis_app
    try:
        query = """
        SELECT id, title, remind_at, is_recurring, recurrence_rule, is_done, created_at
        FROM reminders
        ORDER BY is_done ASC, remind_at ASC;
        """
        rows = await app_inst.db.fetch_all(query)
        reminders = [
            ReminderItem(
                id=r["id"],
                title=r["title"],
                remind_at=r["remind_at"],
                is_recurring=bool(r["is_recurring"]),
                recurrence_rule=r["recurrence_rule"],
                is_done=bool(r["is_done"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return ReminderListResponse(reminders=reminders, count=len(reminders))
    except Exception as exc:
        logger.error("Error retrieving reminders via API", error=str(exc))
        return ReminderListResponse(reminders=[], count=0)


@router.delete("/reminders/{reminder_id}", tags=["Reminders"])
async def delete_reminder_by_id(reminder_id: str, request: Request) -> dict:
    """Delete a reminder by ID."""
    app_inst = request.app.state.poiesis_app
    try:
        row = await app_inst.db.fetch_one("SELECT id FROM reminders WHERE id = ?;", (reminder_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        await app_inst.db.execute("DELETE FROM reminders WHERE id = ?;", (reminder_id,))
        return {"status": "ok", "deleted_id": reminder_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error deleting reminder via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


@router.patch("/reminders/{reminder_id}/complete", tags=["Reminders"])
async def toggle_reminder_complete(reminder_id: str, request: Request) -> dict:
    """Toggle reminder between pending and completed/dismissed."""
    app_inst = request.app.state.poiesis_app
    try:
        row = await app_inst.db.fetch_one("SELECT id, is_done FROM reminders WHERE id = ?;", (reminder_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Reminder not found.")
        new_is_done = 0 if row["is_done"] else 1
        await app_inst.db.execute(
            "UPDATE reminders SET is_done = ? WHERE id = ?;",
            (new_is_done, reminder_id),
        )
        return {"status": "ok", "reminder_id": reminder_id, "is_done": bool(new_is_done)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error updating reminder status via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Audio Hardware & Device Calibration API
# ==========================================

@router.get("/system/devices", response_model=AudioDevicesResponse, tags=["Hardware"])
async def list_audio_devices() -> AudioDevicesResponse:
    """Enumerate available input (microphone) and output (speaker) devices."""
    input_devs = []
    output_devs = []
    def_in = None
    def_out = None
    try:
        import sounddevice as sd
        all_devs = sd.query_devices()
        def_devices = sd.default.device
        if def_devices:
            def_in = int(def_devices[0]) if def_devices[0] >= 0 else None
            def_out = int(def_devices[1]) if def_devices[1] >= 0 else None

        for idx, d in enumerate(all_devs):
            name = d.get("name", f"Device {idx}")
            in_ch = d.get("max_input_channels", 0)
            out_ch = d.get("max_output_channels", 0)
            if in_ch > 0:
                input_devs.append(
                    AudioDeviceItem(
                        index=idx,
                        name=name,
                        type="input",
                        channels=in_ch,
                        is_default=(idx == def_in),
                    )
                )
            if out_ch > 0:
                output_devs.append(
                    AudioDeviceItem(
                        index=idx,
                        name=name,
                        type="output",
                        channels=out_ch,
                        is_default=(idx == def_out),
                    )
                )
    except Exception as exc:
        logger.warning("Failed querying audio devices via sounddevice", error=str(exc))

    return AudioDevicesResponse(
        input_devices=input_devs,
        output_devices=output_devs,
        default_input=def_in,
        default_output=def_out,
    )


@router.post("/system/devices", tags=["Hardware"])
async def select_audio_devices(payload: SelectDeviceRequest, request: Request) -> dict:
    """Save user-selected input/output audio hardware device preferences."""
    app_inst = request.app.state.poiesis_app
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        if payload.input_device_index is not None:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('input_device', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (str(payload.input_device_index), now_iso),
            )
        if payload.output_device_index is not None:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('output_device', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (str(payload.output_device_index), now_iso),
            )
        return {"status": "ok", "message": "Audio device preferences saved successfully"}
    except Exception as exc:
        logger.error("Failed saving audio device preferences", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Onboarding & Setup Wizard API
# ==========================================

async def _probe_local_ollama(base_url: str) -> tuple[bool, List[str]]:
    """Probe local Ollama endpoint for non-blocking local LLM detection."""
    candidate_urls = [base_url]
    if "localhost" in base_url:
        candidate_urls.append(base_url.replace("localhost", "127.0.0.1"))
    elif "127.0.0.1" in base_url:
        candidate_urls.append(base_url.replace("127.0.0.1", "localhost"))

    for url in candidate_urls:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{url.rstrip('/')}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                    return True, models
        except Exception:
            continue
    return False, []


@router.get("/setup/status", response_model=SetupStatusResponse, tags=["Setup"])
async def get_setup_status(request: Request) -> SetupStatusResponse:
    """Check whether first-run onboarding has been completed and verify model readiness."""
    app_inst = request.app.state.poiesis_app
    first_run_completed = False
    try:
        cfg = await app_inst.db.fetch_one("SELECT value FROM user_config WHERE key = 'first_run_completed';")
        if cfg and cfg.get("value") in ("true", "1"):
            first_run_completed = True
    except Exception as exc:
        logger.debug("Failed querying first_run_completed from user_config", error=str(exc))

    # Verify model files
    base_dir = getattr(app_inst, "settings", None)
    models_dir = Path(base_dir.MODELS_DIR) if base_dir and hasattr(base_dir, "MODELS_DIR") else Path("./models")
    vad_path = Path(base_dir.SILERO_VAD_MODEL_PATH) if base_dir and hasattr(base_dir, "SILERO_VAD_MODEL_PATH") else Path("models/silero_vad.onnx")

    models_status = {
        "silero_vad": vad_path.exists() or (models_dir / "silero_vad.onnx").exists(),
        "moonshine": (models_dir / "moonshine_small_v2").exists() or (models_dir / "stt" / "moonshine").exists(),
        "kokoro": (models_dir / "tts" / "kokoro" / "kokoro-v1.0.onnx").exists(),
        "laya": (models_dir / "laya" / "model.safetensors").exists(),
    }
    models_ready = all(models_status.values())

    active_mgr = "kairo"
    active_org = "kooki"
    if hasattr(app_inst, "skin_manager") and app_inst.skin_manager:
        mgr = app_inst.skin_manager.get_active_skin("manager")
        org = app_inst.skin_manager.get_active_skin("organizer")
        active_mgr = mgr.id if mgr else "kairo"
        active_org = org.id if org else "kooki"

    local_url = getattr(base_dir, "LOCAL_LLM_URL", "http://localhost:11434")
    active_llm_model = getattr(base_dir, "LLM_MODEL", "qwen2.5:1.5b")
    ollama_ok, ollama_models = await _probe_local_ollama(local_url)

    llm_prov = getattr(base_dir, "LLM_PROVIDER", "local")
    llm_ready = bool(getattr(app_inst, "llm", None)) or ollama_ok

    return SetupStatusResponse(
        first_run_completed=first_run_completed,
        models_ready=models_ready,
        models=models_status,
        active_manager=active_mgr,
        active_organizer=active_org,
        llm_provider=str(llm_prov),
        llm_ready=llm_ready,
        local_llm_available=ollama_ok,
        local_llm_model=active_llm_model,
        local_llm_models=ollama_models,
    )


@router.post("/setup/complete", tags=["Setup"])
async def complete_setup(payload: SetupCompleteRequest, request: Request) -> dict:
    """Finalize first-run onboarding setup and persist user initial configuration."""
    app_inst = request.app.state.poiesis_app
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        # 1. Mark first-run completed
        await app_inst.db.execute(
            "INSERT INTO user_config (key, value, updated_at) VALUES ('first_run_completed', 'true', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = 'true', updated_at = excluded.updated_at;",
            (now_iso,),
        )
        # 2. Save hardware choices if provided
        if payload.input_device_index is not None:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('input_device', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (str(payload.input_device_index), now_iso),
            )
        if payload.output_device_index is not None:
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('output_device', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (str(payload.output_device_index), now_iso),
            )
        # 3. Save privacy mode
        if payload.privacy_mode:
            target_p = payload.privacy_mode.lower().strip()
            await app_inst.db.execute(
                "INSERT INTO user_config (key, value, updated_at) VALUES ('privacy_mode', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;",
                (target_p, now_iso),
            )
            mode_enum = PrivacyMode(target_p)
            if hasattr(app_inst, "settings") and app_inst.settings:
                app_inst.settings.PRIVACY_MODE = mode_enum
                try:
                    from poiesis.config import LLMProvider
                    from poiesis.llm.factory import get_llm_client
                    if mode_enum == PrivacyMode.PRIVACY:
                        app_inst.settings.LLM_PROVIDER = LLMProvider.LOCAL
                        new_llm = get_llm_client(provider=LLMProvider.LOCAL)
                    elif mode_enum == PrivacyMode.INTELLIGENCE:
                        app_inst.settings.LLM_PROVIDER = LLMProvider.CLOUDFLARE
                        new_llm = get_llm_client(provider=LLMProvider.CLOUDFLARE)
                    else:  # BALANCED
                        new_llm = get_llm_client(wrap_firewall=True)

                    app_inst.llm = new_llm
                    if hasattr(app_inst, "_manager") and app_inst._manager:
                        app_inst._manager.llm = new_llm
                    if hasattr(app_inst, "_organizer") and app_inst._organizer:
                        app_inst._organizer.llm = new_llm
                    if hasattr(app_inst, "voice_pipeline") and app_inst.voice_pipeline:
                        app_inst.voice_pipeline.llm = new_llm
                    logger.info("Re-bound LLM client in complete_setup", mode=target_p)
                except Exception as exc:
                    logger.warning("Could not rebind LLM in complete_setup", error=str(exc))
        return {"status": "ok", "message": "Onboarding completed successfully"}
    except Exception as exc:
        logger.error("Failed completing onboarding setup", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ==========================================
# Models Inventory & Status API
# ==========================================

@router.get("/models/status", response_model=ModelsStatusResponse, tags=["Models"])
async def get_models_status(request: Request) -> ModelsStatusResponse:
    """Retrieve full inventory of supported, installed, and active AI models."""
    app_inst = request.app.state.poiesis_app
    base_dir = getattr(app_inst, "settings", None)
    models_dir = Path(base_dir.MODELS_DIR) if base_dir and hasattr(base_dir, "MODELS_DIR") else Path("./models")

    def _get_dir_size_mb(p: Path) -> float:
        if not p.exists():
            return 0.0
        if p.is_file():
            return round(p.stat().st_size / (1024 * 1024), 2)
        total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        return round(total / (1024 * 1024), 2)

    vad_file = Path("models/silero_vad.onnx")
    vad_sz = _get_dir_size_mb(vad_file)

    moonshine_dir = models_dir / "moonshine_small_v2"
    moonshine_sz = _get_dir_size_mb(moonshine_dir)

    kokoro_dir = models_dir / "tts" / "kokoro"
    kokoro_sz = _get_dir_size_mb(kokoro_dir)

    laya_dir = models_dir / "laya"
    laya_sz = _get_dir_size_mb(laya_dir)

    items = [
        ModelInfoItem(
            name="Silero VAD",
            category="vad",
            provider="silero",
            is_installed=vad_file.exists(),
            is_active=True,
            size_mb=vad_sz,
            description="Ultra-low-latency voice activity detector (< 5ms)",
        ),
        ModelInfoItem(
            name="Moonshine Small V2",
            category="stt",
            provider="moonshine",
            is_installed=moonshine_dir.exists(),
            is_active=True,
            size_mb=moonshine_sz,
            description="Local ONNX streaming speech-to-text (~120ms latency)",
        ),
        ModelInfoItem(
            name="Kokoro-82M",
            category="tts",
            provider="kokoro",
            is_installed=kokoro_dir.exists(),
            is_active=True,
            size_mb=kokoro_sz,
            description="Local ONNX speech synthesis with Kairo and Kooki voices",
        ),
        ModelInfoItem(
            name="Laya Intent Router",
            category="router",
            provider="laya",
            is_installed=(laya_dir / "model.safetensors").exists(),
            is_active=True,
            size_mb=laya_sz,
            description="System 1 fast-path intent classifier & choice router (< 35ms)",
        ),
    ]

    local_url = getattr(base_dir, "LOCAL_LLM_URL", "http://localhost:11434")
    active_llm_model = getattr(base_dir, "LLM_MODEL", "qwen2.5:1.5b")
    display_model = "qwen2.5:1.5b" if str(active_llm_model).startswith("@cf/") else active_llm_model
    ollama_ok, _ = await _probe_local_ollama(local_url)

    items.append(
        ModelInfoItem(
            name=f"Ollama ({display_model})",
            category="llm",
            provider="ollama",
            is_installed=ollama_ok,
            is_active=getattr(base_dir, "LLM_PROVIDER", None) == LLMProvider.LOCAL,
            size_mb=1065.5,
            description="Local Ollama runtime (100% On-Device)" if ollama_ok else "Ollama offline. Run `ollama run qwen2.5:1.5b`",
        )
    )

    if getattr(base_dir, "LLM_PROVIDER", None) == LLMProvider.OPENROUTER:
        items.append(
            ModelInfoItem(
                name=f"OpenRouter ({active_llm_model})",
                category="llm",
                provider="openrouter",
                is_installed=True,
                is_active=True,
                size_mb=0.0,
                description=f"Cloud LLM routed via OpenRouter ({active_llm_model})",
            )
        )

    total_mb = round(sum(i.size_mb for i in items if i.is_installed), 2)
    return ModelsStatusResponse(
        models=items,
        total_installed_mb=total_mb,
        active_stt="moonshine",
        active_tts="kokoro",
        active_router="laya",
        active_llm=active_llm_model,
    )


