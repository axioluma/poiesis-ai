"""
Factory module for resolving and instantiating LLM clients based on configuration.
Provides dynamic provider selection (Cloudflare Workers AI vs Local Ollama).
"""
from typing import Any, Dict, Optional, Type
from poiesis.config import LLMProvider, settings
from poiesis.core.exceptions import LLMError
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.config import load_llm_config
from poiesis.llm.providers.cloudflare import CloudflareLLMClient
from poiesis.llm.providers.local import LocalLLMClient
from poiesis.llm.providers.openrouter import OpenRouterLLMClient
from poiesis.llm.router import LLMRouter
from poiesis.observability.logging import get_logger

logger = get_logger("llm.factory")


class LLMFactory:
    """Factory responsible for constructing and caching LLM client instances."""

    def __init__(self) -> None:
        self._clients: Dict[str, BaseLLMClient] = {}
        self._provider_classes: Dict[LLMProvider, Type[BaseLLMClient]] = {
            LLMProvider.CLOUDFLARE: CloudflareLLMClient,
            LLMProvider.LOCAL: LocalLLMClient,
            LLMProvider.OPENROUTER: OpenRouterLLMClient,
            LLMProvider.MULTI_ROUTER: lambda: LLMRouter(config=load_llm_config()),  # type: ignore[dict-item]
        }

    def register_provider(self, provider: LLMProvider, client_class: Type[BaseLLMClient]) -> None:
        """Register a new LLM provider implementation."""
        self._provider_classes[provider] = client_class
        logger.info("Registered custom LLM provider", provider=provider.value)

    def get_client(self, provider: Optional[LLMProvider] = None, **kwargs: Any) -> BaseLLMClient:
        """
        Resolve and return the appropriate LLM client instance.
        Caches instances to avoid redundant initialization.
        
        Args:
            provider: Optional explicit provider override. Defaults to settings.LLM_PROVIDER.
            **kwargs: Extra parameters passed to the provider constructor (e.g. model, api_key).
        """
        selected_provider = provider or settings.LLM_PROVIDER

        if selected_provider not in self._provider_classes:
            raise LLMError(f"Unsupported LLM provider: '{selected_provider}'. Supported: {[p.value for p in self._provider_classes]}")

        model_suffix = f":{kwargs.get('model')}" if kwargs.get("model") else ""
        provider_key = f"{selected_provider.value}{model_suffix}"
        if provider_key not in self._clients:
            client_class = self._provider_classes[selected_provider]
            logger.info("Initializing LLM client", provider=selected_provider.value, kwargs=kwargs)
            self._clients[provider_key] = client_class(**kwargs)

        return self._clients[provider_key]

    def get_firewall_client(
        self,
        cloud_client: Optional[BaseLLMClient] = None,
        local_client: Optional[BaseLLMClient] = None,
    ) -> BaseLLMClient:
        """
        Resolve and return a ContextFirewallClient middleware wrapper around cloud and local clients.
        """
        from poiesis.memory.context_firewall import ContextFirewallClient

        c_client = cloud_client or self.get_client(LLMProvider.CLOUDFLARE)
        l_client = local_client or self.get_client(LLMProvider.LOCAL)
        return ContextFirewallClient(
            cloud_client=c_client,
            local_client=l_client,
            default_provider=settings.LLM_PROVIDER,
        )

    def clear(self) -> None:
        """Clear cached client instances (primarily for testing)."""
        self._clients.clear()


# Default singleton factory instance
_factory = LLMFactory()


def get_llm_client(provider: Optional[LLMProvider] = None, wrap_firewall: bool = False, **kwargs: Any) -> BaseLLMClient:
    """
    Convenience function to retrieve the configured LLM client.
    
    Example:
        llm = get_llm_client()
        response = await llm.generate([Message(role=Role.USER, content="Hello")])
    """
    if wrap_firewall:
        return _factory.get_firewall_client()
    return _factory.get_client(provider=provider, **kwargs)


def get_firewall_llm_client() -> BaseLLMClient:
    """Convenience function to retrieve the ContextFirewallClient middleware."""
    return _factory.get_firewall_client()
