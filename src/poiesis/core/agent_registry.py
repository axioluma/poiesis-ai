"""
Central agent registry for registering, resolving, and discovering agents and specialists.
"""
from typing import Dict, List
from poiesis.core.agent import BaseAgent
from poiesis.core.exceptions import AgentNotFoundError
    
    
class AgentRegistry:
    """Registry managing available reasoning agents and specialists."""
    
    def __init__(self) -> None:
            self._agents: Dict[str, BaseAgent] = {}
    
    def register(self, agent: BaseAgent) -> None:
            """
            Register an agent instance by its agent_type.
            
            Args:
                agent: An instance of BaseAgent.
            """
            if agent.agent_type in self._agents:
                raise ValueError(f"Agent with type '{agent.agent_type}' is already registered.")
    
            self._agents[agent.agent_type] = agent
    
    def get(self, agent_type: str) -> BaseAgent:
            """
            Retrieve an agent by its agent_type.
            
            Raises:
                AgentNotFoundError: If no agent of agent_type is registered.
            """
            if agent_type not in self._agents:
                raise AgentNotFoundError(f"Agent '{agent_type}' not found in registry.")
            return self._agents[agent_type]
    
    def has(self, agent_type: str) -> bool:
            """Check if an agent of agent_type is registered."""
            return agent_type in self._agents
    
    def list_specialists(self) -> List[str]:
            """
            Return all registered specialist agent types (excludes the orchestrating 'manager').
            """
            return [
                agent_type for agent_type in self._agents.keys()
                if agent_type != "manager"
            ]
    
    def list_all(self) -> List[BaseAgent]:
            """Return all registered agents including manager."""
            return list(self._agents.values())
    
    def clear(self) -> None:
            """Clear all registered agents (used primarily in test setups)."""
            self._agents.clear()