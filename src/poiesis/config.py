"""
Configuration module for Poiesis.
Uses pydantic-settings to validate and manage environment configuration.
"""
from enum import Enum
from pathlib import Path
from typing import List, Literal, Optional
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
    
    
class LLMProvider(str, Enum):
    CLOUDFLARE = "cloudflare"
    LOCAL = "local"
    MULTI_ROUTER = "multi_router"


class TTSProvider(str, Enum):
    DEEPGRAM = "deepgram"
    EDGE = "edge"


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
        default=TTSProvider.DEEPGRAM,
        description="Active TTS provider backend (deepgram or edge)",
    )
    ENABLE_BARGE_IN: bool = Field(
        default=True,
        description="Enable user interruption during playback. Set to False when using open speakers without headphones to prevent acoustic echo self-interruption.",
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

    # LLM Configuration
    LLM_PROVIDER: LLMProvider = Field(
        default=LLMProvider.CLOUDFLARE,
            description="Active LLM provider backend",
        )
    LLM_MODEL: str = Field(
            default="@cf/meta/llama-3.1-8b-instruct",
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
    LOCAL_LLM_URL: str = Field(
            default="http://localhost:11434",
            description="URL for local Ollama / OpenAI-compatible endpoint",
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
            default=PrivacyMode.BALANCED,
            description="Active privacy/intelligence trade-off mode",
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

    def ensure_directories(self) -> None:
        """Ensure parent directories for local databases and storage exist."""
        self.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        self.SCREENSHOTS_PATH.mkdir(parents=True, exist_ok=True)


# Singleton instance accessible everywhere: from poiesis.config import settings
settings = Settings()
settings.ensure_directories()