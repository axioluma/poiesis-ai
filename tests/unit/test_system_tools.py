"""
Unit and integration tests for Level A computer control tools (TASK-029).
Tests volume, brightness, system telemetry, screenshot capture, and application whitelisting.
"""
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role
from poiesis.core.tool import PermissionTier
from poiesis.core.tool_registry import ToolRegistry
from poiesis.manager.manager import ManagerAgent
from poiesis.tools.system import (
    CloseAppTool,
    GetBatteryTool,
    GetBluetoothTool,
    GetBrightnessTool,
    GetVolumeTool,
    GetWifiTool,
    MuteTool,
    OpenAppTool,
    ScreenshotTool,
    SetBrightnessTool,
    SetVolumeTool,
    SystemInfoTool,
    UnmuteTool,
    adjust_brightness,
    adjust_volume,
    close_application,
    get_battery_status,
    get_bluetooth_status,
    get_brightness,
    get_system_info,
    get_volume,
    get_wifi_status,
    is_app_approved,
    mute,
    open_application,
    register_system_tools,
    set_brightness,
    set_volume,
    take_screenshot,
    unmute,
)


# --- 1. Volume Tests ---

def test_volume_get_and_set():
    """Verify get_volume and set_volume bounds clamping."""
    current = get_volume()
    assert isinstance(current, int)
    assert 0 <= current <= 100

    new_vol = set_volume(45)
    assert new_vol == 45
    assert get_volume() == 45

    # Clamping
    assert set_volume(150) == 100
    assert set_volume(-20) == 0

    # Adjust relative
    set_volume(50)
    adjusted = adjust_volume(-20)
    assert adjusted == 30
    assert get_volume() == 30


def test_volume_mute_unmute():
    """Verify mute and unmute return True."""
    assert mute() is True
    assert unmute() is True


@pytest.mark.asyncio
async def test_volume_tools():
    """Verify volume BaseTool classes and relative adjustment."""
    set_tool = SetVolumeTool()
    assert set_tool.permission_tier == PermissionTier.MEDIUM

    # Relative adjustment -20 ("Lower the volume by 20%")
    set_volume(70)
    res = await set_tool.execute(change=-20)
    assert res.status == "success"
    assert res.data["level"] == 50

    # Absolute setting
    res2 = await set_tool.execute(level=80)
    assert res2.status == "success"
    assert res2.data["level"] == 80

    # Get tool
    get_tool = GetVolumeTool()
    assert get_tool.permission_tier == PermissionTier.LOW
    res3 = await get_tool.execute()
    assert res3.status == "success"
    assert res3.data["level"] == 80

    # Mute / Unmute tools
    mute_tool = MuteTool()
    assert mute_tool.permission_tier == PermissionTier.MEDIUM
    res_mute = await mute_tool.execute()
    assert res_mute.status == "success"
    assert res_mute.data["muted"] is True

    unmute_tool = UnmuteTool()
    assert unmute_tool.permission_tier == PermissionTier.MEDIUM
    res_unmute = await unmute_tool.execute()
    assert res_unmute.status == "success"
    assert res_unmute.data["muted"] is False


# --- 2. Brightness Tests ---

def test_brightness_get_and_set():
    """Verify get_brightness and set_brightness bounds clamping."""
    cur = get_brightness()
    assert isinstance(cur, int)
    assert 0 <= cur <= 100

    new_b = set_brightness(65)
    assert new_b == 65

    # Bounds
    assert set_brightness(120) == 100
    assert set_brightness(-10) == 0

    # Relative delta
    set_brightness(50)
    assert adjust_brightness(15) == 65


@pytest.mark.asyncio
async def test_brightness_tools():
    """Verify Brightness tool execution, error path, and tiers."""
    set_tool = SetBrightnessTool()
    assert set_tool.permission_tier == PermissionTier.MEDIUM

    # Error path (no arguments)
    res_err = await set_tool.execute()
    assert res_err.status == "error"
    assert "Either 'level' or 'change'" in res_err.error_message

    # Happy path
    res = await set_tool.execute(level=55)
    assert res.status == "success"
    assert res.data["level"] == 55

    res_rel = await set_tool.execute(change=-10)
    assert res_rel.status == "success"
    # Account for hardware backlight step quantization (e.g. 54% -> 44%)
    assert abs(res_rel.data["level"] - 45) <= 1

    get_tool = GetBrightnessTool()
    assert get_tool.permission_tier == PermissionTier.LOW
    res_get = await get_tool.execute()
    assert res_get.status == "success"
    assert abs(res_get.data["level"] - res_rel.data["level"]) <= 1


# --- 3. System Info Tests ---

def test_system_info_queries():
    """Verify battery, wifi, bluetooth, and aggregate telemetry functions."""
    bat = get_battery_status()
    assert isinstance(bat, dict)
    assert "percentage" in bat
    assert "status" in bat

    wifi = get_wifi_status()
    assert isinstance(wifi, dict)
    assert "connected" in wifi

    bt = get_bluetooth_status()
    assert isinstance(bt, dict)
    assert "enabled" in bt

    info = get_system_info()
    assert "os" in info
    assert "platform" in info
    assert "cpu_count" in info
    assert "battery" in info
    assert "wifi" in info
    assert "bluetooth" in info


@pytest.mark.asyncio
async def test_system_info_tools():
    """Verify SystemInfo tools execution and Tier 1 assignment."""
    sys_tool = SystemInfoTool()
    assert sys_tool.permission_tier == PermissionTier.LOW
    res = await sys_tool.execute()
    assert res.status == "success"
    assert "os" in res.data

    bat_tool = GetBatteryTool()
    assert bat_tool.permission_tier == PermissionTier.LOW
    res_bat = await bat_tool.execute()
    assert res_bat.status == "success"
    assert "percentage" in res_bat.data

    wifi_tool = GetWifiTool()
    assert wifi_tool.permission_tier == PermissionTier.LOW
    res_wifi = await wifi_tool.execute()
    assert res_wifi.status == "success"

    bt_tool = GetBluetoothTool()
    assert bt_tool.permission_tier == PermissionTier.LOW
    res_bt = await bt_tool.execute()
    assert res_bt.status == "success"


# --- 4. Screenshot Tests ---

def test_screenshot_generation(tmp_path):
    """Verify screenshot returns valid PNG bytes and writes to disk."""
    png_bytes = take_screenshot(filename="test_shot.png", save_dir=tmp_path)
    assert isinstance(png_bytes, bytes)
    # Check PNG magic bytes: \x89PNG\r\n\x1a\n
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    target_file = tmp_path / "test_shot.png"
    assert target_file.exists()
    assert target_file.stat().st_size > 0


@pytest.mark.asyncio
async def test_screenshot_tool(tmp_path):
    """Verify ScreenshotTool creates a file and returns success with path."""
    with patch("poiesis.tools.system.screenshot.settings.SCREENSHOTS_PATH", tmp_path):
        tool = ScreenshotTool()
        assert tool.permission_tier == PermissionTier.MEDIUM

        res = await tool.execute(filename="report.png")
        assert res.status == "success"
        assert "report.png" in res.data["filename"]
        assert Path(res.data["file_path"]).exists()


# --- 5. Application Whitelist & Control Tests ---

def test_app_whitelist_enforcement():
    """Verify whitelist checks approve safe apps and reject unknown apps."""
    assert is_app_approved("spotify") is True
    assert is_app_approved("terminal") is True
    assert is_app_approved("browser") is True
    assert is_app_approved("firefox") is True
    assert is_app_approved("calculator") is True

    # Disallowed apps
    assert is_app_approved("malicious_worm") is False
    assert is_app_approved("rm") is False
    assert is_app_approved("bash") is False

    # open_application raises on non-whitelisted apps
    with pytest.raises(ValueError, match="not in the approved whitelist"):
        open_application("rm")

    with pytest.raises(ValueError, match="not in the approved whitelist"):
        close_application("rm")


@pytest.mark.asyncio
async def test_app_tools_permissions_and_execution():
    """Verify OpenAppTool (Tier 2) and CloseAppTool (Tier 3) execution."""
    open_tool = OpenAppTool()
    close_tool = CloseAppTool()

    assert open_tool.permission_tier == PermissionTier.MEDIUM
    assert close_tool.permission_tier == PermissionTier.HIGH

    # Non-whitelisted rejection
    res_bad = await open_tool.execute(name="unapproved_script")
    assert res_bad.status == "error"
    assert "whitelist" in res_bad.error_message

    res_bad_close = await close_tool.execute(name="unapproved_script")
    assert res_bad_close.status == "error"
    assert "whitelist" in res_bad_close.error_message

    # Approved apps with mocked execution
    with patch("poiesis.tools.system.apps.subprocess.Popen") as mock_popen:
        res_open = await open_tool.execute(name="spotify")
        assert res_open.status == "success"
        assert res_open.data["app"] == "spotify"
        mock_popen.assert_called_once()

    with patch("poiesis.tools.system.apps.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        res_close = await close_tool.execute(name="spotify")
        assert res_close.status == "success"
        assert res_close.data["app"] == "spotify"


# --- 6. Tool Registry Integration Tests ---

def test_register_system_tools():
    """Verify register_system_tools adds all 13 tools to the registry."""
    registry = ToolRegistry()
    register_system_tools(registry)

    manager_tools = registry.list_for_agent("manager")
    tool_names = {t.name for t in manager_tools}

    expected_tools = {
        "set_volume",
        "get_volume",
        "mute",
        "unmute",
        "set_brightness",
        "get_brightness",
        "get_system_info",
        "get_battery_status",
        "get_wifi_status",
        "get_bluetooth_status",
        "take_screenshot",
        "open_application",
        "close_application",
    }
    assert expected_tools.issubset(tool_names)


# --- 7. Acceptance Criteria Integration with ManagerAgent ---

@pytest.mark.asyncio
async def test_manager_lower_volume_by_20_percent():
    """
    Acceptance Criterion:
    - 'Lower the volume by 20%' works on Linux
    """
    from poiesis.core.message import ToolCall
    from poiesis.llm.client import BaseLLMClient
    from poiesis.llm.models import LLMResponse

    class MockLLM(BaseLLMClient):
        async def generate(self, messages, tools=None, context=None):
            return LLMResponse(
                tool_calls=[ToolCall(id="call_v", name="set_volume", arguments={"change": -20})]
            )
        async def stream(self, messages, context=None):
            yield ""
        async def generate_structured(self, messages, schema, context=None):
            return schema()

    set_volume(80)
    registry = ToolRegistry()
    register_system_tools(registry)

    manager = ManagerAgent(
        llm=MockLLM(),
        tool_registry=registry,
    )

    msg = Message(role=Role.USER, content="Lower the volume by 20%")
    resp = await manager.run(msg)

    assert resp.agent_name == "manager"
    assert "Volume set to 60%." in resp.content
    assert get_volume() == 60


@pytest.mark.asyncio
async def test_manager_take_screenshot(tmp_path):
    """
    Acceptance Criterion:
    - 'Take a screenshot' saves a file and confirms verbally
    """
    from poiesis.core.message import ToolCall
    from poiesis.llm.client import BaseLLMClient
    from poiesis.llm.models import LLMResponse

    class MockLLM(BaseLLMClient):
        async def generate(self, messages, tools=None, context=None):
            return LLMResponse(
                tool_calls=[ToolCall(id="call_s", name="take_screenshot", arguments={"filename": "user_screen.png"})]
            )
        async def stream(self, messages, context=None):
            yield ""
        async def generate_structured(self, messages, schema, context=None):
            return schema()

    with patch("poiesis.tools.system.screenshot.settings.SCREENSHOTS_PATH", tmp_path):
        registry = ToolRegistry()
        register_system_tools(registry)

        manager = ManagerAgent(
            llm=MockLLM(),
            tool_registry=registry,
        )

        msg = Message(role=Role.USER, content="Take a screenshot")
        resp = await manager.run(msg)

        assert resp.agent_name == "manager"
        assert "Screenshot captured successfully" in resp.content
        assert (tmp_path / "user_screen.png").exists()


@pytest.mark.asyncio
async def test_manager_open_spotify_whitelist():
    """
    Acceptance Criterion:
    - 'Open Spotify' only works if Spotify is in the approved app list
    """
    from poiesis.core.message import ToolCall
    from poiesis.llm.client import BaseLLMClient
    from poiesis.llm.models import LLMResponse

    class MockLLM(BaseLLMClient):
        def __init__(self, target_app):
            self.target_app = target_app
        async def generate(self, messages, tools=None, context=None):
            return LLMResponse(
                tool_calls=[ToolCall(id="call_a", name="open_application", arguments={"name": self.target_app})]
            )
        async def stream(self, messages, context=None):
            yield ""
        async def generate_structured(self, messages, schema, context=None):
            return schema()

    registry = ToolRegistry()
    register_system_tools(registry)

    # 1. Spotify is in approved app list -> works
    manager_spotify = ManagerAgent(
        llm=MockLLM("spotify"),
        tool_registry=registry,
    )
    with patch("poiesis.tools.system.apps.subprocess.Popen"):
        resp_spotify = await manager_spotify.run(Message(role=Role.USER, content="Open Spotify"))
        assert resp_spotify.agent_name == "manager"
        assert "Opened spotify." in resp_spotify.content

    # 2. Unapproved app -> rejected
    manager_evil = ManagerAgent(
        llm=MockLLM("unauthorized_app"),
        tool_registry=registry,
    )
    resp_evil = await manager_evil.run(Message(role=Role.USER, content="Open unauthorized_app"))
    assert "whitelist" in resp_evil.content

