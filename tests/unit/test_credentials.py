"""
Unit tests for CredentialStore abstraction and implementations.
"""
import os
import pytest
from poiesis.config import CredentialBackend
from poiesis.core.credentials import (
    EnvCredentialStore,
    KeyringCredentialStore,
    get_credential_store,
)


@pytest.mark.asyncio
async def test_env_credential_store_get_and_set():
    """Verify EnvCredentialStore retrieves and updates keys."""
    store = EnvCredentialStore()

    # Set temporary credential
    await store.set("TEST_SECRET_TOKEN", "super_secret_value_xyz")
    val = await store.get("TEST_SECRET_TOKEN")
    assert val == "super_secret_value_xyz"

    # Delete credential
    await store.delete("TEST_SECRET_TOKEN")
    deleted_val = await store.get("TEST_SECRET_TOKEN")
    assert deleted_val is None


@pytest.mark.asyncio
async def test_env_credential_store_reads_os_environ(monkeypatch):
    """Verify EnvCredentialStore falls back to os.environ when not in memory."""
    monkeypatch.setenv("EXISTING_API_KEY", "system_env_key_123")
    store = EnvCredentialStore()

    val = await store.get("EXISTING_API_KEY")
    assert val == "system_env_key_123"


@pytest.mark.asyncio
async def test_keyring_credential_store_interface():
    """Verify KeyringCredentialStore implements interface without error."""
    store = KeyringCredentialStore()
    # Test setting and reading (falls back cleanly to internal dict if no OS keyring)
    await store.set("SERVICE_KEY", "keyring_test_val")
    val = await store.get("SERVICE_KEY")
    assert val == "keyring_test_val"

    await store.delete("SERVICE_KEY")
    deleted = await store.get("SERVICE_KEY")
    assert deleted is None


def test_credential_store_factory():
    """Verify factory returns the requested implementation based on backend."""
    env_store = get_credential_store(CredentialBackend.ENV)
    assert isinstance(env_store, EnvCredentialStore)

    keyring_store = get_credential_store(CredentialBackend.KEYRING)
    assert isinstance(keyring_store, KeyringCredentialStore)
