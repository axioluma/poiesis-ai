"""
Linux-native audio volume control tool (TASK-029).
Uses `amixer` with deterministic fallback to in-memory state in headless/CI environments.
"""
import re
import shutil
import subprocess
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger

logger = get_logger("tools.system.volume")

# In-memory fallback state for headless or non-ALSA environments
_SOFTWARE_STATE = {
    "volume": 50,
    "muted": False,
}

RE_VOLUME = re.compile(r"\[(\d+)%\]")
RE_MUTE = re.compile(r"\[(on|off)\]")
RE_WPCTL_VOL = re.compile(r"Volume:\s*([0-9.]+)")


def get_volume() -> int:
    """Retrieve current system audio volume percentage (0-100)."""
    wpctl_bin = shutil.which("wpctl")
    if wpctl_bin:
        try:
            res = subprocess.run(
                [wpctl_bin, "get-volume", "@DEFAULT_AUDIO_SINK@"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            if res.returncode == 0 and res.stdout:
                matches = RE_WPCTL_VOL.findall(res.stdout)
                if matches:
                    vol = int(round(float(matches[0]) * 100))
                    _SOFTWARE_STATE["volume"] = vol
                    _SOFTWARE_STATE["muted"] = "[MUTED]" in res.stdout
                    return vol
        except Exception as e:
            logger.debug("Failed reading wpctl volume", error=str(e))

    amixer_bin = shutil.which("amixer")
    if amixer_bin:
        try:
            res = subprocess.run(
                [amixer_bin, "get", "Master"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
            if res.returncode == 0 and res.stdout:
                matches = RE_VOLUME.findall(res.stdout)
                if matches:
                    vol = int(matches[0])
                    _SOFTWARE_STATE["volume"] = vol
                    return vol
        except Exception as e:
            logger.debug("Failed reading amixer volume", error=str(e))

    return _SOFTWARE_STATE["volume"]


def set_volume(level: int) -> int:
    """Set system audio volume to an absolute percentage (0-100)."""
    clamped = max(0, min(100, int(level)))
    _SOFTWARE_STATE["volume"] = clamped

    wpctl_bin = shutil.which("wpctl")
    if wpctl_bin:
        try:
            subprocess.run(
                [wpctl_bin, "set-volume", "@DEFAULT_AUDIO_SINK@", f"{clamped}%"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed setting wpctl volume", error=str(e))

    amixer_bin = shutil.which("amixer")
    if amixer_bin:
        try:
            subprocess.run(
                [amixer_bin, "set", "Master", f"{clamped}%"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed setting amixer volume", error=str(e))

    return clamped


def adjust_volume(delta: int) -> int:
    """Adjust system audio volume by a relative delta percentage."""
    current = get_volume()
    new_vol = current + int(delta)
    return set_volume(new_vol)


def mute() -> bool:
    """Mute system audio output."""
    _SOFTWARE_STATE["muted"] = True

    wpctl_bin = shutil.which("wpctl")
    if wpctl_bin:
        try:
            subprocess.run(
                [wpctl_bin, "set-mute", "@DEFAULT_AUDIO_SINK@", "1"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed muting wpctl", error=str(e))

    amixer_bin = shutil.which("amixer")
    if amixer_bin:
        try:
            subprocess.run(
                [amixer_bin, "set", "Master", "mute"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed muting amixer", error=str(e))
    return True


def unmute() -> bool:
    """Unmute system audio output."""
    _SOFTWARE_STATE["muted"] = False

    wpctl_bin = shutil.which("wpctl")
    if wpctl_bin:
        try:
            subprocess.run(
                [wpctl_bin, "set-mute", "@DEFAULT_AUDIO_SINK@", "0"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed unmuting wpctl", error=str(e))

    amixer_bin = shutil.which("amixer")
    if amixer_bin:
        try:
            subprocess.run(
                [amixer_bin, "set", "Master", "unmute"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2,
            )
        except Exception as e:
            logger.debug("Failed unmuting amixer", error=str(e))
    return True


from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger

logger = get_logger("tools.system.volume")


class SetVolumeInput(BaseModel):
    level: Optional[int] = Field(
        None,
        validation_alias=AliasChoices("level", "volume", "value", "percentage"),
        description="Target volume level percentage between 0 and 100.",
    )
    change: Optional[int] = Field(
        None,
        validation_alias=AliasChoices("change", "delta", "adjustment", "step"),
        description="Relative adjustment percentage, e.g. -20 to lower by 20%, or +15 to raise by 15%.",
    )


class SetVolumeTool(BaseTool):
    """Tier 2 tool for setting or adjusting system volume."""
    name: str = "set_volume"
    description: str = "Set or adjust system audio volume percentage (0-100) or relative delta."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="set_volume",
        description="Set or adjust system audio volume percentage (0-100) or relative delta.",
        parameters={
            "type": "object",
            "properties": {
                "level": {
                    "type": "integer",
                    "description": "Target volume level percentage between 0 and 100.",
                    "minimum": 0,
                    "maximum": 100,
                },
                "change": {
                    "type": "integer",
                    "description": "Relative adjustment percentage, e.g. -20 to lower by 20%, or +15 to raise by 15%.",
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
            raw_payload = dict(kwargs)
            if level is not None:
                raw_payload["level"] = level
            if change is not None:
                raw_payload["change"] = change
            if delta is not None:
                raw_payload["delta"] = delta
            validated = SetVolumeInput.model_validate(raw_payload)

            if validated.level is not None:
                new_level = set_volume(validated.level)
            elif validated.change is not None:
                new_level = adjust_volume(validated.change)
            else:
                return ToolResult(
                    status="error",
                    error_message="Either 'level' or 'change' must be provided to set_volume.",
                )

            return ToolResult(
                status="success",
                data={
                    "level": new_level,
                    "message": f"Volume set to {new_level}%.",
                },
            )
        except Exception as e:
            logger.error("Error executing set_volume", error=str(e))
            return ToolResult(status="error", error_message=str(e))


class GetVolumeTool(BaseTool):
    """Tier 1 tool for querying current audio volume."""
    name: str = "get_volume"
    description: str = "Retrieve the current system audio volume percentage."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_volume",
        description="Retrieve the current system audio volume percentage.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            vol = get_volume()
            return ToolResult(
                status="success",
                data={"level": vol, "message": f"Current volume is {vol}%."},
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class MuteTool(BaseTool):
    """Tier 2 tool for muting audio output."""
    name: str = "mute"
    description: str = "Mute system audio output."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="mute",
        description="Mute system audio output.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            mute()
            return ToolResult(
                status="success",
                data={"muted": True, "message": "Audio muted."},
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class UnmuteTool(BaseTool):
    """Tier 2 tool for unmuting audio output."""
    name: str = "unmute"
    description: str = "Unmute system audio output."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="unmute",
        description="Unmute system audio output.",
        parameters={"type": "object", "properties": {}, "required": []},
    )

    async def execute(self, **kwargs: Any) -> ToolResult:
        try:
            unmute()
            return ToolResult(
                status="success",
                data={"muted": False, "message": "Audio unmuted."},
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))
