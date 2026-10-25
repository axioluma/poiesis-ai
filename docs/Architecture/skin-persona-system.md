# Skin & Persona System — Full Specification

**Version:** V1.2 prep  
**Source files:** `src/poiesis/skins/skin.py`, `src/poiesis/skins/manager.py`, `src/poiesis/skins/loader.py`, `src/poiesis/voice/tts/kokoro.py`

---

## 1. Overview

A **skin** is a complete, swappable persona for one agent slot. It bundles four concerns:
- **Identity:** Name, `id`, `agent_type`
- **Voice:** `voice_id` → maps to a TTS voice
- **Persona:** `personality_prompt` → Layer 2 of the three-layer prompt system
- **Visual:** `accent_color`, `avatar_path` → HUD styling

Skins are developer-created records. All skins live in SQLite. On startup, `SkinManager` loads them into memory. The active skin per agent slot is controlled by `.env` (`ACTIVE_MANAGER_SKIN`, `ACTIVE_ORGANIZER_SKIN`) and can be changed at runtime via `SkinManager.set_active_skin()`.

---

## 2. `Skin` Data Model

**Source:** `src/poiesis/skins/skin.py`

```python
class Skin(BaseModel):
    id: str                      # Unique slug — "kairo", "kooki", future: "lyra", "rex"
    name: str                    # Display name — "Kairo", "Kooki"
    agent_type: str              # "manager" | "organizer" (future: "researcher", "coder")
    voice_id: str                # TTS voice identifier (see Section 5)
    personality_prompt: str      # Layer 2 persona text — injected before base rules
    avatar_path: Optional[str]   # Path to avatar image (e.g. "assets/avatars/kairo.png")
    accent_color: str            # Hex color for HUD identity ring (default: "#4A9EFF")
    is_active: bool              # Whether this skin can be activated (default: True)
```

### Field Constraints

| Field | Required | Format | Notes |
|---|---|---|---|
| `id` | Yes | Lowercase slug, no spaces | Primary key. Must be unique. `"kairo"`, `"kooki"`, `"lyra"` |
| `name` | Yes | Title case display name | Shown in HUD and spoken by agents in identity responses |
| `agent_type` | Yes | `"manager"` \| `"organizer"` | Must match a valid agent slot. Controls which agent slot this skin can be applied to |
| `voice_id` | Yes | Deepgram Aura ID or Kokoro native ID | See compatibility matrix in Section 5 |
| `personality_prompt` | Yes | 2–6 sentences, plain prose | Persona text. See authoring guide in Section 4 |
| `avatar_path` | No | Relative path from project root | `"assets/avatars/kairo.png"`. `None` = no avatar shown |
| `accent_color` | No | 7-char hex `#RRGGBB` | HUD accent ring color. Default `#4A9EFF` (Kairo blue) |
| `is_active` | No | `True` \| `False` | `False` = hidden from skin selector, cannot be activated |

### Database Column Alias

SQLite stores `personality_prompt` as `personality_description` (the column is named `personality_description` in the schema). The `Skin` model handles this transparently via `@model_validator`:

```python
# In skin.py — this runs automatically on model construction:
if "personality_prompt" not in values and "personality_description" in values:
    values["personality_prompt"] = values["personality_description"]
```

You can use either field name in code — they refer to the same data.

---

## 3. Built-In Skins (V1 Defaults)

Defined in `src/poiesis/skins/loader.py` as `DEFAULT_SKINS` and also seeded into SQLite by `001_initial_schema.sql`.

### Kairo (Manager)

```python
Skin(
    id="kairo",
    name="Kairo",
    agent_type="manager",
    voice_id="aura-asteria-en",   # → kokoro: af_sarah
    personality_prompt=(
        "You are Kairo, the calm, decisive, and efficient executive Manager Agent of Poiesis. "
        "You speak directly with quiet confidence, measured clarity, and thoughtful restraint. "
        "You are the AI assistant speaking with the user; you are Kairo, and the person you are "
        "assisting is the user. Never refer to the user as Kairo."
    ),
    accent_color="#4A9EFF",
    avatar_path="assets/avatars/kairo.png",
)
```

### Kooki (Organizer)

```python
Skin(
    id="kooki",
    name="Kooki",
    agent_type="organizer",
    voice_id="aura-luna-en",      # → kokoro: af_bella
    personality_prompt=(
        "You are Kooki, the organized, encouraging, and meticulous personal execution specialist of Poiesis. "
        "You speak like an efficient, upbeat, and supportive personal productivity partner. "
        "You are the AI specialist speaking with the user; you are Kooki, and the person you are "
        "assisting is the user. Never refer to the user as Kooki."
    ),
    accent_color="#A78BFA",
    avatar_path="assets/avatars/kooki.png",
)
```

---

## 4. `personality_prompt` Authoring Guide

The `personality_prompt` is the **only** part of a skin that the LLM sees as identity context. It must do one job: tell the LLM who it is, how it speaks, and who it is NOT.

### Required Elements (every skin must have all four)

1. **Identity sentence:** `"You are [Name], the [role adjectives] [role title] of Poiesis."`
2. **Voice/tone sentence:** Describe delivery style in 1–2 adjectives. This shapes the LLM's output register.
3. **Self-reference guard:** `"You are the AI assistant speaking with the user; you are [Name], and the person you are assisting is the user."`
4. **Name confusion guard:** `"Never refer to the user as [Name]."`

### What NOT to Include

| ❌ Do not include | Reason |
|---|---|
| Capability claims ("I can schedule meetings") | Tool availability varies. Capabilities belong in Layer 1 (prompt file) or Layer 3 (tool schemas) |
| Behavioral rules ("Never use bullet points") | Behavioral rules belong in the `.txt` prompt file (Layer 1) — they are invariants that apply to all skins |
| Specific facts about the user | Facts belong in Layer 3 (memory context from ChromaDB) |
| Date/time references | Date/time belongs in Layer 3 (temporal context) |

### Example: Researcher Skin (V1.3)

```python
Skin(
    id="aria",
    name="Aria",
    agent_type="researcher",
    voice_id="aura-athena-en",    # → kokoro: bf_emma
    personality_prompt=(
        "You are Aria, a precise and methodical research specialist. "
        "You communicate findings with careful qualifications and always cite your sources. "
        "You are the AI research specialist speaking with the user; you are Aria, and the person "
        "you are assisting is the user. Never refer to the user as Aria."
    ),
    accent_color="#34D399",
    avatar_path="assets/avatars/aria.png",
)
```

---

## 5. Voice ID Compatibility Matrix

The `voice_id` field in a skin is the **canonical voice identifier**. It is looked up per-TTS-provider when synthesizing audio. The TTS provider resolves the correct native voice ID from this canonical value.

### Current Mapping (Kokoro ONNX — Default Local TTS)

Defined in `src/poiesis/voice/tts/kokoro.py` as `KOKORO_VOICE_MAPPING`:

| Skin `voice_id` | Kokoro native ID | Character |
|---|---|---|
| `aura-asteria-en` | `af_sarah` | Calm, decisive (Kairo default) |
| `aura-luna-en` | `af_bella` | Warm, upbeat (Kooki default) |
| `aura-stella-en` | `af_nicole` | Professional |
| `aura-athena-en` | `bf_emma` | Precise, methodical |
| `aura-hera-en` | `af_sky` | Energetic |
| `aura-orion-en` | `am_adam` | Deep, authoritative (male) |
| `aura-arcas-en` | `am_michael` | Warm, friendly (male) |
| `kairo` (slug alias) | `af_sarah` | Direct skin ID shortcut |
| `kooki` (slug alias) | `af_bella` | Direct skin ID shortcut |

### Provider Compatibility

| `voice_id` format | Kokoro | Deepgram Aura | Edge TTS | Piper |
|---|---|---|---|---|
| `aura-*-en` | ✅ (via mapping) | ✅ (native) | ❌ | ❌ |
| `af_*` / `am_*` / `bf_*` | ✅ (native) | ❌ | ❌ | ❌ |
| `kairo` / `kooki` slugs | ✅ (via mapping) | ❌ | ❌ | ❌ |
| `en-US-*Neural` | ❌ | ❌ | ✅ (native) | ❌ |
| Piper voice path | ❌ | ❌ | ❌ | ✅ |

**Recommendation:** Always use `aura-*-en` IDs as the canonical `voice_id` in skin definitions. These are supported by both Kokoro (via mapping) and Deepgram Aura (natively), giving the maximum provider compatibility.

### Fallback Behavior When Voice ID Is Unsupported

If the active TTS provider does not support the skin's `voice_id`:
1. `_resolve_voice()` in the TTS provider logs a warning: `"Unsupported voice_id, falling back to default"`
2. Falls back to the provider's default voice (Kokoro: `af_sarah`, Deepgram: first available voice)
3. **Does NOT crash** — voice mismatch is a graceful degradation, not an error

---

## 6. `SkinManager` — Lifecycle and Operations

**Source:** `src/poiesis/skins/manager.py`

### Initialization Sequence

```
PoiesisApp.initialize()
  → SkinManager.__init__()       # Load DEFAULT_SKINS into memory, set active pointers from env
  → SkinManager.initialize()     # If DB available: load skins from SQLite (overrides defaults)
                                 # Validate active skin pointers → fallback to defaults if missing
```

### Key Methods

| Method | Purpose |
|---|---|
| `get_active_skin(agent_type)` | Returns the currently active `Skin` for `"manager"` or `"organizer"`. Falls back to default if configured skin is missing. Never returns `None`. |
| `get_skin(skin_id)` | Returns a specific `Skin` by ID. Returns `None` if not found. |
| `list_skins(agent_type, active_only)` | Lists all skins, optionally filtered by agent type and active status. Sorted by ID. |
| `set_active_skin(agent_type, skin_id)` | Switches the active skin for an agent slot. Emits `SkinChanged` event to HUD. |
| `register_skin(skin)` | Adds a skin to in-memory registry (transient — lost on restart). |
| `register_skin_persisted(skin)` | Adds to memory AND writes to SQLite (permanent). |
| `apply_skin_to_prompt(skin, base_prompt)` | Prepends `skin.personality_prompt` to `base_prompt`. Returns combined string. |

### Active Skin Pointers

The `SkinManager` maintains a `_active_skins` dict: `{"manager": "kairo", "organizer": "kooki"}`.

- Set from `.env` (`ACTIVE_MANAGER_SKIN`, `ACTIVE_ORGANIZER_SKIN`) at startup
- Changed at runtime via `set_active_skin()` — persists for session only
- V1.5 target: persist active skin selection to `user_config` table so it survives restarts

### `SkinChanged` Event

Emitted on `set_active_skin()`. HUD listens for this SSE event to update:
- Displayed agent name
- Accent color ring
- Avatar image (if present)
- Voice ID (so TTS uses the new skin's voice for subsequent responses)

---

## 7. How `apply_skin_to_prompt()` Works

```python
# From skins/manager.py:
def apply_skin_to_prompt(self, skin, base_system_prompt: str) -> str:
    persona_prompt = skin.personality_prompt.strip()
    if not persona_prompt:
        return base_system_prompt
    return f"{persona_prompt}\n\n{base_system_prompt}"
```

**Result positional order:**

```
[skin.personality_prompt]     ← Layer 2 (who I am)
\n\n
[base_system_prompt]          ← Layer 1 (how I must behave)
\n\n
[temporal_ctx]                ← Layer 3 (current time)
...
```

The persona always comes **first** so the LLM receives identity context before behavioral constraints. This is intentional — identity frames interpretation of every rule that follows.

> [!CAUTION]
> Never put the `personality_prompt` AFTER the base rules. If you do, the LLM reads "be concise, no bullets" before knowing who it is — this produces subtly worse results and also breaks KV cache since `personality_prompt` changes per skin switch while `base_system_prompt` is static.

---

## 8. Creating a New Developer Skin

Step-by-step for creating a new production skin (e.g. the V1.3 Researcher):

### Step 1: Write the `personality_prompt`

Follow the authoring guide in Section 4. 2–6 sentences. Four required elements: identity, tone, self-reference guard, name confusion guard.

### Step 2: Choose a `voice_id`

Pick from the compatibility matrix in Section 5. Use `aura-*-en` format for maximum provider compatibility.

### Step 3: Create the migration

Add to `src/poiesis/database/migrations/` — a new numbered `.sql` file:

```sql
-- Example: 00X_researcher_skin.sql
INSERT OR IGNORE INTO skins (id, name, agent_type, voice_id, personality_description, accent_color, avatar_path, is_active)
VALUES (
    'aria',
    'Aria',
    'researcher',
    'aura-athena-en',
    'You are Aria, a precise and methodical research specialist. ...',
    '#34D399',
    'assets/avatars/aria.png',
    1
);
```

### Step 4: Add to `DEFAULT_SKINS` in `loader.py`

```python
DEFAULT_SKINS["aria"] = Skin(
    id="aria",
    name="Aria",
    agent_type="researcher",
    voice_id="aura-athena-en",
    personality_prompt="...",
    accent_color="#34D399",
    avatar_path="assets/avatars/aria.png",
)
```

### Step 5: Add active skin pointer support

In `SkinManager.__init__()`, add the new agent type to `_active_skins`:

```python
self._active_skins = {
    "manager": self._settings.ACTIVE_MANAGER_SKIN or "kairo",
    "organizer": self._settings.ACTIVE_ORGANIZER_SKIN or "kooki",
    "researcher": self._settings.ACTIVE_RESEARCHER_SKIN or "aria",   # ← ADD
}
```

Add `ACTIVE_RESEARCHER_SKIN` to `Settings` in `config.py` and to `.env.example`.

### Step 6: Place avatar asset

Put the avatar image at `assets/avatars/aria.png` (or the path you specified). HUD accepts PNG with transparency.

---

## 9. Future: User-Created Skin Import (V1.5)

Not implemented in V1.x. Planned for V1.5. The import flow will work like this:

```yaml
# User-created skin YAML format (V1.5 — not yet implemented):
id: "nova"
name: "Nova"
agent_type: "manager"
voice_id: "aura-hera-en"
personality_prompt: >
  You are Nova, an energetic and creative assistant who loves concise, punchy answers.
  You speak with enthusiasm and confidence.
  You are the AI assistant speaking with the user; you are Nova.
  Never refer to the user as Nova.
accent_color: "#F59E0B"
```

Import command (planned): `"import skin from nova.yaml"` → validates schema → writes to SQLite via `register_skin_persisted()`.

**Security consideration:** User-created `personality_prompt` must be sanitized — no prompt injection vectors (no "ignore previous instructions", no system prompt overrides).

---

## 10. Hot-Reload (V1.5 Consideration)

Current behavior: skin changes take effect immediately at runtime via `set_active_skin()` — no restart needed. The voice layer reads `skin.voice_id` per turn, so voice also switches immediately.

What V1.5 hot-reload would add:
- **File-system watcher** on the `skills/` and a potential `skins/` directory for YAML files
- **Partial update** — update `personality_prompt` of an active skin without restarting the agent
- **Avatar hot-swap** — HUD reloads avatar without page refresh

This is low-priority. The current runtime `set_active_skin()` already provides effective hot-swapping.
