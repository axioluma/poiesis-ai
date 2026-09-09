"""
Unit tests for ToolRegistry.
"""
import pytest
from poiesis.core.tool import BaseTool, ToolResult, PermissionTier
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
    
    
class MockTaskTool(BaseTool):
    name = "create_task"
    description = "Create a new productivity task"
    agent_type = "organizer"
    permission_tier = PermissionTier.LOW
    
    async def execute(self, **kwargs):
        return ToolResult(status="success", data={"id": "task_1"})
    
    
class MockVolumeTool(BaseTool):
        name = "set_volume"
        description = "Set system audio volume"
        agent_type = "manager"
        permission_tier = PermissionTier.MEDIUM
    
        async def execute(self, **kwargs):
            return ToolResult(status="success", data={"volume": kwargs.get("level")})
    
    
def test_tool_registration_and_retrieval():
        """Verify tools can be registered and retrieved by name."""
        registry = ToolRegistry()
        task_tool = MockTaskTool()
        registry.register(task_tool)
    
        retrieved = registry.get("create_task")
        assert retrieved == task_tool
        assert retrieved.name == "create_task"
    
    
def test_duplicate_registration_raises():
        """Verify registering two tools with the same name raises ValueError."""
        registry = ToolRegistry()
        registry.register(MockTaskTool())
        with pytest.raises(ValueError, match="already registered"):
            registry.register(MockTaskTool())
    
    
def test_get_nonexistent_tool_raises():
        """Verify getting an unregistered tool raises KeyError."""
        registry = ToolRegistry()
        with pytest.raises(KeyError, match="not found"):
            registry.get("nonexistent_tool")
    
    
def test_list_for_agent():
        """Verify filtering tools by agent type."""
        registry = ToolRegistry()
        registry.register(MockTaskTool())
        registry.register(MockVolumeTool())
    
        organizer_tools = registry.list_for_agent("organizer")
        assert len(organizer_tools) == 1
        assert organizer_tools[0].name == "create_task"
    
        manager_tools = registry.list_for_agent("manager")
        assert len(manager_tools) == 1
        assert manager_tools[0].name == "set_volume"
    
        empty_tools = registry.list_for_agent("researcher")
        assert empty_tools == []
    
    
def test_get_schemas_for_llm():
        """Verify tool schemas are generated and formatted for LLM consumption."""
        registry = ToolRegistry()
        custom_schema = ToolSchema(
            name="create_task",
            description="Create a new task",
            parameters={
                "type": "object",
                "properties": {"title": {"type": "string"}},
                "required": ["title"],
            },
        )
        registry.register(MockTaskTool(), schema=custom_schema)

        schemas = registry.get_schemas("organizer")
        assert len(schemas) == 1
        assert schemas[0].name == "create_task"
        assert "title" in schemas[0].parameters["properties"]