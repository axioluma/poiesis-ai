"""
Unit tests for Skin System (TASK-039).
Verifies skin models, DB loading, active skin resolution, dynamic switching, prompt prepending, and voice routing.
"""
from pathlib import Path
import pytest
from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SkinChanged
from poiesis.core.message import Message, Response, Role
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.manager.manager import ManagerAgent
from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.skins.loader import DEFAULT_SKINS, load_default_skins, load_skins_from_db, seed_default_skins
from poiesis.skins.manager import SkinManager
from poiesis.skins.skin import Skin
from poiesis.voice.tts.base import BaseTTSProvider


class DummyLLM(BaseLLMClient):
    """Stub LLM returning fixed response."""
    def __init__(self, reply: str = "Test response.") -> None:
        self.reply = reply
        self.last_messages = []

    async def generate(self, messages, tools=None, context=None, **kwargs):
        self.last_messages = messages
        return LLMResponse(content=self.reply, tool_calls=[])

    async def stream(self, messages, tools=None, context=None, **kwargs):
        self.last_messages = messages
        yield self.reply

    async def generate_structured(self, messages, schema, context=None, **kwargs):
        self.last_messages = messages
        return schema()


def test_skin_model_attributes_and_aliases():
    """Verify Skin model initialization, field validation, and database aliases."""
    skin = Skin(
        id="kairo",
        name="Kairo",
        agent_type="manager",
        voice_id="aura-asteria-en",
        personality_prompt="Calm executive manager.",
        accent_color="#4A9EFF",
        avatar_path="assets/avatars/kairo.png",
    )
    assert skin.id == "kairo"
    assert skin.name == "Kairo"
    assert skin.agent_type == "manager"
    assert skin.voice_id == "aura-asteria-en"
    assert skin.personality_prompt == "Calm executive manager."
    assert skin.personality_description == "Calm executive manager."
    assert skin.accent_color == "#4A9EFF"
    assert skin.avatar_path == "assets/avatars/kairo.png"
    assert skin.is_active is True

    # Test loading from SQLite row representation using personality_description
    row = {
        "id": "kooki",
        "name": "Kooki",
        "agent_type": "organizer",
        "voice_id": "aura-luna-en",
        "personality_description": "Organized and encouraging specialist.",
        "accent_color": "#A78BFA",
        "avatar_path": None,
        "is_active": 1,
    }
    from_db = Skin.from_row(row)
    assert from_db.id == "kooki"
    assert from_db.personality_prompt == "Organized and encouraging specialist."
    record = from_db.to_record()
    assert record["personality_description"] == "Organized and encouraging specialist."
    assert record["is_active"] == 1


@pytest.mark.asyncio
async def test_skin_loader_db_integration(tmp_path: Path):
    """Verify loading skins from SQLite and seeding default skins if absent."""
    db_path = tmp_path / "test_skins.db"
    run_migrations(db_path)
    db = Database(db_path)
    await db.connect()

    try:
        skins = await load_skins_from_db(db)
        assert len(skins) >= 2
        skin_ids = [s.id for s in skins]
        assert "kairo" in skin_ids
        assert "kooki" in skin_ids

        # Verify default manifest returns copies
        defaults = load_default_skins()
        assert len(defaults) == 2
        assert {d.id for d in defaults} == {"kairo", "kooki"}
    finally:
        await db.disconnect()


def test_skin_manager_defaults():
    """Verify SkinManager default active skins matching app config pointers."""
    manager = SkinManager()
    mgr_skin = manager.get_active_skin("manager")
    assert mgr_skin.id == "kairo"
    assert mgr_skin.name == "Kairo"
    assert mgr_skin.voice_id == "aura-asteria-en"
    assert mgr_skin.accent_color == "#4A9EFF"

    org_skin = manager.get_active_skin("organizer")
    assert org_skin.id == "kooki"
    assert org_skin.name == "Kooki"
    assert org_skin.voice_id == "aura-luna-en"
    assert org_skin.accent_color == "#A78BFA"

    # List registered skins
    all_skins = manager.list_skins()
    assert len(all_skins) >= 2
    mgr_skins = manager.list_skins(agent_type="manager")
    assert all(s.agent_type == "manager" for s in mgr_skins)


@pytest.mark.asyncio
async def test_skin_manager_register_and_switch_dynamically():
    """
    Acceptance Criteria (TASK-039):
    - Registering a new skin definition record does not require modifying app config.py or agent classes.
    - Dynamically switching active skin updates voice_id, personality_prompt, and emits SkinChanged event.
    """
    event_bus = EventBus()
    received_events = []

    async def on_skin_changed(event: SkinChanged):
        received_events.append(event)

    event_bus.subscribe(SkinChanged, on_skin_changed)

    manager = SkinManager(event_bus=event_bus)

    # Register custom manager skin 'atlas'
    custom_skin = Skin(
        id="atlas",
        name="Atlas",
        agent_type="manager",
        voice_id="aura-orpheus-en",
        personality_prompt="Authoritative and analytical chief advisor.",
        accent_color="#10B981",
        avatar_path="assets/avatars/atlas.png",
    )
    manager.register_skin(custom_skin)

    assert manager.get_skin("atlas") is not None

    # Dynamically activate 'atlas'
    activated = await manager.set_active_skin("manager", "atlas")
    assert activated.id == "atlas"
    assert manager.get_active_skin("manager").id == "atlas"
    assert manager.get_active_skin("manager").voice_id == "aura-orpheus-en"

    # Verify SkinChanged event was emitted
    assert len(received_events) == 1
    ev = received_events[0]
    assert ev.skin_id == "atlas"
    assert ev.name == "Atlas"
    assert ev.voice_id == "aura-orpheus-en"
    assert ev.accent_color == "#10B981"


def test_apply_skin_to_prompt():
    """
    Acceptance Criteria (TASK-039):
    - The skin's personality_prompt is prepended to the agent's system prompt.
    """
    skin_manager = SkinManager()
    base_prompt = "You are Poiesis. Answer queries concisely."
    kairo_skin = skin_manager.get_active_skin("manager")

    assembled = skin_manager.apply_skin_to_prompt(kairo_skin, base_prompt)
    assert kairo_skin.personality_prompt in assembled
    assert base_prompt in assembled
    assert assembled.startswith(kairo_skin.personality_prompt)


@pytest.mark.asyncio
async def test_manager_agent_uses_skin_and_switches_dynamically():
    """Verify ManagerAgent respects active skin, persona prepending, and identity inquiries."""
    skin_manager = SkinManager()
    llm = DummyLLM(reply="I am ready to assist.")
    manager_agent = ManagerAgent(llm=llm, skin_manager=skin_manager)

    ctx = ExecutionContext()

    # 1. Identity inquiry with default Kairo skin
    resp1 = await manager_agent.run(Message(role=Role.USER, content="Who are you?"), context=ctx)
    assert "Kairo" in resp1.content
    assert ctx.current_skin == "kairo"

    # 2. General inquiry — check LLM system prompt has Kairo's persona prepended
    await manager_agent.run(Message(role=Role.USER, content="Hello there"), context=ctx)
    system_msg = next(m for m in llm.last_messages if m.role == Role.SYSTEM)
    assert skin_manager.get_active_skin("manager").personality_prompt in system_msg.content

    # 3. Register and switch to 'atlas' skin dynamically
    atlas = Skin(
        id="atlas",
        name="Atlas",
        agent_type="manager",
        voice_id="aura-orpheus-en",
        personality_prompt="Authoritative executive strategist.",
        accent_color="#10B981",
    )
    skin_manager.register_skin(atlas)
    await skin_manager.set_active_skin("manager", "atlas")

    # 4. Identity inquiry now reflects Atlas
    ctx_atlas = ExecutionContext()
    resp_atlas = await manager_agent.run(Message(role=Role.USER, content="What is your name?"), context=ctx_atlas)
    assert "Atlas" in resp_atlas.content
    assert ctx_atlas.current_skin == "atlas"

    # 5. LLM prompt now has Atlas's persona prepended
    await manager_agent.run(Message(role=Role.USER, content="Give me a briefing"), context=ctx_atlas)
    system_msg_atlas = next(m for m in llm.last_messages if m.role == Role.SYSTEM)
    assert "Authoritative executive strategist." in system_msg_atlas.content


@pytest.mark.asyncio
async def test_organizer_agent_uses_skin_and_identifies_properly():
    """Verify OrganizerAgent respects active organizer skin and prepends persona."""
    skin_manager = SkinManager()
    llm = DummyLLM(reply="Task list is clear.")
    organizer_agent = OrganizerAgent(llm=llm, skin_manager=skin_manager)

    ctx = ExecutionContext()
    res = await organizer_agent.run(Message(role=Role.USER, content="List my tasks"), context=ctx)
    assert ctx.current_skin == "kooki"
    assert res.agent_name == "kooki"

    # Verify persona prompt prepended to system message
    system_msg = next(m for m in llm.last_messages if m.role == Role.SYSTEM)
    kooki_skin = skin_manager.get_active_skin("organizer")
    assert kooki_skin.personality_prompt in system_msg.content


@pytest.mark.asyncio
async def test_manager_specialist_switch_syncs_skin():
    """Verify switching between Manager and Organizer specialist updates current_skin."""
    skin_manager = SkinManager()
    llm = DummyLLM(reply="Done.")
    manager_agent = ManagerAgent(llm=llm, skin_manager=skin_manager)

    ctx = ExecutionContext()
    # Explicit switch to Organizer
    res_switch = await manager_agent.run(Message(role=Role.USER, content="Switch to Organizer"), context=ctx)
    assert manager_agent.current_mode == "organizer"
    assert ctx.current_agent == "organizer"
    assert ctx.current_skin == "kooki"
    assert "Kooki" in res_switch.content

    # Switch back to Manager
    res_back = await manager_agent.run(Message(role=Role.USER, content="Thanks"), context=ctx)
    assert manager_agent.current_mode == "manager"
    assert ctx.current_agent == "manager"
    assert ctx.current_skin == "kairo"


class VoiceSpyTTS(BaseTTSProvider):
    """Spy TTS provider recording voice_id passed during stream synthesis."""

    def __init__(self) -> None:
        self.recorded_voice_ids = []
        self.recorded_texts = []

    async def synthesize(self, text: str, voice_id=None) -> bytes:
        self.recorded_voice_ids.append(voice_id)
        return b"\x00" * 32

    async def stream_synthesize(self, text: str, voice_id=None, context=None):
        self.recorded_voice_ids.append(voice_id)
        self.recorded_texts.append(text)
        yield b"\x00" * 32


@pytest.mark.asyncio
async def test_voice_pipeline_routes_voice_id_per_skin():
    """
    Acceptance Criteria (TASK-039):
    - When in Manager mode, TTS uses Kairo's voice_id (or active manager skin voice_id).
    - When in Organizer mode, TTS uses Kooki's voice_id.
    - Dynamically switching active skin passes the new voice_id to TTS.
    """
    from poiesis.voice.audio import AudioCapture, AudioPlayback
    from poiesis.voice.pipeline import VoicePipeline
    from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
    from poiesis.voice.vad.silero import SileroVAD

    skin_manager = SkinManager()
    tts_spy = VoiceSpyTTS()
    bus = EventBus()

    pipeline = VoicePipeline(
        capture=AudioCapture(),
        vad=SileroVAD(),
        stt=DeepgramStreamingSTT(api_key="mock"),
        playback=AudioPlayback(),
        tts=tts_spy,
        event_bus=bus,
        skin_manager=skin_manager,
    )

    # 1. Speak sentence with Manager (Kairo) context
    ctx_mgr = ExecutionContext(current_agent="manager", current_skin="kairo")
    await pipeline._speak_sentence("Hello from Kairo.", context=ctx_mgr)
    assert tts_spy.recorded_voice_ids[-1] == "aura-asteria-en"

    # 2. Speak sentence with Organizer (Kooki) context
    ctx_org = ExecutionContext(current_agent="organizer", current_skin="kooki")
    await pipeline._speak_sentence("Tasks updated.", context=ctx_org)
    assert tts_spy.recorded_voice_ids[-1] == "aura-luna-en"

    # 3. Register custom skin with custom voice_id and speak
    custom = Skin(
        id="vesper",
        name="Vesper",
        agent_type="manager",
        voice_id="aura-orpheus-en",
        personality_prompt="Sophisticated advisor.",
    )
    skin_manager.register_skin(custom)
    ctx_custom = ExecutionContext(current_agent="manager", current_skin="vesper")
    await pipeline._speak_sentence("Good evening.", context=ctx_custom)
    assert tts_spy.recorded_voice_ids[-1] == "aura-orpheus-en"
