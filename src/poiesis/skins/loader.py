"""
Skin Loader and Seeding Primitive (TASK-039).
Loads skins from SQLite table or default manifests on startup.
"""
from typing import Dict, List, Optional
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.skins.skin import Skin

logger = get_logger("skins.loader")

# Default V1 skins manifest
DEFAULT_SKINS: Dict[str, Skin] = {
    "kairo": Skin(
        id="kairo",
        name="Kairo",
        agent_type="manager",
        voice_id="aura-asteria-en",
        personality_prompt=(
            "You are Kairo, the calm, decisive, and efficient executive Manager Agent of Poiesis. "
            "You speak directly with quiet confidence, measured clarity, and thoughtful restraint. "
            "You are the AI assistant speaking with the user; you are Kairo, and the person you are assisting is the user. "
            "Never refer to the user as Kairo."
        ),
        accent_color="#4A9EFF",
        avatar_path="assets/avatars/kairo.png",
        is_active=True,
    ),
    "kooki": Skin(
        id="kooki",
        name="Kooki",
        agent_type="organizer",
        voice_id="aura-luna-en",
        personality_prompt=(
            "You are Kooki, the organized, encouraging, and meticulous personal execution specialist of Poiesis. "
            "You speak like an efficient, upbeat, and supportive personal productivity partner. "
            "You are the AI specialist speaking with the user; you are Kooki, and the person you are assisting is the user. "
            "Never refer to the user as Kooki."
        ),
        accent_color="#A78BFA",
        avatar_path="assets/avatars/kooki.png",
        is_active=True,
    ),
}



def load_default_skins() -> List[Skin]:
    """Return a list of the built-in default skins."""
    return [skin.model_copy() for skin in DEFAULT_SKINS.values()]


async def load_skins_from_db(db: Optional[Database] = None) -> List[Skin]:
    """
    Load available skins from the SQLite database.
    If the database is uninitialized or missing defaults, seed the defaults.
    """
    if db is None:
        return load_default_skins()

    try:
        rows = await db.fetch_all("SELECT * FROM skins WHERE is_active = 1 ORDER BY id;")
        if not rows:
            logger.info("No active skins found in database, seeding default skins...")
            await seed_default_skins(db)
            rows = await db.fetch_all("SELECT * FROM skins WHERE is_active = 1 ORDER BY id;")

        skins: List[Skin] = []
        loaded_ids = set()
        for row in rows:
            skin = Skin.from_row(row)
            skins.append(skin)
            loaded_ids.add(skin.id)

        # Ensure all default skins exist in the result set
        for default_id, default_skin in DEFAULT_SKINS.items():
            if default_id not in loaded_ids:
                logger.info("Seeding missing default skin into database", skin_id=default_id)
                await save_skin_to_db(default_skin, db)
                skins.append(default_skin.model_copy())

        return skins
    except Exception as exc:
        logger.warning("Failed loading skins from database, falling back to default manifest", error=str(exc))
        return load_default_skins()


async def save_skin_to_db(skin: Skin, db: Database) -> None:
    """Insert or update a skin in the SQLite database."""
    query = """
    INSERT INTO skins (id, name, agent_type, voice_id, personality_description, accent_color, avatar_path, is_active)
    VALUES (:id, :name, :agent_type, :voice_id, :personality_description, :accent_color, :avatar_path, :is_active)
    ON CONFLICT(id) DO UPDATE SET
        name = excluded.name,
        agent_type = excluded.agent_type,
        voice_id = excluded.voice_id,
        personality_description = excluded.personality_description,
        accent_color = excluded.accent_color,
        avatar_path = excluded.avatar_path,
        is_active = excluded.is_active;
    """
    await db.execute(query, skin.to_record())


async def seed_default_skins(db: Database) -> None:
    """Seed the default Kairo and Kooki skins into SQLite."""
    for skin in DEFAULT_SKINS.values():
        await save_skin_to_db(skin, db)
