"""
Unit tests for AgentRegistry.
"""
import pytest
from poiesis.core.agent import BaseAgent
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.exceptions import AgentNotFoundError
from poiesis.core.message import Message, Response
    
    
class MockManagerAgent(BaseAgent):
        name = "Kairo"
        agent_type = "manager"
    
        async def run(self, message: Message, context=None) -> Response:
            return Response(content="Manager response", agent_name=self.name)
    
    
class MockOrganizerAgent(BaseAgent):
        name = "Kooki"
        agent_type = "organizer"
    
        async def run(self, message: Message, context=None) -> Response:
            return Response(content="Organizer response", agent_name=self.name)
    
    
class MockResearcherAgent(BaseAgent):
        name = "Curio"
        agent_type = "researcher"
    
        async def run(self, message: Message, context=None) -> Response:
            return Response(content="Researcher response", agent_name=self.name)
    
    
def test_agent_registration_and_retrieval():
        """Verify registering and retrieving an agent works as expected."""
        registry = AgentRegistry()
        organizer = MockOrganizerAgent()
        registry.register(organizer)
    
        assert registry.has("organizer") is True
        retrieved = registry.get("organizer")
        assert retrieved == organizer
        assert retrieved.name == "Kooki"
    
    
def test_duplicate_registration_raises():
        """Verify registering two agents with the same agent_type raises ValueError."""
        registry = AgentRegistry()
        registry.register(MockOrganizerAgent())
    
        with pytest.raises(ValueError, match="already registered"):
            registry.register(MockOrganizerAgent())
    
    
def test_get_unregistered_agent_raises():
        """Verify retrieving an unregistered agent raises AgentNotFoundError."""
        registry = AgentRegistry()
    
        assert registry.has("coder") is False
        with pytest.raises(AgentNotFoundError, match="not found in registry"):
            registry.get("coder")
    
    
def test_list_specialists_filters_manager():
        """Verify list_specialists() excludes 'manager' and lists all other specialists."""
        registry = AgentRegistry()
        registry.register(MockManagerAgent())
        registry.register(MockOrganizerAgent())
        registry.register(MockResearcherAgent())
    
        specialists = registry.list_specialists()
        assert "manager" not in specialists
        assert "organizer" in specialists
        assert "researcher" in specialists
        assert len(specialists) == 2


def test_list_all_returns_everything():
        """Verify list_all() returns all registered agents."""
        registry = AgentRegistry()
        registry.register(MockManagerAgent())
        registry.register(MockOrganizerAgent())

        all_agents = registry.list_all()
        assert len(all_agents) == 2