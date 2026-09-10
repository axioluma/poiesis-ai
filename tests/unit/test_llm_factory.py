"""
Unit tests for LLMFactory and provider resolution.
"""
import pytest
from poiesis.config import LLMProvider, settings
from poiesis.core.exceptions import LLMError
from poiesis.llm.factory import LLMFactory, get_llm_client
from poiesis.llm.providers.cloudflare import CloudflareLLMClient
from poiesis.llm.providers.local import LocalLLMClient


def test_factory_returns_cloudflare_client():
    """Verify factory returns CloudflareLLMClient when requested."""
    factory = LLMFactory()
    client = factory.get_client(provider=LLMProvider.CLOUDFLARE)
    assert isinstance(client, CloudflareLLMClient)


def test_factory_returns_local_client():
    """Verify factory returns LocalLLMClient when requested."""
    factory = LLMFactory()
    client = factory.get_client(provider=LLMProvider.LOCAL)
    assert isinstance(client, LocalLLMClient)


def test_factory_singleton_caching():
    """Verify factory returns the same cached instance for subsequent calls."""
    factory = LLMFactory()
    client1 = factory.get_client(provider=LLMProvider.LOCAL)
    client2 = factory.get_client(provider=LLMProvider.LOCAL)
    assert client1 is client2


def test_factory_unknown_provider_raises():
    """Verify requesting an unsupported provider raises LLMError."""
    factory = LLMFactory()
    with pytest.raises(LLMError, match="Unsupported LLM provider"):
        factory.get_client(provider="nonexistent_provider")  # type: ignore


def test_get_llm_client_convenience(monkeypatch):
    """Verify top-level get_llm_client uses settings.LLM_PROVIDER."""
    monkeypatch.setattr(settings, "LLM_PROVIDER", LLMProvider.LOCAL)
    client = get_llm_client()
    assert isinstance(client, LocalLLMClient)
