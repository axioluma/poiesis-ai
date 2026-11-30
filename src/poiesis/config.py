"""
Configuration module for Poiesis.
Uses pydantic-settings to validate and manage environment configuration.
"""
from enum import Enum
from pathlib import Path
from typing import List, Literal, Optional
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
    
    
class LLMProvider(str, Enum):
    CLOUDFLARE = "cloudflare"
    LOCAL = "local"
    MULTI_ROUTER = "multi_router"
    OPENROUTER = "openrouter"


class TTSProvider(str, Enum):
    DEEPGRAM = "deepgram"
    EDGE = "edge"
    KOKORO = "kokoro"
    DEEPGRAM_AURA = "deepgram_aura"
    PIPER = "piper"
    CHAT_TTS = "chat_tts"


class PrivacyMode(str, Enum):
    PRIVACY = "privacy"
    BALANCED = "balanced"
    INTELLIGENCE = "intelligence"


class CredentialBackend(str, Enum):
    ENV = "env"
    KEYRING = "keyring"


class Settings(BaseSettings):
    """Application-wide settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # Ignore unmodeled extra env variables
    )

    # Core Voice & Speech Credentials
    DEEPGRAM_API_KEY: Optional[SecretStr] = Field(
        default=None,
        description="Deepgram API key for streaming STT & TTS",
    )
    TTS_PROVIDER: TTSProvider = Field(
        default=TTSProvider.KOKORO,
        description="Active TTS provider backend (kokoro, deepgram, deepgram_aura, edge, piper, or chat_tts)",
    )
    TTS_VOICE: Optional[str] = Field(
        default=None,
        description="Default voice ID for speech synthesis (e.g. af_sarah for Kokoro, aura-asteria-en for Deepgram)",
    )
    TTS_SPEED: float = Field(
        default=1.0,
        description="Speech synthesis playback speed factor",
    )
    ENABLE_BARGE_IN: bool = Field(
        default=True,
        description="Enable user interruption during playback. Set to False when using open speakers without headphones to prevent acoustic echo self-interruption.",
    )
    ENABLE_VOCAL_BACKCHANNELS: bool = Field(
        default=True,
        description="Enable sub-50ms natural human vocal backchannels ('Mm-hmm', 'Yeah') during reasoning delays.",
    )
    ENABLE_CONTEXTUAL_FILLERS: bool = Field(
        default=True,
        description="Enable dynamic thinking fillers driven by Laya classification decision.",
    )
    ENABLE_AEC: bool = Field(
        default=True,
        description="Enable Acoustic Echo Cancellation for hands-free laptop speaker use.",
    )
    VOICE_PTT_MODE: bool = Field(
        default=False,
        description="Enable Push-to-Talk (PTT) mode (hold Spacebar to speak, release to send).",
    )
    STT_ENDPOINTING_MS: int = Field(
        default=300,
        description="Silence duration in ms before Deepgram finalizes utterance (empirical benchmark winner: 300ms)",
    )
    STT_MODE: Literal["cloud", "local", "edge", "auto"] = Field(
        default="auto",
        description="Active STT mode routing strategy: 'cloud', 'local', 'edge', or 'auto'. Defaults to 'auto'.",
    )
    STT_LOCAL_PRIMARY: Literal["moonshine", "sensevoice", "whisper"] = Field(
        default="moonshine",
        description="Local STT primary candidate: 'moonshine' (streaming winner), 'sensevoice' (emotion), or 'whisper' (accuracy ceiling). Defaults to 'moonshine'.",
    )
    STT_DEVICE: Literal["cpu", "cuda", "auto"] = Field(
        default="cpu",
        description="Compute device for local STT models ('cpu', 'cuda', 'auto'). Defaults to 'cpu'.",
    )
    ENABLE_LAYA_ROUTER: bool = Field(
        default=True,
        description="Enable Laya System 1 typed choice decision engine and fast-path routing (Invariant #1).",
    )
    PTT_MODE: bool = Field(
        default=False,
        description="Enable Push-to-Talk (PTT) mode instead of continuous VAD listening",
    )


    # LLM Configuration
    LLM_PROVIDER: LLMProvider = Field(
        default=LLMProvider.LOCAL,
        description="Active LLM provider backend",
    )
    LLM_MODEL: str = Field(
        default="qwen2.5:1.5b",
        description="Target model identifier",
    )
    CLOUDFLARE_ACCOUNT_ID: Optional[str] = Field(
            default=None,
            description="Cloudflare account ID for Workers AI",
        )
    CLOUDFLARE_API_TOKEN: Optional[SecretStr] = Field(
            default=None,
            description="Cloudflare API token for Workers AI",
        )
    OPENROUTER_API_KEY: Optional[SecretStr] = Field(
        default=None,
        description="OpenRouter API key for cloud LLM routing",
    )
    OPENROUTER_MODEL: str = Field(
        default="meta-llama/llama-3.3-70b-instruct",
        description="Default OpenRouter model identifier",
    )
    LOCAL_LLM_URL: str = Field(
            default="http://127.0.0.1:11434",
            description="URL for local Ollama / OpenAI-compatible endpoint",
        )
    LOCAL_LLM_CONTEXT_SIZE: int = Field(
            default=2048,
            description="Context window size for local LLM (controls KV cache memory in GPU VRAM)",
        )

    # Email Configuration (IMAP / SMTP) (TASK-035)
    EMAIL_IMAP_HOST: Optional[str] = Field(
        default=None,
        description="IMAP server hostname (e.g. imap.gmail.com)",
    )
    EMAIL_IMAP_PORT: int = Field(
        default=993,
        description="IMAP server port",
    )
    EMAIL_IMAP_SSL: bool = Field(
        default=True,
        description="Whether to use SSL for IMAP connection",
    )
    EMAIL_SMTP_HOST: Optional[str] = Field(
        default=None,
        description="SMTP server hostname (e.g. smtp.gmail.com)",
    )
    EMAIL_SMTP_PORT: int = Field(
        default=587,
        description="SMTP server port",
    )
    EMAIL_SMTP_STARTTLS: bool = Field(
        default=True,
        description="Whether to use STARTTLS for SMTP connection",
    )
    EMAIL_USERNAME: Optional[str] = Field(
        default=None,
        description="Email account username / address",
    )
    EMAIL_PASSWORD: Optional[SecretStr] = Field(
        default=None,
        description="Email account password or app-specific password",
    )
    EMAIL_FROM: Optional[str] = Field(
        default=None,
        description="Default sender email address",
    )
    
    # Local Storage Paths
    MODELS_DIR: Path = Field(
        default=Path("./models"),
        description="Path to local directory storing downloaded voice and STT model weights",
    )
    SQLITE_PATH: Path = Field(
        default=Path("./data/poiesis.db"),
        description="Path to primary SQLite database file",
    )
    CHROMA_PATH: Path = Field(
        default=Path("./data/chroma"),
        description="Path to ChromaDB persistent vector storage",
    )
    
        # Privacy & Security
    PRIVACY_MODE: PrivacyMode = Field(
            default=PrivacyMode.PRIVACY,
            description="Active privacy/intelligence trade-off mode (defaults to 100% on-device private)",
        )
    CREDENTIAL_BACKEND: CredentialBackend = Field(
            default=CredentialBackend.ENV,
            description="Storage backend for credentials (env or keyring)",
        )
    
        # Logging & System
    LOG_LEVEL: str = Field(
            default="INFO",
            description="Logging verbosity level",
        )
    DEV_MODE: bool = Field(
            default=False,
            description="Developer mode: display full stack traces in terminal while voice maintains natural speech",
        )
    USER_TIMEZONE: str = Field(
            default="Asia/Kolkata",
            description="User local timezone identifier (IANA format)",
        )
    
        # Active Skin Selectors (Pointers only)
    ACTIVE_MANAGER_SKIN: str = Field(
            default="kairo",
            description="Active skin identifier for Manager capability",
        )
    ACTIVE_ORGANIZER_SKIN: str = Field(
            default="kooki",
            description="Active skin identifier for Organizer capability",
        )

    # System Tools & Computer Control (TASK-029)
    APPROVED_APPLICATIONS: List[str] = Field(
        default_factory=lambda: [
            "spotify",
            "terminal",
            "gnome-terminal",
            "browser",
            "firefox",
            "chrome",
            "google-chrome",
            "code",
            "vscode",
            "calculator",
            "gnome-calculator",
            "gedit",
            "text-editor",
        ],
        description="Approved applications whitelist for system control tools",
    )
    SCREENSHOTS_PATH: Path = Field(
        default=Path("./data/screenshots"),
        description="Directory for saved screenshots",
    )

    @model_validator(mode="after")
    def sync_ptt_modes(self) -> "Settings":
        if self.PTT_MODE or self.VOICE_PTT_MODE:
            self.PTT_MODE = True
            self.VOICE_PTT_MODE = True
        return self

    def ensure_directories(self) -> None:
        """Ensure parent directories for local databases and storage exist."""
        self.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        self.SCREENSHOTS_PATH.mkdir(parents=True, exist_ok=True)


# Singleton instance accessible everywhere: from poiesis.config import settings
settings = Settings()
settings.ensure_directories()