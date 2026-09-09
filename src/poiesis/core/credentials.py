"""
Credential storage abstraction supporting both development environment variables
and OS-level secure keyring storage for production.
"""
from abc import ABC, abstractmethod
import os
from typing import Dict, Optional
from poiesis.config import CredentialBackend, settings
from poiesis.observability.logging import get_logger

logger = get_logger("core.credentials")


class CredentialStore(ABC):
    """Abstract interface for retrieving and storing API keys and secrets."""

    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        """Retrieve a credential by key name."""
        pass

    @abstractmethod
    async def set(self, key: str, value: str) -> None:
        """Store or update a credential."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Remove a credential."""
        pass


class EnvCredentialStore(CredentialStore):
    """
    Development credential store that reads from environment variables
    and active Pydantic settings.
    """

    def __init__(self) -> None:
        self._memory_overrides: Dict[str, str] = {}

    async def get(self, key: str) -> Optional[str]:
        """Look up key in memory overrides, settings, or os.environ."""
        key_upper = key.upper()
        if key_upper in self._memory_overrides:
            return self._memory_overrides[key_upper]

        # Check in settings if attribute exists
        if hasattr(settings, key_upper):
            val = getattr(settings, key_upper)
            if val is not None:
                # If SecretStr, extract raw string
                return val.get_secret_value() if hasattr(val, "get_secret_value") else str(val)

        return os.environ.get(key_upper)

    async def set(self, key: str, value: str) -> None:
        """Set credential in memory and active environment."""
        key_upper = key.upper()
        self._memory_overrides[key_upper] = value
        os.environ[key_upper] = value
        logger.debug("Credential updated in env store", key=key_upper)

    async def delete(self, key: str) -> None:
        """Remove credential from memory and environment."""
        key_upper = key.upper()
        self._memory_overrides.pop(key_upper, None)
        os.environ.pop(key_upper, None)
        logger.debug("Credential removed from env store", key=key_upper)


class KeyringCredentialStore(CredentialStore):
    """
    Production credential store leveraging the operating system's native
    secure keyring (macOS Keychain, Linux Secret Service, Windows Credential Manager).
    """

    SERVICE_NAME = "poiesis"

    def __init__(self) -> None:
        try:
            import keyring
            self._keyring = keyring
        except ImportError:
            self._keyring = None
            logger.warning("Keyring package not installed, falling back to memory storage.")
            self._fallback: Dict[str, str] = {}

    async def get(self, key: str) -> Optional[str]:
        """Retrieve key from OS keyring."""
        key_upper = key.upper()
        if self._keyring is not None:
            try:
                return self._keyring.get_password(self.SERVICE_NAME, key_upper)
            except Exception as exc:
                logger.error("Failed to read from keyring", error=str(exc))
                return None
        return self._fallback.get(key_upper)

    async def set(self, key: str, value: str) -> None:
        """Write key securely to OS keyring."""
        key_upper = key.upper()
        if self._keyring is not None:
            try:
                self._keyring.set_password(self.SERVICE_NAME, key_upper, value)
                logger.debug("Credential written to keyring", key=key_upper)
                return
            except Exception as exc:
                logger.error("Failed to write to keyring", error=str(exc))
        self._fallback[key_upper] = value

    async def delete(self, key: str) -> None:
        """Delete key from OS keyring."""
        key_upper = key.upper()
        if self._keyring is not None:
            try:
                self._keyring.delete_password(self.SERVICE_NAME, key_upper)
                logger.debug("Credential deleted from keyring", key=key_upper)
                return
            except Exception as exc:
                logger.error("Failed to delete from keyring", error=str(exc))
        self._fallback.pop(key_upper, None)


def get_credential_store(backend: Optional[CredentialBackend] = None) -> CredentialStore:
    """
    Factory resolving the active CredentialStore implementation
    based on config or explicit backend parameter.
    """
    selected_backend = backend or settings.CREDENTIAL_BACKEND
    if selected_backend == CredentialBackend.KEYRING:
        return KeyringCredentialStore()
    return EnvCredentialStore()
