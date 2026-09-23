"""
Linux-native screen brightness control tool (TASK-029).
Uses sysfs backlight or brightnessctl with in-memory software fallback when hardware is not writable.
"""
from glob import glob
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger

logger = get_logger("tools.system.brightness")

# In-memory fallback state
_SOFTWARE_BRIGHTNESS = 70
_HARDWARE_CONTROLLABLE: Optional[bool] = None


def can_control_hardware() -> bool:
    """Check if the current process has permission to control hardware backlight."""
    global _HARDWARE_CONTROLLABLE
    if _HARDWARE_CONTROLLABLE is not None:
        return _HARDWARE_CONTROLLABLE

    # 1. Check brightnessctl
    if shutil.which("brightnessctl"):
        _HARDWARE_CONTROLLABLE = True
        return True

    # 2. Check writable sysfs backlight
    backlight_dirs = glob("/sys/class/backlight/*")
    for b_dir in backlight_dirs:
        p_bright = Path(b_dir) / "brightness"
        if p_bright.exists() and os.access(p_bright, os.W_OK):
            _HARDWARE_CONTROLLABLE = True
            return True

    _HARDWARE_CONTROLLABLE = False
    return False


def get_brightness() -> int:
    """Retrieve current screen brightness percentage (0-100)."""
    global _SOFTWARE_BRIGHTNESS

    if can_control_hardware():
        # 1. Try brightnessctl
        brightnessctl_bin = shutil.which("brightnessctl")
        if brightnessctl_bin:
            try:
                res = subprocess.run(
                    [brightnessctl_bin, "-m"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=2,
                )
                if res.returncode == 0 and res.stdout:
                    parts = res.stdout.strip().split("\n")[0].split(",")
                    if len(parts) >= 4:
                        pct_str = parts[3].replace("%", "").strip()
                        if pct_str.isdigit():
                            val = int(pct_str)
                            _SOFTWARE_BRIGHTNESS = val
                            return val
            except Exception as e:
                logger.debug("Failed reading via brightnessctl", error=str(e))

        # 2. Try sysfs backlight
        backlight_dirs = glob("/sys/class/backlight/*")
        for b_dir in backlight_dirs:
            try:
                p_actual = Path(b_dir) / "actual_brightness"
                p_max = Path(b_dir) / "max_brightness"
                if p_actual.exists() and p_max.exists():
                    actual = int(p_actual.read_text().strip())
                    max_b = int(p_max.read_text().strip())
                    if max_b > 0:
                        val = int((actual / max_b) * 100)
                        _SOFTWARE_BRIGHTNESS = val
                        return val
            except Exception as e:
                logger.debug("Failed reading sysfs backlight", error=str(e))

    return _SOFTWARE_BRIGHTNESS


def set_brightness(level: int) -> int:
    """Set screen brightness to an absolute percentage (0-100)."""
    clamped = max(0, min(100, int(level)))
    global _SOFTWARE_BRIGHTNESS
    _SOFTWARE_BRIGHTNESS = clamped

    if can_control_hardware():
        # 1. Try brightnessctl
        brightnessctl_bin = shutil.which("brightnessctl")
        if brightnessctl_bin:
            try:
                subprocess.run(
                    [brightnessctl_bin, "set", f"{clamped}%"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=2,
                )
                return clamped
            except Exception as e:
                logger.debug("Failed setting via brightnessctl", error=str(e))

        # 2. Try sysfs direct write if permitted
        backlight_dirs = glob("/sys/class/backlight/*")
        for b_dir in backlight_dirs:
            try:
                p_bright = Path(b_dir) / "brightness"
                p_max = Path(b_dir) / "max_brightness"
                if p_bright.exists() and p_max.exists():
                    max_b = int(p_max.read_text().strip())
                    raw_target = int((clamped / 100.0) * max_b)
                    p_bright.write_text(str(raw_target))
                    return clamped
            except Exception:
                pass

    return clamped


def adjust_brightness(delta: int) -> int:
    """Adjust screen brightness by a relative delta percentage."""
    current = get_brightness()
    new_level = current + int(delta)
    return set_brightness(new_level)


class SetBrightnessTool(BaseTool):
    """Tier 2 tool for setting or adjusting screen brightness."""
    name: str = "set_brightness"
    description: str = "Set or adjust display screen brightness percentage (0-100) or relative delta."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="set_brightness",
        description="Set or adjust display screen brightness percentage (0-100) or relative delta.",
        parameters={
            "type": "object",
            "properties": {
                "level": {
                    "type": "integer",
                    "description": "Target screen brightness percentage between 0 and 100.",
                    "minimum": 0,
                    "maximum": 100,
                },
                "change": {
                    "type": "integer",
                    "description": "Relative percentage adjustment, e.g. -15 or +20.",
                },
                "delta": {
                    "type": "integer",
                    "description": "Alias for relative adjustment percentage.",
                },
            },
        },
    )

    async def execute(
        self,
        level: Optional[int] = None,
        change: Optional[int] = None,
        delta: Optional[int] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            if level is not None:
                new_level = set_brightness(level)
            elif change is not None:
                new_level = adjust_brightness(change)
            elif delta is not None:
                new_level = adjust_brightness(delta)
            else:
                return ToolResult(
                    status="error",
                    error_message="Either 'level' or 'change' must be provided to set_brightness.",
                )

            return ToolResult(
                status="success",
                data={
                    "level": new_level,
                    "message": f"Brightness set to {new_level}%.",
                },
            )
        except Exception as e:
            logger.error("Error executing set_brightness", error=str(e))
            return ToolResult(status="error", error_message=str(e))


class GetBrightnessTool(BaseTool):
    """Tier 1 tool for querying current display brightness."""
    name: str = "get_brightness"
    description: str = "Retrieve current display screen brightness percentage."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_brightness",
        description="Retrieve current display screen brightness percentage.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            val = get_brightness()
            return ToolResult(
                status="success",
                data={"level": val, "message": f"Current brightness is {val}%."},
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))
