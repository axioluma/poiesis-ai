"""
System tools package for Level A computer control (TASK-029).
Exports audio volume, screen brightness, screenshot, system telemetry, and app tools.
"""
from poiesis.core.tool_registry import ToolRegistry
from poiesis.tools.system.apps import (
    CloseAppTool,
    OpenAppTool,
    close_application,
    is_app_approved,
    open_application,
)
from poiesis.tools.system.brightness import (
    GetBrightnessTool,
    SetBrightnessTool,
    adjust_brightness,
    get_brightness,
    set_brightness,
)
from poiesis.tools.system.screenshot import (
    ScreenshotTool,
    take_screenshot,
)
from poiesis.tools.system.system_info import (
    GetBatteryTool,
    GetBluetoothTool,
    GetWifiTool,
    SystemInfoTool,
    get_battery_status,
    get_bluetooth_status,
    get_system_info,
    get_wifi_status,
)
from poiesis.tools.system.volume import (
    GetVolumeTool,
    MuteTool,
    SetVolumeTool,
    UnmuteTool,
    adjust_volume,
    get_volume,
    mute,
    set_volume,
    unmute,
)

__all__ = [
    # Volume
    "get_volume",
    "set_volume",
    "adjust_volume",
    "mute",
    "unmute",
    "SetVolumeTool",
    "GetVolumeTool",
    "MuteTool",
    "UnmuteTool",
    # Brightness
    "get_brightness",
    "set_brightness",
    "adjust_brightness",
    "SetBrightnessTool",
    "GetBrightnessTool",
    # System info
    "get_battery_status",
    "get_wifi_status",
    "get_bluetooth_status",
    "get_system_info",
    "SystemInfoTool",
    "GetBatteryTool",
    "GetWifiTool",
    "GetBluetoothTool",
    # Screenshot
    "take_screenshot",
    "ScreenshotTool",
    # Apps
    "open_application",
    "close_application",
    "is_app_approved",
    "OpenAppTool",
    "CloseAppTool",
    # Registration helper
    "register_system_tools",
]


def register_system_tools(registry: ToolRegistry) -> None:
    """Register all Level A system control tools for the Manager agent."""
    tools = [
        SetVolumeTool(),
        GetVolumeTool(),
        MuteTool(),
        UnmuteTool(),
        SetBrightnessTool(),
        GetBrightnessTool(),
        SystemInfoTool(),
        GetBatteryTool(),
        GetWifiTool(),
        GetBluetoothTool(),
        ScreenshotTool(),
        OpenAppTool(),
        CloseAppTool(),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
