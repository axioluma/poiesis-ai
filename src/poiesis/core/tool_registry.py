"""
Central tool registry for registering, discovering, and inspecting deterministic tools.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from poiesis.core.tool import BaseTool
    
    
class ToolSchema(BaseModel):
        """Schema definition passed to LLMs for tool calling."""
        name: str
        description: str
        parameters: Dict[str, Any] = Field(
            default_factory=lambda: {
                "type": "object",
                "properties": {},
                "required": [],
            }
        )
    
    
class ToolRegistry:
    """Registry maintaining all available tools organized by name and agent type."""
    def __init__(self) -> None:
            self._tools: Dict[str, BaseTool] = {}
            self._schemas: Dict[str, ToolSchema] = {}
    
    def register(self, tool: BaseTool, schema: Optional[ToolSchema] = None) -> None:
            """
            Register a tool instance.
            
            Args:
                tool: An instance of BaseTool.
                schema: Optional explicit ToolSchema for the LLM. If not provided,
                        a default schema based on tool.name and tool.description is created.
            """
            if tool.name in self._tools:
                raise ValueError(f"Tool with name '{tool.name}' is already registered.")
    
            self._tools[tool.name] = tool
            self._schemas[tool.name] = schema or ToolSchema(
                name=tool.name,
                description=tool.description,
            )
    
    def get(self, name: str) -> BaseTool:
            """Retrieve a registered tool by name."""
            if name not in self._tools:
                raise KeyError(f"Tool '{name}' not found in registry.")
            return self._tools[name]
    
    def list_for_agent(self, agent_type: str) -> List[BaseTool]:
            """Return all tools registered for a specific agent type."""
            return [
                tool for tool in self._tools.values()
                if tool.agent_type == agent_type
            ]
    
    def get_schemas(self, agent_type: str) -> List[ToolSchema]:
        """Return all tool schemas available for a specific agent type for LLM tool calling."""
        return [
            self._schemas[tool.name]
            for tool in self._tools.values()
            if tool.agent_type == agent_type
        ]

    def get_schemas_by_names(self, names: Any) -> List[ToolSchema]:
        """Return tool schemas filtered by a set or list of tool names."""
        name_set = set(names)
        return [
            self._schemas[name]
            for name in name_set
            if name in self._schemas
        ]
    
    def list_all(self) -> List[BaseTool]:
        """Return all registered tools across all agents."""
        return list(self._tools.values())
    
    def clear(self) -> None:
        """Clear all registered tools (primarily used in testing)."""
        self._tools.clear()
        self._schemas.clear()