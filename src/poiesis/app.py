"""
Composition Root and Application Runtime for Poiesis.
Coordinates initialization, dependency wiring, and graceful shutdown in a deterministic order.
"""
import asyncio
from pathlib import Path
from typing import AsyncIterator, Optional, Union
from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.config import Settings, settings
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.event_bus import EventBus
from poiesis.core.message import Message, Response, Role
from poiesis.core.tool_registry import ToolRegistry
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
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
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

    async def start(self, enable_voice: bool = True, enable_barge_in: Optional[bool] = None) -> None:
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

        # 2. Initialize Database & run pending migrations
        logger.info("Initializing database and applying migrations...")
        run_migrations(self.settings.SQLITE_PATH)
        await self.db.connect()

        # 2.5 Initialize Skins
        logger.info("Initializing skin manager...")
        await self.skin_manager.initialize()

        # 3. Resolve LLM client from factory
        logger.info("Initializing LLM client...", provider=self.settings.LLM_PROVIDER.value)
        self.llm = get_llm_client()

        # 4. Resolve TTS provider from factory
        logger.info("Initializing TTS provider...")
        self.tts = get_tts_provider()

        # 5. Initialize Voice Pipeline if enabled
        if enable_voice:
            logger.info("Initializing voice capture, VAD, STT, and playback pipeline...")
            capture = AudioCapture()
            vad_model_path = Path("models/silero_vad.onnx")
            vad = SileroVAD(
                event_bus=self.event_bus,
                model_path=vad_model_path if vad_model_path.exists() else None,
            )
            stt = DeepgramStreamingSTT(event_bus=self.event_bus)
            playback = AudioPlayback()

            barge_in = enable_barge_in if enable_barge_in is not None else self.settings.ENABLE_BARGE_IN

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
                skin_manager=self.skin_manager,
            )
            await self.voice_pipeline.start()

        # 6. Start memory service sync
        await self.memory.start()

        # 7. Start scheduler and recover jobs (TASK-037, TASK-037A)
        await self.scheduler.start()

        self.is_running = True
        logger.info("✨ Poiesis runtime started successfully.")

    async def _handle_scheduled_notification(self, text: str) -> None:
        """Forward scheduled notification speech to the voice pipeline speaker or console."""
        if self.voice_pipeline and hasattr(self.voice_pipeline, "speak_notification"):
            await self.voice_pipeline.speak_notification(text)
        else:
            print(f"\n🔔 [NOTIFICATION] {text}\nYou > ", end="", flush=True)

    async def shutdown(self) -> None:
        """
        Graceful shutdown in reverse order:
        1. Stop scheduler
        2. Stop voice pipeline & audio streams
        3. Stop memory sync
        4. Disconnect database
        5. Clear registries & event bus
        """
        if not self.is_running:
            return

        logger.info("Initiating graceful shutdown...")

        # 1. Stop scheduler
        await self.scheduler.stop()

        # 2. Stop voice pipeline
        if self.voice_pipeline:
            await self.voice_pipeline.stop()
            self.voice_pipeline = None

        # 3. Stop memory sync
        await self.memory.stop()

        # 4. Disconnect database
        await self.db.disconnect()

        # 5. Clear event bus and registries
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
        Enforces policy layer evaluation before invoking the LLM.
        """
        # 0. Intercept pending confirmation response
        if self.confirmation_manager.is_waiting():
            conf_res = self.confirmation_manager.handle_input(user_text)
            if conf_res:
                reply = "Confirmed. Proceeding." if conf_res.confirmed else "Cancelled. The action will not be performed."
                yield reply
                return

        if not self.llm:
            raise RuntimeError("LLM client not initialized.")

        if context and hasattr(self, "settings") and self.settings:
            context.privacy_mode = self.settings.PRIVACY_MODE

        msg = Message(role=Role.USER, content=user_text)

        # 1. Enforce Policy Layer
        policy_res = await self.policy.evaluate_request(msg, context=context)
        if not policy_res.allowed:
            logger.warning("Voice request denied by policy", reason=policy_res.reason, text=user_text[:80])
            yield policy_res.reason or "I cannot fulfill this request due to system policy."
            return

        # 1.5 Handle direct memory commands without delegation (TASK-025)
        if self.memory_handler.is_memory_command(user_text):
            response_text = await self.memory_handler.handle_command(user_text)
            if response_text:
                await self.conversation_store.save_turn(msg, session_id=context.session_id)
                asst_msg = Message(role=Role.ASSISTANT, content=response_text)
                await self.conversation_store.save_turn(asst_msg, session_id=context.session_id)
                yield response_text
                return

        tools = self.tool_registry.get_schemas(context.current_agent)

        # 2. Assemble Prompt with Persona, Recent Turns, and Retrieved Memory Context (< 2,500 tokens budget)
        active_skin = self.skin_manager.get_active_skin(context.current_agent)
        context.current_skin = active_skin.id
        base_prompt = (
            "You are Poiesis, a voice-first personal execution assistant. "
            "Respond concisely, directly, and naturally. Never lecture or claim to be a generic large language model."
        )
        system_prompt = self.skin_manager.apply_skin_to_prompt(active_skin, base_prompt)
        recent_turns = await self.conversation_store.get_recent_turns(
            max_tokens=800,
            session_id=context.session_id,
        )
        memory_ctx = await self.memory.get_relevant_context(user_text)
        assembled_messages = self.memory.assemble_prompt(
            system_prompt=system_prompt,
            tools_schema=tools,
            recent_turns=recent_turns,
            memory_context=memory_ctx,
            user_message=user_text,
        )

        # Save user turn to SQLite audit store
        await self.conversation_store.save_turn(msg, session_id=context.session_id)

        tokens: List[str] = []
        async for token in self.llm.stream(assembled_messages, context=context):
            tokens.append(token)
            yield token

        # Save assistant turn to SQLite audit store
        asst_msg = Message(role=Role.ASSISTANT, content="".join(tokens))
        await self.conversation_store.save_turn(asst_msg, session_id=context.session_id)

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

        if not self.llm:
            raise RuntimeError("LLM client not initialized.")

        # 2. Process via ManagerAgent (Kairo)
        return await self.manager.run(msg, context=ctx)
