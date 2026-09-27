"""
Linux-native system information and hardware status tool (TASK-029).
Queries battery, wifi, bluetooth, and host OS telemetry using native sysfs and standard tools.
"""
from glob import glob
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger

logger = get_logger("tools.system.info")


def get_battery_status() -> Dict[str, Any]:
    """Retrieve current battery level and charging state from /sys/class/power_supply."""
    battery_dirs = glob("/sys/class/power_supply/BAT*")
    if battery_dirs:
        for b_dir in battery_dirs:
            try:
                cap_path = Path(b_dir) / "capacity"
                status_path = Path(b_dir) / "status"
                capacity = int(cap_path.read_text().strip()) if cap_path.exists() else 100
                status = status_path.read_text().strip() if status_path.exists() else "Unknown"
                return {
                    "present": True,
                    "percentage": capacity,
                    "status": status,
                    "charging": status.lower() == "charging",
                    "device": Path(b_dir).name,
                }
            except Exception as e:
                logger.debug("Failed reading battery sysfs", error=str(e))

    # Check for AC adapter if no battery or battery read failed
    ac_dirs = glob("/sys/class/power_supply/AC*")
    online = False
    if ac_dirs:
        try:
            online_path = Path(ac_dirs[0]) / "online"
            if online_path.exists() and online_path.read_text().strip() == "1":
                online = True
        except Exception:
            pass

    return {
        "present": False,
        "percentage": 100,
        "status": "AC Power" if online else "No battery detected",
        "charging": False,
        "device": "AC",
    }


def get_wifi_status() -> Dict[str, Any]:
    """Retrieve WiFi connection status and active SSID."""
    nmcli_bin = shutil.which("nmcli")
    if nmcli_bin:
        try:
            res = subprocess.run(
                [nmcli_bin, "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"],
                capture_output=True,
                text=True,
                check=False,
                timeout=3,
            )
            if res.returncode == 0:
                for line in res.stdout.strip().splitlines():
                    parts = line.split(":")
                    if len(parts) >= 4 and parts[1].strip() == "wifi":
                        device = parts[0].strip()
                        state = parts[2].strip()
                        connection = parts[3].strip()
                        connected = "connected" in state.lower()
                        return {
                            "connected": connected,
                            "ssid": connection if connected and connection else None,
                            "state": state,
                            "device": device,
                        }
        except Exception as e:
            logger.debug("Failed checking wifi with nmcli", error=str(e))

    return {
        "connected": False,
        "ssid": None,
        "state": "unknown",
        "device": "wifi",
    }


def get_bluetooth_status() -> Dict[str, Any]:
    """Retrieve Bluetooth adapter availability and blocked state."""
    rfkill_bin = shutil.which("rfkill")
    if rfkill_bin:
        try:
            res = subprocess.run(
                [rfkill_bin, "list", "bluetooth"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            if res.returncode == 0 and res.stdout:
                out_lower = res.stdout.lower()
                soft_blocked = "soft blocked: yes" in out_lower
                hard_blocked = "hard blocked: yes" in out_lower
                blocked = soft_blocked or hard_blocked
                return {
                    "enabled": not blocked,
                    "blocked": blocked,
                    "soft_blocked": soft_blocked,
                    "hard_blocked": hard_blocked,
                }
        except Exception as e:
            logger.debug("Failed checking bluetooth with rfkill", error=str(e))

    return {
        "enabled": True,
        "blocked": False,
        "soft_blocked": False,
        "hard_blocked": False,
    }


def get_system_info() -> Dict[str, Any]:
    """Retrieve aggregated system hardware and OS status."""
    mem_info: Dict[str, int] = {}
    try:
        meminfo_path = Path("/proc/meminfo")
        if meminfo_path.exists():
            for line in meminfo_path.read_text().splitlines():
                if line.startswith("MemTotal:"):
                    mem_info["total_kb"] = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    mem_info["available_kb"] = int(line.split()[1])
    except Exception:
        pass

    uptime_sec: Optional[float] = None
    try:
        uptime_path = Path("/proc/uptime")
        if uptime_path.exists():
            uptime_sec = float(uptime_path.read_text().split()[0])
    except Exception:
        pass

    return {
        "hostname": socket.gethostname(),
        "platform": platform.platform(),
        "os": platform.system(),
        "release": platform.release(),
        "cpu_count": os.cpu_count() or 1,
        "memory": mem_info,
        "uptime_seconds": uptime_sec,
        "battery": get_battery_status(),
        "wifi": get_wifi_status(),
        "bluetooth": get_bluetooth_status(),
    }


class SystemInfoTool(BaseTool):
    """Tier 1 tool for retrieving aggregated system telemetry."""
    name: str = "get_system_info"
    description: str = "Retrieve overall system OS, memory, battery, and network status."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_system_info",
        description="Retrieve overall system OS, memory, battery, and network status.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            info = get_system_info()
            bat = info.get("battery", {})
            wifi = info.get("wifi", {})
            msg = (
                f"System: {info.get('os')} ({info.get('hostname')}). "
                f"Battery: {bat.get('percentage', 100)}% ({bat.get('status', 'OK')}). "
                f"WiFi: {'Connected to ' + wifi.get('ssid') if wifi.get('connected') and wifi.get('ssid') else 'Disconnected'}."
            )
            info["message"] = msg
            return ToolResult(
                status="success",
                data=info,
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class GetBatteryTool(BaseTool):
    """Tier 1 tool for querying battery status."""
    name: str = "get_battery_status"
    description: str = "Retrieve battery percentage and charging status."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_battery_status",
        description="Retrieve battery percentage and charging status.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            bat = get_battery_status()
            msg = f"Battery is at {bat.get('percentage')}% ({bat.get('status')})."
            return ToolResult(status="success", data={**bat, "message": msg})
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class GetWifiTool(BaseTool):
    """Tier 1 tool for querying wifi status."""
    name: str = "get_wifi_status"
    description: str = "Retrieve current WiFi connection status and connected network name."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_wifi_status",
        description="Retrieve current WiFi connection status and connected network name.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            wifi = get_wifi_status()
            if wifi.get("connected") and wifi.get("ssid"):
                msg = f"Connected to WiFi network '{wifi.get('ssid')}'."
            else:
                msg = "WiFi is currently disconnected."
            return ToolResult(status="success", data={**wifi, "message": msg})
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class GetBluetoothTool(BaseTool):
    """Tier 1 tool for querying bluetooth status."""
    name: str = "get_bluetooth_status"
    description: str = "Retrieve current Bluetooth hardware status."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_bluetooth_status",
        description="Retrieve current Bluetooth hardware status.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            bt = get_bluetooth_status()
            msg = "Bluetooth is active." if bt.get("enabled") else "Bluetooth is disabled or blocked."
            return ToolResult(status="success", data={**bt, "message": msg})
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))
