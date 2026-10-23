"""
Linux application launcher and terminator tool with whitelist enforcement (TASK-029).
Ensures only user-approved applications can be launched or closed.
"""
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from poiesis.config import settings
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger

logger = get_logger("tools.system.apps")

# Canonical binary command mappings for common desktop applications
APP_COMMAND_MAP: Dict[str, List[str]] = {
    "spotify": ["spotify"],
    "terminal": ["gnome-terminal", "x-terminal-emulator", "xterm"],
    "gnome-terminal": ["gnome-terminal"],
    "browser": ["xdg-open", "firefox", "google-chrome", "chromium-browser"],
    "firefox": ["firefox"],
    "chrome": ["google-chrome", "google-chrome-stable", "chromium-browser", "chrome"],
    "google-chrome": ["google-chrome", "google-chrome-stable"],
    "code": ["code"],
    "vscode": ["code"],
    "calculator": ["gnome-calculator", "kcalc", "calc"],
    "gnome-calculator": ["gnome-calculator"],
    "gedit": ["gedit"],
    "text-editor": ["gnome-text-editor", "gedit", "kate"],
}


def is_app_approved(name: str) -> bool:
    """Verify if the requested application name is present in settings.APPROVED_APPLICATIONS."""
    clean_name = name.strip().lower()
    approved = [app.strip().lower() for app in settings.APPROVED_APPLICATIONS]
    return clean_name in approved


def resolve_binary(name: str) -> Optional[List[str]]:
    """Resolve the executable command line for an approved application."""
    clean_name = name.strip().lower()
    candidates = APP_COMMAND_MAP.get(clean_name, [clean_name])

    for candidate in candidates:
        if candidate == "xdg-open":
            return ["xdg-open", "https://www.google.com"]
        bin_path = shutil.which(candidate)
        if bin_path:
            return [bin_path]

    return None


def open_application(name: str) -> bool:
    """
    Launch an approved desktop application safely.
    Raises ValueError if application is not in the approved whitelist.
    Raises FileNotFoundError if the binary is not installed on the system.
    """
    clean_name = name.strip().lower()
    if not is_app_approved(clean_name):
        raise ValueError(f"Application '{name}' is not in the approved whitelist.")

    cmd = resolve_binary(clean_name)
    if not cmd:
        raise FileNotFoundError(f"Application '{name}' is not installed on this system.")

    try:
        subprocess.Popen(
            cmd,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        logger.info("Launched application successfully", app=clean_name, cmd=cmd)
        return True
    except Exception as e:
        logger.error("Failed to launch application", app=clean_name, error=str(e))
        raise RuntimeError(f"Failed to launch '{name}': {e}") from e


def close_application(name: str) -> bool:
    """
    Terminate an approved desktop application safely.
    Returns True if the application was found and closed, False if not running.
    Raises ValueError if application is not in the approved whitelist.
    """
    clean_name = name.strip().lower()
    if not is_app_approved(clean_name):
        raise ValueError(f"Application '{name}' is not in the approved whitelist.")

    cmd_candidates = APP_COMMAND_MAP.get(clean_name, [clean_name])

    pkill_bin = shutil.which("pkill")
    if pkill_bin:
        try:
            terminated = False
            for target_proc in cmd_candidates:
                res = subprocess.run(
                    [pkill_bin, "-f", target_proc],
                    capture_output=True,
                    check=False,
                    timeout=3,
                )
                if res.returncode == 0:
                    terminated = True

            if terminated:
                logger.info("Closed application via pkill", app=clean_name)
                return True
            else:
                logger.info("Application is not running", app=clean_name)
                return False
        except Exception as e:
            logger.error("Failed to close application", app=clean_name, error=str(e))
            raise RuntimeError(f"Failed to close '{name}': {e}") from e

    return False


class OpenAppTool(BaseTool):
    """Tier 2 tool for launching approved desktop applications."""
    name: str = "open_application"
    description: str = "Launch an approved application (e.g. spotify, browser, terminal, code, calculator)."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="open_application",
        description="Launch an approved application from the whitelist.",
        parameters={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the approved application to open (e.g. 'spotify', 'terminal', 'browser').",
                },
            },
            "required": ["name"],
        },
    )

    async def execute(self, name: str, **kwargs: Any) -> ToolResult:
        if not is_app_approved(name):
            msg = f"Application '{name}' is not in the approved whitelist."
            logger.warning("Rejected non-whitelisted application launch", app=name)
            return ToolResult(status="error", error_message=msg)

        try:
            open_application(name)
            return ToolResult(
                status="success",
                data={"app": name, "message": f"Opened {name}."},
            )
        except FileNotFoundError:
            return ToolResult(
                status="error",
                error_message=f"Could not open {name} because it is not installed.",
            )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))


class CloseAppTool(BaseTool):
    """Tier 3 tool for closing desktop applications (requires user confirmation)."""
    name: str = "close_application"
    description: str = "Close or terminate an approved application. Requires confirmation."
    agent_type: str = "manager"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="close_application",
        description="Close or terminate an approved desktop application.",
        parameters={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the approved application to close (e.g. 'spotify', 'browser').",
                },
            },
            "required": ["name"],
        },
    )

    async def execute(self, name: str, **kwargs: Any) -> ToolResult:
        if not is_app_approved(name):
            msg = f"Application '{name}' is not in the approved whitelist."
            logger.warning("Rejected non-whitelisted application close", app=name)
            return ToolResult(status="error", error_message=msg)

        try:
            closed = close_application(name)
            if closed:
                return ToolResult(
                    status="success",
                    data={"app": name, "message": f"Closed {name}."},
                )
            else:
                return ToolResult(
                    status="success",
                    data={"app": name, "message": f"{name.capitalize()} is not currently running."},
                )
        except Exception as e:
            return ToolResult(status="error", error_message=str(e))
