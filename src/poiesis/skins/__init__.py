"""
Poiesis Skin System (Phase 10, TASK-039).
Separates persona prompts, voice identities, and HUD presentation from agent capabilities and tools.
"""
from poiesis.skins.loader import (
    DEFAULT_SKINS,
    load_default_skins,
    load_skins_from_db,
    save_skin_to_db,
    seed_default_skins,
)
from poiesis.skins.manager import (
    SkinManager,
    get_skin_manager,
    set_skin_manager,
)
from poiesis.skins.skin import Skin

__all__ = [
    "Skin",
    "SkinManager",
    "get_skin_manager",
    "set_skin_manager",
    "load_skins_from_db",
    "load_default_skins",
    "save_skin_to_db",
    "seed_default_skins",
    "DEFAULT_SKINS",
]
