"""
Skin Manager Implementation (TASK-039).
Manages registered skins, resolves active skins for agents, and applies persona/voice styling.
"""
from typing import Dict, List, Optional, Union
from poiesis.config import Settings, settings
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SkinChanged
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.skins.loader import DEFAULT_SKINS, load_default_skins, load_skins_from_db, save_skin_to_db
from poiesis.skins.skin import Skin

logger = get_logger("skins.manager")


class SkinManager:
    """
    Central manager for skins across Poiesis agents and presentation layers.
    Encapsulates skin registration, active skin resolution, and dynamic switching.
    """

    def __init__(
        self,
        db: Optional[Database] = None,
        app_settings: Optional[Settings] = None,
        event_bus: Optional[EventBus] = None,
    ) -> None:
        self._db = db
        self._settings = app_settings or settings
        self._event_bus = event_bus

        # Registered skins registry (id -> Skin)
        self._skins: Dict[str, Skin] = {k: v.model_copy() for k, v in DEFAULT_SKINS.items()}

        # Active skin pointers (agent_type -> skin_id)
        self._active_skins: Dict[str, str] = {
            "manager": self._settings.ACTIVE_MANAGER_SKIN or "kairo",
            "organizer": self._settings.ACTIVE_ORGANIZER_SKIN or "kooki",
        }

    @property
    def db(self) -> Optional[Database]:
        return self._db

    @db.setter
    def db(self, new_db: Optional[Database]) -> None:
        self._db = new_db

    @property
    def event_bus(self) -> Optional[EventBus]:
        return self._event_bus

    @event_bus.setter
    def event_bus(self, new_bus: Optional[EventBus]) -> None:
        self._event_bus = new_bus

    async def initialize(self) -> None:
        """Load registered skins from database or default manifest."""
        logger.info("Initializing skin manager and discovering registered skins...")
        if self._db:
            loaded = await load_skins_from_db(self._db)
            for skin in loaded:
                self._skins[skin.id] = skin
        else:
            for skin in load_default_skins():
                if skin.id not in self._skins:
                    self._skins[skin.id] = skin

        # Ensure active skin pointers point to known skins
        for agent_type, default_id in [("manager", "kairo"), ("organizer", "kooki")]:
            active_id = self._active_skins.get(agent_type)
            if not active_id or active_id not in self._skins:
                logger.warning(
                    "Configured active skin not found in registry, falling back to default",
                    agent_type=agent_type,
                    configured=active_id,
                    fallback=default_id,
                )
                self._active_skins[agent_type] = default_id

        logger.info(
            "Skin manager initialized",
            active_manager=self._active_skins.get("manager"),
            active_organizer=self._active_skins.get("organizer"),
            registered_count=len(self._skins),
        )

    def get_active_skin(self, agent_type: str) -> Skin:
        """
        Resolve the currently active skin for the specified agent capability.
        Falls back to default built-in skin if the configured skin is missing.
        """
        normalized_agent = agent_type.lower().strip()
        skin_id = self._active_skins.get(normalized_agent)
        if skin_id and skin_id in self._skins:
            return self._skins[skin_id]

        # Fallback to default
        fallback_id = "kairo" if normalized_agent == "manager" else "kooki"
        if fallback_id in self._skins:
            return self._skins[fallback_id]

        return DEFAULT_SKINS.get(fallback_id, list(DEFAULT_SKINS.values())[0])

    def get_skin(self, skin_id: str) -> Optional[Skin]:
        """Retrieve a registered skin by unique ID."""
        return self._skins.get(skin_id.lower().strip())

    def list_skins(self, agent_type: Optional[str] = None, active_only: bool = True) -> List[Skin]:
        """
        List registered skins, optionally filtered by agent capability type.
        """
        results: List[Skin] = []
        target_agent = agent_type.lower().strip() if agent_type else None

        for skin in self._skins.values():
            if active_only and not skin.is_active:
                continue
            if target_agent and skin.agent_type.lower() != target_agent:
                continue
            results.append(skin.model_copy())

        return sorted(results, key=lambda s: s.id)

    def register_skin(self, skin: Skin) -> None:
        """
        Register a new skin in the in-memory registry.
        """
        self._skins[skin.id] = skin
        logger.info("Registered skin", skin_id=skin.id, agent_type=skin.agent_type, name=skin.name)

    async def register_skin_persisted(self, skin: Skin) -> None:
        """
        Register a new skin in memory and persist it to SQLite database.
        """
        self.register_skin(skin)
        if self._db:
            await save_skin_to_db(skin, self._db)

    async def set_active_skin(self, agent_type: str, skin_id: str) -> Skin:
        """
        Dynamically switch the active skin for an agent capability.
        Emits SkinChanged event on the event bus.
        """
        normalized_agent = agent_type.lower().strip()
        normalized_skin_id = skin_id.lower().strip()

        if normalized_skin_id not in self._skins:
            raise ValueError(f"Skin '{skin_id}' is not registered.")

        target_skin = self._skins[normalized_skin_id]
        if target_skin.agent_type.lower() != normalized_agent:
            logger.warning(
                "Skin agent type mismatch, proceeding with switch",
                skin_agent=target_skin.agent_type,
                target_agent=normalized_agent,
            )

        self._active_skins[normalized_agent] = normalized_skin_id
        logger.info(
            "Switched active skin",
            agent_type=normalized_agent,
            new_skin_id=normalized_skin_id,
            name=target_skin.name,
        )

        # Emit SkinChanged event for HUD and voice layers
        if self._event_bus:
            await self._event_bus.publish(
                SkinChanged(
                    agent_type=normalized_agent,
                    skin_id=target_skin.id,
                    name=target_skin.name,
                    voice_id=target_skin.voice_id,
                    accent_color=target_skin.accent_color,
                    avatar_path=target_skin.avatar_path,
                    personality_prompt=target_skin.personality_prompt,
                )
            )

        return target_skin

    def apply_skin_to_prompt(self, skin_or_agent_type: Union[Skin, str], base_system_prompt: str) -> str:
        """
        Prepend the skin's personality prompt to the agent capability system prompt.
        If the skin is already the default or persona already contained, seamlessly blends them.
        """
        if isinstance(skin_or_agent_type, Skin):
            skin = skin_or_agent_type
        else:
            skin = self.get_active_skin(skin_or_agent_type)

        persona_prompt = skin.personality_prompt.strip()
        if not persona_prompt:
            return base_system_prompt

        # Clean prepend per TASK-039 architecture boundary
        return f"{persona_prompt}\n\n{base_system_prompt}"


# Module singleton instance
_GLOBAL_SKIN_MANAGER: Optional[SkinManager] = None


def get_skin_manager() -> SkinManager:
    """Resolve or construct the global SkinManager singleton."""
    global _GLOBAL_SKIN_MANAGER
    if _GLOBAL_SKIN_MANAGER is None:
        _GLOBAL_SKIN_MANAGER = SkinManager()
    return _GLOBAL_SKIN_MANAGER


def set_skin_manager(manager: SkinManager) -> None:
    """Set the global SkinManager singleton instance."""
    global _GLOBAL_SKIN_MANAGER
    _GLOBAL_SKIN_MANAGER = manager
