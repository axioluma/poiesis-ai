"""
Abstract base class for all agents (Manager & Specialists).
"""
from abc import ABC, abstractmethod
from typing import Any, Optional
from poiesis.core.message import Message, Response


class BaseAgent(ABC):
    """Abstract base class for reasoning agents."""
    name: str
    agent_type: str

    @abstractmethod
    async def run(self, message: Message, context: Optional[Any] = None) -> Response:
        """Process an incoming message and return an agent response."""
        pass
