"""
FastAPI Routes for Poiesis Floating HUD Desktop Client (TASK-040, TASK-040A).
Exposes /status, /message, /events (SSE), /confirmation, and /memory.
"""
from typing import Optional
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from poiesis.config import PrivacyMode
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
)
from poiesis.observability.logging import get_logger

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
        session_id=session_id,
        avatar_path=avatar_path,
        accent_color=accent_color,
    )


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
    app_inst.settings.PRIVACY_MODE = mode_enum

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


@router.get("/memory", response_model=MemoryListResponse, tags=["Memory"])
async def list_memories(
    request: Request,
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
        memories = await app_inst.memory.get_all_memories(category=cat_enum, limit=limit)
        items = [
            MemoryItem(
                id=m.id,
                content=m.content,
                category=m.category.value,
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
        success = await app_inst.memory.delete_memory(memory_id)
        if not success:
            raise HTTPException(status_code=404, detail="Memory not found.")
        return {"status": "ok", "deleted_id": memory_id}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error deleting memory via API", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))
