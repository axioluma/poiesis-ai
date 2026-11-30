"""
FastAPI Server Setup and Runner for Poiesis (TASK-040, TASK-040A).
Provides CORS configuration, dependency injection of PoiesisApp, and Uvicorn runtime.
"""
import asyncio
from contextlib import asynccontextmanager
from typing import Optional
from uuid import uuid4
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from poiesis.app import PoiesisApp
from poiesis.interfaces.api.events_bridge import EventSSEBridge
from poiesis.interfaces.api.routes import router
from poiesis.observability.logging import get_logger

logger = get_logger("api.server")


def create_api_app(
    app_instance: Optional[PoiesisApp] = None,
    enable_voice: bool = True,
    enable_barge_in: Optional[bool] = None,
    debug: bool = False,
    ptt_mode: Optional[bool] = None,
) -> FastAPI:
    """
    Construct and configure the FastAPI application.
    Wires up PoiesisApp runtime instance and SSE event bridge.
    """
    target_app = app_instance or PoiesisApp()
    effective_ptt = ptt_mode if ptt_mode is not None else bool(getattr(target_app.settings, "PTT_MODE", False))
    bridge = EventSSEBridge(event_bus=target_app.event_bus)
    bridge.setup_subscriptions()

    @asynccontextmanager
    async def lifespan(api_app: FastAPI):
        logger.info("Poiesis API server starting up...", enable_voice=enable_voice, debug=debug, ptt_mode=effective_ptt)
        if target_app and not getattr(target_app, "is_running", False):
            start_fn = getattr(target_app, "start", None)
            if start_fn:
                res = start_fn(
                    enable_voice=enable_voice,
                    enable_barge_in=enable_barge_in,
                    debug=debug,
                    ptt_mode=effective_ptt,
                )
                if asyncio.iscoroutine(res):
                    await res
        bridge.setup_subscriptions()
        yield
        logger.info("Poiesis API server shutting down...")
        bridge.close()
        if target_app and getattr(target_app, "is_running", False):
            shutdown_fn = getattr(target_app, "shutdown", None)
            if shutdown_fn:
                res = shutdown_fn()
                if asyncio.iscoroutine(res):
                    await res

    api = FastAPI(
        title="Poiesis Floating HUD API",
        description="Local HTTP and SSE backend bridging Tauri HUD to Poiesis Agent runtime.",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Configure CORS for Tauri and development web servers
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "tauri://localhost",
            "https://tauri.localhost",
            "*",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api.state.poiesis_app = target_app
    api.state.sse_bridge = bridge
    api.state.session_id = str(uuid4())

    # Mount routes
    api.include_router(router)

    return api


def run_server(
    app_instance: Optional[PoiesisApp] = None,
    host: str = "127.0.0.1",
    port: int = 8000,
    log_level: str = "info",
    enable_voice: bool = True,
    enable_barge_in: Optional[bool] = None,
    debug: bool = False,
    ptt_mode: Optional[bool] = None,
) -> None:
    """Run the FastAPI application with Uvicorn."""
    fastapi_app = create_api_app(
        app_instance=app_instance,
        enable_voice=enable_voice,
        enable_barge_in=enable_barge_in,
        debug=debug,
        ptt_mode=ptt_mode,
    )
    uvicorn.run(
        fastapi_app,
        host=host,
        port=port,
        log_level=log_level,
    )



if __name__ == "__main__":
    run_server()
