"""
Composition Root and Application Runtime for Poiesis.
Coordinates initialization, dependency wiring, and graceful shutdown in a deterministic order.
"""
import asyncio
from pathlib import Path
import time
from typing import AsyncIterator, Optional, Union
from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.classifier import (
    FastInterruptDetector,
    FillerChoice,
    IntentAction,
    OfficialLayaAdapter,
    RouteChoice,
    SafetyPolicyEngine,
    TranscriptStage,
    load_laya_config,
)
from poiesis.config import LLMProvider, Settings, settings
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.error_handler import (
    format_llm_provider_failure_message,
    format_network_failure_message,
    format_tool_failure_message,
    is_network_error,
    log_failure,
)
from poiesis.core.event_bus import EventBus
from poiesis.core.exceptions import ToolError
from poiesis.core.message import Message, Response, Role
from poiesis.core.tool_registry import ToolRegistry
import poiesis.tools.system.volume as volume_tool
import poiesis.tools.system.brightness as brightness_tool
import poiesis.tools.system.screenshot as screenshot_tool
import poiesis.tools.system.system_info as system_info
import poiesis.tools.system.apps as apps_tool
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.factory import get_llm_client
from poiesis.manager.manager import ManagerAgent
from poiesis.memory import ChromaVectorStore, ConversationStore, MemoryCommandHandler, MemoryService
from poiesis.observability.logging import get_logger, setup_logging
from poiesis.policy.confirmation_manager import ConfirmationManager
from poiesis.policy.policy_engine import PolicyEngine
from poiesis.scheduler.scheduler import PoiesisScheduler
from poiesis.skins import SkinManager, set_skin_manager
from poiesis.tools.system import register_system_tools
from poiesis.tools.tasks import register_task_tools
from poiesis.tools.routines import register_routine_tools
from poiesis.tools.calendar import register_calendar_tools
from poiesis.tools.reminders import register_reminder_tools
from poiesis.tools.email import register_email_tools
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.router import STTRouter
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.tts.factory import get_tts_provider
from poiesis.voice.vad.silero import SileroVAD

logger = get_logger("app.runtime")


class PoiesisApp:
    """
    The central composition root of Poiesis.
    Owns service lifecycles and provides dependency injection across the system.
    """

    def __init__(self, app_settings: Optional[Settings] = None) -> None:
        self.settings = app_settings or settings
        self.is_running = False

        # --- Core Singletons ---
        self.db = Database(self.settings.SQLITE_PATH)
        self.credential_store: CredentialStore = get_credential_store()
        self.event_bus = EventBus()
        self.tool_registry = ToolRegistry()
        register_system_tools(self.tool_registry)
        register_task_tools(self.tool_registry, db=self.db)
        register_routine_tools(self.tool_registry, db=self.db)
        register_calendar_tools(self.tool_registry, db=self.db)
        register_reminder_tools(self.tool_registry, db=self.db)
        register_email_tools(self.tool_registry, db=self.db)
        self.agent_registry = AgentRegistry()
        self.policy = PolicyEngine()
        self.confirmation_manager = ConfirmationManager(event_bus=self.event_bus)
        self.memory = MemoryService(
            db=self.db,
            vector_store=ChromaVectorStore(persist_directory=self.settings.CHROMA_PATH),
        )
        self.conversation_store = ConversationStore(db=self.db)
        self.memory_handler = MemoryCommandHandler(memory_service=self.memory)
        self.scheduler = PoiesisScheduler(
            db=self.db,
            event_bus=self.event_bus,
            notification_handler=self._handle_scheduled_notification,
        )
        self.skin_manager = SkinManager(
            db=self.db,
            app_settings=self.settings,
            event_bus=self.event_bus,
        )
        set_skin_manager(self.skin_manager)

        # --- AI & Hardware Clients (initialized in start) ---
        self.llm: Optional[BaseLLMClient] = None
        self.tts: Optional[BaseTTSProvider] = None
        self.voice_pipeline: Optional[VoicePipeline] = None
        self._manager: Optional[ManagerAgent] = None
        self._organizer: Optional[OrganizerAgent] = None

        # --- Laya Decision Engine (Phase 4) ---
        self._laya_config = load_laya_config()
        self._laya_adapter = OfficialLayaAdapter(self._laya_config)
        self._policy_engine = SafetyPolicyEngine(self._laya_config)

    @property
    def manager(self) -> ManagerAgent:
        """Resolve or initialize the ManagerAgent singleton."""
        if self._manager is None:
            self._organizer = OrganizerAgent(
                llm=self.llm,
                tool_registry=self.tool_registry,
                memory_service=self.memory,
                policy_engine=self.policy,
                confirmation_manager=self.confirmation_manager,
                conversation_store=self.conversation_store,
                skin_manager=self.skin_manager,
            )
            self._manager = ManagerAgent(
                llm=self.llm,
                memory_service=self.memory,
                conversation_store=self.conversation_store,
                agent_registry=self.agent_registry,
                tool_registry=self.tool_registry,
                memory_handler=self.memory_handler,
                organizer=self._organizer,
                skin_manager=self.skin_manager,
                event_bus=self.event_bus,
                laya_adapter=self._laya_adapter,
            )
            if not self.agent_registry.has("organizer"):
                self.agent_registry.register(self._organizer)
            if not self.agent_registry.has("manager"):
                self.agent_registry.register(self._manager)
        if self.llm is not None:
            self._manager.llm = self.llm
            if self._organizer is not None:
                self._organizer.llm = self.llm
        return self._manager

    async def start(
        self,
        enable_voice: bool = True,
        enable_barge_in: Optional[bool] = None,
        debug: bool = False,
        ptt_mode: Optional[bool] = None,
    ) -> None:
        """
        Deterministic startup sequence:
        1. Setup logging
        2. Run database migrations & connect SQLite
        3. Resolve LLM client
        4. Resolve TTS provider
        5. Initialize Voice Pipeline (if enabled)
        """
        if self.is_running:
            return

        logger.info("Starting Poiesis application runtime...")

        # 1. Setup structured logging
        setup_logging(level=self.settings.LOG_LEVEL)

        # 1.5 Bound compute thread pools to prevent CPU exhaustion
        try:
            import torch
            torch.set_num_threads(2)
        except Exception:
            pass

        # 2. Initialize Database & run pending migrations
        logger.info("Initializing database and applying migrations...")
        run_migrations(self.settings.SQLITE_PATH)
        await self.db.connect()

        # 2.5 Initialize Skins
        logger.info("Initializing skin manager...")
        await self.skin_manager.initialize()

        # 2.6 Restore saved LLM configuration from user_config table
        try:
            saved_llm_prov = await self.db.fetch_one("SELECT value FROM user_config WHERE key = 'llm_provider';")
            if saved_llm_prov and saved_llm_prov.get("value"):
                p_val = saved_llm_prov["value"].lower().strip()
                if p_val == "openrouter":
                    self.settings.LLM_PROVIDER = LLMProvider.OPENROUTER
                    saved_key = await self.db.fetch_one("SELECT value FROM user_config WHERE key = 'openrouter_api_key';")
                    if saved_key and saved_key.get("value"):
                        from pydantic import SecretStr
                        self.settings.OPENROUTER_API_KEY = SecretStr(saved_key["value"])
                        if self.credential_store:
                            await self.credential_store.set("OPENROUTER_API_KEY", saved_key["value"])
                    saved_model = await self.db.fetch_one("SELECT value FROM user_config WHERE key = 'openrouter_model';")
                    if saved_model and saved_model.get("value"):
                        self.settings.OPENROUTER_MODEL = saved_model["value"]
                        self.settings.LLM_MODEL = saved_model["value"]
                elif p_val == "cloudflare":
                    self.settings.LLM_PROVIDER = LLMProvider.CLOUDFLARE
                    saved_cf_id = await self.db.fetch_one("SELECT value FROM user_config WHERE key = 'cloudflare_account_id';")
                    if saved_cf_id and saved_cf_id.get("value"):
                        self.settings.CLOUDFLARE_ACCOUNT_ID = saved_cf_id["value"]
                elif p_val == "local":
                    self.settings.LLM_PROVIDER = LLMProvider.LOCAL
        except Exception as exc:
            logger.debug("Could not restore saved LLM configuration from DB", error=str(exc))

        # 3. Resolve LLM client from factory
        logger.info("Initializing LLM client...", provider=self.settings.LLM_PROVIDER.value)
        self.llm = get_llm_client()
        if hasattr(self.llm, "preload"):
            try:
                await self.llm.preload()
            except Exception as e:
                logger.debug("LLM preload skipped", error=str(e))

        # 4. Resolve TTS provider from factory
        logger.info("Initializing TTS provider...")
        self.tts = get_tts_provider()

        # 5. Initialize Voice Pipeline if enabled
        if enable_voice:
            logger.info("Initializing voice capture, VAD, STT, and playback pipeline...")
            capture = AudioCapture()
            project_root = Path(__file__).resolve().parent.parent.parent
            vad_candidates = [
                project_root / "models" / "silero_vad.onnx",
                Path("models/silero_vad.onnx"),
                Path.cwd() / "models" / "silero_vad.onnx",
                Path.cwd().parent / "models" / "silero_vad.onnx",
            ]
            vad_model_path = next((p for p in vad_candidates if p.is_file()), Path("models/silero_vad.onnx"))
            vad = SileroVAD(
                event_bus=self.event_bus,
                model_path=vad_model_path if vad_model_path.is_file() else None,
                threshold=0.50,
                min_speech_ms=64,
            )
            stt = STTRouter(
                mode=self.settings.STT_MODE,
                event_bus=self.event_bus,
                local_primary=self.settings.STT_LOCAL_PRIMARY,
            )
            playback = AudioPlayback()

            barge_in = enable_barge_in if enable_barge_in is not None else self.settings.ENABLE_BARGE_IN
            active_ptt = ptt_mode if ptt_mode is not None else bool(getattr(self.settings, "PTT_MODE", getattr(self.settings, "VOICE_PTT_MODE", False)))

            self.voice_pipeline = VoicePipeline(
                capture=capture,
                vad=vad,
                stt=stt,
                playback=playback,
                tts=self.tts,
                llm=self.llm,
                event_bus=self.event_bus,
                message_handler=self.stream_voice_turn,
                enable_barge_in=barge_in,
                enable_vocal_backchannels=getattr(self.settings, "ENABLE_VOCAL_BACKCHANNELS", True),
                enable_contextual_fillers=getattr(self.settings, "ENABLE_CONTEXTUAL_FILLERS", True),
                enable_aec=getattr(self.settings, "ENABLE_AEC", True),
                skin_manager=self.skin_manager,
                debug=debug,
                ptt_mode=active_ptt,
            )
            await self.voice_pipeline.start()

        # 6. Start memory service sync
        await self.memory.start()

        # 7. Start scheduler and recover jobs (TASK-037, TASK-037A)
        await self.scheduler.start()

        # 8. Background pre-warming (Zero Cold-Start on Turn 1)
        await self._prewarm_subsystems()

        self.is_running = True
        logger.info(" Poiesis runtime started successfully.")

    async def _prewarm_subsystems(self) -> None:
        """
        Pre-warm LLM KV-cache, vector memory embeddings, and agent singletons during boot.
        Eliminates the multi-second first-turn cold-start latency so Turn 1 responds instantly.
        """
        logger.info("Pre-warming subsystems for instantaneous first turn...")
        t0 = time.perf_counter()

        # 1. Warm up Manager & Organizer singletons
        mgr = self.manager

        # 2. Warm up Vector Memory & Embedding model in RAM
        try:
            await self.memory.get_relevant_context("hello")
        except Exception as e:
            logger.debug("Memory warmup skipped", error=str(e))

        # 3. Warm up Laya Classifier forward pass
        try:
            if hasattr(self, "_laya_adapter") and self._laya_adapter:
                await self._laya_adapter.decide("hello", stage=TranscriptStage.FINAL)
        except Exception as e:
            logger.debug("Laya warmup skipped", error=str(e))

        # 4. Warm up LLM KV-cache with system instructions and tools
        if self.llm and hasattr(self.llm, "warmup"):
            try:
                from poiesis.manager.manager import DELEGATE_ORGANIZER_TOOL, SWITCH_SPECIALIST_TOOL
                tools = []
                if self.tool_registry:
                    tools.extend(self.tool_registry.get_schemas("manager"))
                tools.append(DELEGATE_ORGANIZER_TOOL)
                tools.append(SWITCH_SPECIALIST_TOOL)

                await self.llm.warmup(
                    system_prompt=mgr.system_prompt,
                    tools=tools,
                )
            except Exception as e:
                logger.debug("LLM KV-cache warmup skipped", error=str(e))

        # 5. Pre-warm contextual thinking fillers in RAM for instant playback (<2ms)
        if self.voice_pipeline and hasattr(self.voice_pipeline, "filler_manager") and self.voice_pipeline.filler_manager and self.tts:
            try:
                mgr_voice_id = None
                if self.skin_manager:
                    skin = self.skin_manager.get_active_skin("manager")
                    if skin:
                        mgr_voice_id = skin.voice_id
                await self.voice_pipeline.filler_manager.prewarm_fillers(self.tts, voice_id=mgr_voice_id)
            except Exception as e:
                logger.debug("Filler prewarm skipped", error=str(e))

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info("Subsystem pre-warming complete", elapsed_ms=elapsed_ms)

    async def start_ptt_recording(self) -> None:
        """Trigger start of Push-to-Talk speech recording."""
        if self.voice_pipeline:
            await self.voice_pipeline.start_ptt_recording()

    async def stop_ptt_recording(self) -> None:
        """Trigger stop of Push-to-Talk speech recording and finalize STT."""
        if self.voice_pipeline:
            await self.voice_pipeline.stop_ptt_recording()


    async def _handle_scheduled_notification(self, text: str) -> None:
        """Forward scheduled notification speech to the voice pipeline speaker or console."""
        if self.voice_pipeline and hasattr(self.voice_pipeline, "speak_notification"):
            await self.voice_pipeline.speak_notification(text)
        else:
            print(f"\n🔔 [NOTIFICATION] {text}\nYou > ", end="", flush=True)

    async def shutdown(self) -> None:
        """
        Graceful shutdown:
        1. Always unload local LLM from GPU VRAM and purge PyTorch CUDA cache.
        2. Close Laya classifier.
        3. Stop voice pipeline, scheduler, memory sync, and database.
        4. Clear registries and event bus.
        """
        logger.info("Initiating graceful shutdown...")

        # 1. Unload local LLM from GPU VRAM
        if self.llm and hasattr(self.llm, "unload"):
            try:
                await asyncio.shield(self.llm.unload())
            except Exception as e:
                logger.debug("LLM unload failed during shutdown", error=str(e))
                if hasattr(self.llm, "unload_sync"):
                    self.llm.unload_sync()

        # 2. Close Laya adapter and clear GPU VRAM cache
        if hasattr(self, "_laya_adapter") and self._laya_adapter and hasattr(self._laya_adapter, "close"):
            try:
                self._laya_adapter.close()
            except Exception as e:
                logger.debug("Laya close skipped", error=str(e))
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

        # 3. Stop scheduler
        try:
            await self.scheduler.stop()
        except Exception as e:
            logger.debug("Scheduler stop error", error=str(e))

        # 4. Stop voice pipeline
        if self.voice_pipeline:
            try:
                await self.voice_pipeline.stop()
            except Exception as e:
                logger.debug("Voice pipeline stop error", error=str(e))
            self.voice_pipeline = None

        # 5. Stop memory sync
        try:
            await self.memory.stop()
        except Exception as e:
            logger.debug("Memory stop error", error=str(e))

        # 6. Disconnect database
        try:
            await self.db.disconnect()
        except Exception as e:
            logger.debug("Database disconnect error", error=str(e))

        # 7. Clear event bus and registries
        self.event_bus.clear()
        self.agent_registry.clear()
        self.tool_registry.clear()
        self._manager = None
        self._organizer = None

        self.is_running = False
        logger.info("✨ Poiesis runtime stopped cleanly.")

    async def stream_voice_turn(self, user_text: str, context: ExecutionContext) -> AsyncIterator[str]:
        """
        Handler invoked by the voice pipeline to stream agent reasoning tokens.
        Routes through process_text for direct executions/policy, and streams tokens
        via ManagerAgent.stream for generative responses.
        """
        ctx = context or ExecutionContext()
        msg = Message(role=Role.USER, content=user_text)

        # 0. Intercept pending confirmation response
        if self.confirmation_manager.is_waiting():
            conf_res = self.confirmation_manager.handle_input(msg.content)
            if conf_res:
                reply = "Confirmed. Proceeding." if conf_res.confirmed else "Cancelled. The action will not be performed."
                yield reply
                return

        # 1. Enforce Policy Layer
        policy_res = await self.policy.evaluate_request(msg, context=ctx)
        if not policy_res.allowed:
            logger.warning("Voice text request denied by policy", reason=policy_res.reason, text=msg.content[:80])
            yield policy_res.reason or "I cannot fulfill this request due to system policy."
            return

        # 2. Check Laya fast-path direct execution
        if self.settings.ENABLE_LAYA_ROUTER and hasattr(self, "_laya_adapter") and self._laya_adapter:
            try:
                t_laya_0 = time.perf_counter()
                decision = await self._laya_adapter.decide(
                    transcript=msg.content,
                    stage=TranscriptStage.FINAL,
                    turn_id=ctx.request_id,
                )
                laya_ms = round((time.perf_counter() - t_laya_0) * 1000, 2)
                ctx.metadata["laya_latency_ms"] = laya_ms
                ctx.metadata["laya_decision"] = decision

                if self._policy_engine.can_execute_direct(decision):
                    resp = await self.process_text(user_text, context=ctx)
                    if resp and resp.content:
                        yield resp.content
                    return
            except Exception as laya_err:
                logger.debug("Laya fast-path evaluation skipped in stream_voice_turn: %s", laya_err)

        # 3. True Token Streaming via ManagerAgent.stream
        if self.manager and hasattr(self.manager, "stream"):
            async for chunk in self.manager.stream(msg, context=ctx):
                yield chunk
        else:
            response = await self.process_text(user_text, context=context)
            if response and response.content:
                yield response.content

    async def process_text(
        self,
        input_data: Union[str, Message],
        context: Optional[ExecutionContext] = None,
    ) -> Response:
        """
        Unified handler for processing text queries (used by TextREPL & API).
        Enforces policy layer evaluation before invoking the LLM.
        """
        ctx = context or ExecutionContext()
        if hasattr(self, "settings") and self.settings:
            ctx.privacy_mode = self.settings.PRIVACY_MODE
        if not ctx.current_skin or ctx.current_skin == "kairo":
            active_skin = self.skin_manager.get_active_skin(ctx.current_agent)
            ctx.current_skin = active_skin.id
        if isinstance(input_data, Message):
            msg = input_data
        else:
            msg = Message(role=Role.USER, content=str(input_data))

        # 0. Intercept pending confirmation response
        if self.confirmation_manager.is_waiting():
            conf_res = self.confirmation_manager.handle_input(msg.content)
            if conf_res:
                reply = "Confirmed. Proceeding." if conf_res.confirmed else "Cancelled. The action will not be performed."
                return Response(
                    content=reply,
                    agent_name="confirmation",
                )

        # 1. Enforce Policy Layer
        policy_res = await self.policy.evaluate_request(msg, context=ctx)
        if not policy_res.allowed:
            logger.warning("Text request denied by policy", reason=policy_res.reason, text=msg.content[:80])
            return Response(
                content=policy_res.reason or "I cannot fulfill this request due to system policy.",
                agent_name="policy",
            )

        # 2. Check Laya fast-path direct execution (Phase 4)
        if self.settings.ENABLE_LAYA_ROUTER:
            try:
                t_laya_0 = time.perf_counter()
                decision = await self._laya_adapter.decide(
                    transcript=msg.content,
                    stage=TranscriptStage.FINAL,
                    turn_id=ctx.request_id,
                )
                laya_ms = round((time.perf_counter() - t_laya_0) * 1000, 2)
                ctx.metadata["laya_latency_ms"] = laya_ms
                ctx.metadata["laya_decision"] = decision
                logger.info(
                    "Laya classified text input",
                    route=decision.route.value,
                    action=decision.action.value,
                    safe=decision.is_safe_direct_execution,
                    conf=round(decision.route_confidence, 2),
                    latency_ms=laya_ms,
                )

                # Trigger thinking filler or vocal backchannel for non-direct agent operations
                if (
                    self.voice_pipeline
                    and hasattr(self.voice_pipeline, "filler_manager")
                    and self.voice_pipeline.filler_manager
                    and decision.filler_action != FillerChoice.NONE
                    and not self._policy_engine.can_execute_direct(decision)
                ):
                    voice_id = None
                    if self.skin_manager:
                        skin = self.skin_manager.get_active_skin(ctx.current_agent)
                        if skin:
                            voice_id = skin.voice_id
                    asyncio.create_task(
                        self.voice_pipeline.filler_manager.handle_laya_filler(
                            decision.filler_action,
                            action_name=decision.action.value,
                            turn_id=ctx.request_id,
                            voice_id=voice_id,
                        )
                    )

                if self._policy_engine.can_execute_direct(decision):
                    import re
                    content_lower = msg.content.lower().strip()

                    if decision.action == IntentAction.GET_VOLUME:
                        vol = volume_tool.get_volume()
                        return Response(content=f"Current volume is {vol}%.", agent_name="system")

                    elif decision.action == IntentAction.GET_BRIGHTNESS:
                        b = brightness_tool.get_brightness()
                        return Response(content=f"Current brightness is {b}%.", agent_name="system")

                    elif decision.action == IntentAction.MUTE_AUDIO:
                        if "unmute" in content_lower:
                            volume_tool.unmute()
                            return Response(content="Audio unmuted.", agent_name="system")
                        else:
                            volume_tool.mute()
                            return Response(content="Audio muted.", agent_name="system")

                    elif decision.action == IntentAction.SET_VOLUME:
                        digits = re.findall(r"\d+", content_lower)
                        is_decrease = any(w in content_lower for w in ["quieter", "lower", "decrease", "down"])
                        is_increase = any(w in content_lower for w in ["louder", "raise", "increase", "up"])
                        has_to_target = bool(re.search(r"\bto\b", content_lower) or "set" in content_lower)

                        if digits and (has_to_target or (not is_decrease and not is_increase)):
                            vol = volume_tool.set_volume(int(digits[0]))
                        elif digits and is_decrease:
                            vol = volume_tool.adjust_volume(-int(digits[0]))
                        elif digits and is_increase:
                            vol = volume_tool.adjust_volume(int(digits[0]))
                        elif is_increase:
                            vol = volume_tool.adjust_volume(15)
                        elif is_decrease:
                            vol = volume_tool.adjust_volume(-15)
                        else:
                            vol = volume_tool.get_volume()
                            return Response(content=f"Current volume is {vol}%.", agent_name="system")
                        return Response(content=f"Volume set to {vol}%.", agent_name="system")

                    elif decision.action == IntentAction.SET_BRIGHTNESS:
                        digits = re.findall(r"\d+", content_lower)
                        is_decrease = any(w in content_lower for w in ["dim", "dimmer", "lower", "decrease", "darker", "down"])
                        is_increase = any(w in content_lower for w in ["bright", "brighter", "raise", "increase", "up"])
                        has_to_target = bool(re.search(r"\bto\b", content_lower) or "set" in content_lower)

                        if digits and (has_to_target or (not is_decrease and not is_increase)):
                            b = brightness_tool.set_brightness(int(digits[0]))
                        elif digits and is_decrease:
                            b = brightness_tool.adjust_brightness(-int(digits[0]))
                        elif digits and is_increase:
                            b = brightness_tool.adjust_brightness(int(digits[0]))
                        elif is_increase:
                            b = brightness_tool.adjust_brightness(15)
                        elif is_decrease:
                            b = brightness_tool.adjust_brightness(-15)
                        else:
                            b = brightness_tool.get_brightness()
                            return Response(content=f"Current brightness is {b}%.", agent_name="system")
                        return Response(content=f"Brightness set to {b}%.", agent_name="system")

                    elif decision.action == IntentAction.TAKE_SCREENSHOT:
                        screenshot_tool.take_screenshot()
                        return Response(content="Screenshot captured successfully.", agent_name="system")

                    elif decision.action == IntentAction.OPEN_APP:
                        m = re.search(r"\b(?:open|launch|start)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", content_lower)
                        app_name = m.group(1).lower() if m else ""
                        if not app_name or app_name in ["the", "a", "an", "app", "application"]:
                            for candidate in ["firefox", "chrome", "google-chrome", "browser", "terminal", "spotify", "code", "vscode", "calculator"]:
                                if candidate in content_lower:
                                    app_name = candidate
                                    break
                        if app_name:
                            try:
                                apps_tool.open_application(app_name)
                                return Response(content=f"Opened {app_name}.", agent_name="system")
                            except FileNotFoundError:
                                return Response(content=f"Could not open {app_name} because it is not installed.", agent_name="system")
                            except ValueError as val_err:
                                return Response(content=str(val_err), agent_name="system")
                            except Exception as app_err:
                                return Response(content=f"Could not open {app_name}: {app_err}", agent_name="system")

                    elif decision.action == IntentAction.CLOSE_APP:
                        m = re.search(r"\b(?:close|quit|kill|terminate|exit)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", content_lower)
                        app_name = m.group(1).lower() if m else ""
                        if not app_name or app_name in ["the", "a", "an", "app", "application"]:
                            for candidate in ["firefox", "chrome", "google-chrome", "browser", "terminal", "spotify", "code", "vscode", "calculator"]:
                                if candidate in content_lower:
                                    app_name = candidate
                                    break
                        if app_name:
                            try:
                                closed = apps_tool.close_application(app_name)
                                if closed:
                                    return Response(content=f"Closed {app_name}.", agent_name="system")
                                else:
                                    return Response(content=f"{app_name.capitalize()} is not currently running.", agent_name="system")
                            except ValueError as val_err:
                                return Response(content=str(val_err), agent_name="system")
                            except Exception as app_err:
                                return Response(content=f"Could not close {app_name}: {app_err}", agent_name="system")

                    elif decision.action == IntentAction.SYSTEM_STATUS:
                        if "battery" in content_lower:
                            stat = system_info.get_battery_status()
                            pct = stat.get("percentage", stat.get("percent", 0))
                            state = stat.get("status", stat.get("state", "Discharging"))
                            return Response(content=f"Battery is at {pct}% ({state}).", agent_name="system")
                        elif "wifi" in content_lower or "network" in content_lower:
                            stat = system_info.get_wifi_status()
                            ssid = stat.get("ssid", "unknown")
                            connected = stat.get("connected", False)
                            reply = f"Connected to WiFi network '{ssid}'." if connected else "WiFi is disconnected."
                            return Response(content=reply, agent_name="system")
                        elif "bluetooth" in content_lower:
                            stat = system_info.get_bluetooth_status()
                            pwr = stat.get("enabled", stat.get("powered", False))
                            reply = "Bluetooth is active." if pwr else "Bluetooth is disabled or blocked."
                            return Response(content=reply, agent_name="system")
                        else:
                            stat = system_info.get_system_info()
                            bat = stat.get("battery", {})
                            wifi = stat.get("wifi", {})
                            bat_pct = bat.get("percentage", 0)
                            wifi_str = f"connected to '{wifi.get('ssid')}'" if wifi.get("connected") and wifi.get("ssid") else "offline"
                            return Response(content=f"System: {stat.get('os', 'Linux')}. Battery: {bat_pct}%. WiFi: {wifi_str}.", agent_name="system")

                    elif decision.action == IntentAction.CANCEL_TURN:
                        if self.voice_pipeline and hasattr(self.voice_pipeline, "playback"):
                            self.voice_pipeline.playback.stop()
                        return Response(content="", agent_name="system")
            except Exception as laya_err:
                logger.debug("Laya fast-path evaluation skipped: %s", laya_err)

        if not self.llm:
            raise RuntimeError("LLM client not initialized.")

        # 3. Process via ManagerAgent (Kairo) with graceful fallback
        try:
            return await self.manager.run(msg, context=ctx)
        except Exception as exc:
            log_failure(logger, "Error processing text request", exc=exc)
            if is_network_error(exc):
                return Response(content=format_network_failure_message(), agent_name="manager")
            elif isinstance(exc, ToolError):
                return Response(content=format_tool_failure_message("request", exc), agent_name="manager")
            else:
                return Response(content=format_llm_provider_failure_message(), agent_name="manager")
