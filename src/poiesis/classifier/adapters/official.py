"""
Official Laya Adapter.

Wraps the official open-source laya engine (convaiinnovations/laya)
with dual execution modes:
1. GPU Engine (laya.Agent / laya.Router with CUDA on RTX 4050, ~15-25ms)
2. CPU Engine (CPU execution via torch / onnxruntime fallback, ~25-35ms)
3. Model Auto-Discovery: checks ./models/laya/ first, then cache.
4. Single-pass evaluation of Route, Action, and Safety proposition.
"""

from __future__ import annotations

import logging
import math
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import torch

from poiesis.classifier.config import LayaConfig
from poiesis.classifier.schemas import (
    ChoiceOptionProbability,
    ClassificationDecision,
    FillerChoice,
    IntentAction,
    RouteChoice,
    TranscriptStage,
)

logger = logging.getLogger(__name__)


class OfficialLayaAdapter:
    """
    Wraps the official convaiinnovations/laya model for fast System 1 typed decisions.
    Executes route classification, intent action identification, and safe direct execution
    propositions in a single parallel pass.
    """

    def __init__(self, config: LayaConfig, model_path: Optional[str] = None):
        from poiesis.config import settings

        self.config = config
        self.model_path = model_path or self._resolve_model_path()
        self.device = self._resolve_device()
        self.agent: Any = None
        is_enabled = self.config.enabled or getattr(settings, "ENABLE_LAYA_ROUTER", False)
        if is_enabled:
            self._init_agent()

    def _resolve_model_path(self) -> str:
        """
        Check settings.MODELS_DIR / 'laya' and ./models/laya/ first for local model checkpoints,
        otherwise fall back to configured model identifier or cache.
        """
        from poiesis.config import settings

        models_root = Path(getattr(settings, "MODELS_DIR", "./models")).resolve()
        local_candidates = [
            models_root / "laya",
            models_root / "laya_typed_decisions",
            Path("./models/laya"),
            Path("./models/laya_typed_decisions"),
            Path.home() / ".cache" / "poiesis" / "models" / "laya",
        ]
        for candidate in local_candidates:
            if candidate.is_dir() and any(candidate.iterdir()):
                logger.info("Found local Laya model directory at %s", candidate)
                return str(candidate)

        return self.config.model_name

    def _resolve_device(self) -> str:
        """Resolve target device based on configuration and hardware availability."""
        import sys

        if self.config.device in ("cuda", "auto"):
            if torch.cuda.is_available():
                return "cuda"
            return "cpu"
        return "cpu"

    def _init_agent(self) -> None:
        """Initialize the underlying Laya Agent or Router."""
        try:
            # On Python 3.14 + CUDA, patch ModernBERT rotary embeddings to calculate RoPE on CPU
            # before GPU transfer, completely bypassing Triton JIT header compilation requirements.
            if self.device == "cuda":
                try:
                    import transformers.models.modernbert.modeling_modernbert as mm
                    from transformers.modeling_rope_utils import dynamic_rope_update

                    @torch.no_grad()
                    @dynamic_rope_update
                    def _safe_cuda_rotary(self_rope, x, position_ids, layer_type):
                        inv_freq = getattr(self_rope, f"{layer_type}_inv_freq")
                        attn_scaling = getattr(self_rope, f"{layer_type}_attention_scaling")
                        inv_freq_cpu = inv_freq[None, :, None].expand(position_ids.shape[0], -1, 1).to(dtype=torch.float, device="cpu")
                        position_ids_cpu = position_ids[:, None, :].float().to("cpu")
                        freqs = (inv_freq_cpu @ position_ids_cpu).transpose(1, 2)
                        emb = torch.cat((freqs, freqs), dim=-1)
                        cos = emb.cos() * attn_scaling
                        sin = emb.sin() * attn_scaling
                        return cos.to(device=x.device, dtype=x.dtype), sin.to(device=x.device, dtype=x.dtype)

                    mm.ModernBertRotaryEmbedding.forward = _safe_cuda_rotary
                except Exception as patch_err:
                    logger.debug("Could not patch ModernBERT CUDA RoPE: %s", patch_err)

            import laya

            # Laya Agent loads model_id_or_path on specified device
            self.agent = laya.Agent(
                model_id_or_path=self.model_path,
                device=self.device,
            )
            logger.info(
                "Laya Agent initialized successfully on device=%s with model=%s",
                self.device,
                self.model_path,
            )
        except Exception as e:
            logger.warning(
                "Could not initialize native Laya Agent (%s). Operating in heuristic fallback.",
                e,
            )
            self.agent = None

    def _build_questions(self) -> Dict[str, Dict[str, Any]]:
        """Construct parallel typed questions for Route, Action, and Safety."""
        return {
            "route": {
                "type": "choice",
                "instructions": "Which subsystem handles this voice request?",
                "criteria": {
                    "LOCAL_SYSTEM": "Hardware controls, audio volume, levels, sound adjustments, mute, unmute, screen brightness, screenshots, screen capture, opening or closing applications, or media playback.",
                    "KOOKI_ORGANIZER": "Calendar, tasks, todos, scheduling, email, reminders, alarms, timers, checking when a reminder or event is (e.g. remind me at 5 PM, what are my reminders, check my reminders for tomorrow, when is my reminder to call John, change reminder to 6pm, delete reminder). Any request containing reminders, alarms, or timers belongs strictly here.",
                    "MEMORY_RECALL": "Recall remembered past facts, user preferences, personal profile notes, or saved personal statements (e.g. what is my wife's name, where did I put my keys, what is my favorite coffee). Do NOT choose this for reminders, alarms, timers, or scheduled alerts.",
                    "KAIRO_FALLBACK": "General conversation, reasoning, ambiguous requests.",
                },
            },
            "action": {
                "type": "choice",
                "instructions": "What specific action is requested?",
                "criteria": {
                    "set_volume": "Set, raise, lower, louder, quieter, turn up, turn down, or adjust volume or sound level or percentage, or check volume.",
                    "mute_audio": "Silence audio or mute/unmute system sound completely (e.g. mute the audio, unmute sound).",
                    "pause_playback": "Pause ongoing media.",
                    "resume_playback": "Resume playback.",
                    "cancel_turn": "Cancel the active turn or command.",
                    "system_status": "Check battery, wifi network, bluetooth, or overall system info.",
                    "get_calendar": "Check agenda or calendar events.",
                    "search_email": "Find, check, or search emails.",
                    "create_event": "Schedule an event.",
                    "send_email": "Send or reply to an email.",
                    "create_task": "Add a task or todo item.",
                    "update_task": "Update, edit, rename, postpone, reschedule, or change due date of a task, to-do, or reminder (e.g. change reminder to 6pm, reschedule task).",
                    "complete_task": "Mark a task complete or done.",
                    "set_timer": "Start a countdown timer, set an alarm, or schedule a reminder to do something at a specific time or in a few minutes (e.g. remind me to call John at 5pm, set reminder for 30 minutes, remind me tomorrow).",
                    "memory_recall": "Search remembered personal facts, user preferences, or saved profile statements (e.g. what is my favorite food, what did I tell you about my family). Do NOT use this for reminders or alarms.",
                    "open_app": "launch, open, or start a desktop application.",
                    "close_app": "close, terminate, or kill an application.",
                    "list_tasks": "View, list, show, find, or check active tasks, pending todos, agenda items, or reminders (e.g. what are my active reminders, check reminders for tomorrow, when is my reminder to call John, list my tasks).",
                    "prioritize_task": "Change the priority of a task to high, medium, or low.",
                    "delete_task": "Delete, clear, cancel, or remove a task, to-do, or reminder (e.g. delete my reminder to call John, delete the grocery task).",
                    "take_screenshot": "Capture a screenshot or screengrab of the display.",
                    "set_brightness": "Adjust or set screen brightness percentage, or check screen brightness.",
                    "general": "None of the specific actions above.",
                },
            },
            "is_safe_direct": {
                "type": "noul",  # Yes/No proposition primitive
                "instructions": "This request is completely read-only or a harmless local audio, screen, or hardware setting change with zero external side effects.",
            },
        }

    def _heuristic_decide(
        self, transcript: str, stage: TranscriptStage, turn_id: str, revision: int = 0
    ) -> ClassificationDecision:
        """
        Fast, deterministic heuristic fallback used when model weights are not loaded.
        Guarantees zero downtime and predictable baseline routing.
        """
        t0 = time.perf_counter()
        text = transcript.strip().lower()

        # Volume / Local system patterns
        if any(w in text for w in ["volume", "mute", "unmute", "louder", "quieter", "sound", "audio"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = (
                IntentAction.MUTE_AUDIO
                if ("mute" in text and "unmute" not in text and not any(w in text for w in ["turn", "set", "down to", "up to"]))
                else (IntentAction.MUTE_AUDIO if "unmute" in text else IntentAction.SET_VOLUME)
            )
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        # Media control
        elif any(w in text for w in ["pause", "hold on"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.PAUSE_PLAYBACK
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        elif any(w in text for w in ["resume", "play", "continue"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.RESUME_PLAYBACK
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        elif any(w in text for w in ["stop", "cancel", "never mind", "abort"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.CANCEL_TURN
            is_safe = True
            route_conf = 0.98
            action_conf = 0.98
        # Email & Calendar (Kooki Organizer)
        elif any(w in text for w in ["email", "inbox", "mail"]):
            route = RouteChoice.KOOKI_ORGANIZER
            action = (
                IntentAction.SEND_EMAIL
                if any(w in text for w in ["send", "write", "reply"])
                else IntentAction.SEARCH_EMAIL
            )
            is_safe = action == IntentAction.SEARCH_EMAIL
            route_conf = 0.92
            action_conf = 0.90
        elif any(
            w in text for w in ["calendar", "schedule", "meeting", "event", "agenda"]
        ):
            route = RouteChoice.KOOKI_ORGANIZER
            action = (
                IntentAction.CREATE_EVENT
                if any(w in text for w in ["schedule", "create", "book", "add"])
                else IntentAction.GET_CALENDAR
            )
            is_safe = action == IntentAction.GET_CALENDAR
            route_conf = 0.92
            action_conf = 0.90
        # Screenshot & Brightness
        elif any(w in text for w in ["screenshot", "screen grab", "capture screen"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.TAKE_SCREENSHOT
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        elif any(w in text for w in ["brightness", "screen light"]):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.SET_BRIGHTNESS
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        # App launch & termination
        elif any(w in text for w in ["open", "launch", "start"]) and any(
            w in text for w in ["app", "application", "spotify", "terminal", "browser", "chrome", "firefox", "calculator", "code", "vscode"]
        ):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.OPEN_APP
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        elif any(w in text for w in ["close", "quit", "kill", "terminate"]) and any(
            w in text for w in ["app", "application", "spotify", "terminal", "browser", "chrome", "firefox", "calculator", "code", "vscode"]
        ):
            route = RouteChoice.LOCAL_SYSTEM
            action = IntentAction.CLOSE_APP
            is_safe = True
            route_conf = 0.95
            action_conf = 0.95
        # Tasks & Todos
        elif any(w in text for w in ["todo", "task", "tasks"]) or any(w in text for w in ["postpone", "reschedule"]):
            route = RouteChoice.KOOKI_ORGANIZER
            if any(w in text for w in ["delete", "remove", "clear", "purge"]):
                action = IntentAction.DELETE_TASK
                is_safe = False
            elif any(w in text for w in ["postpone", "reschedule", "move", "delay", "change due", "update", "rename"]):
                action = IntentAction.UPDATE_TASK
                is_safe = False
            elif any(w in text for w in ["priority", "prioritize"]):
                action = IntentAction.PRIORITIZE_TASK
                is_safe = False
            elif any(w in text for w in ["done", "finish", "complete", "mark"]):
                action = IntentAction.COMPLETE_TASK
                is_safe = False
            elif any(w in text for w in ["add", "create", "new", "schedule"]):
                action = IntentAction.CREATE_TASK
                is_safe = False
            else:
                action = IntentAction.LIST_TASKS
                is_safe = True
            route_conf = 0.92
            action_conf = 0.90
        # Reminders & Alarms (Kooki Organizer)
        elif any(w in text for w in ["reminder", "reminders", "remind me", "alarm", "timer"]):
            route = RouteChoice.KOOKI_ORGANIZER
            if any(w in text for w in ["list", "what are", "show", "check", "get", "view", "when is", "find"]):
                action = IntentAction.LIST_TASKS
                is_safe = True
            elif any(w in text for w in ["delete", "remove", "cancel", "clear"]):
                action = IntentAction.DELETE_TASK
                is_safe = False
            elif any(w in text for w in ["change", "update", "reschedule", "move"]):
                action = IntentAction.UPDATE_TASK
                is_safe = False
            else:
                action = IntentAction.SET_TIMER
                is_safe = False
            route_conf = 0.95
            action_conf = 0.95
        # Memory
        elif any(
            w in text for w in ["remember", "what is my", "where did i", "recall"]
        ):
            route = RouteChoice.MEMORY_RECALL
            action = IntentAction.MEMORY_RECALL
            is_safe = True
            route_conf = 0.91
            action_conf = 0.90
        else:
            route = RouteChoice.KAIRO_FALLBACK
            action = IntentAction.GENERAL
            is_safe = False
            route_conf = 0.70
            action_conf = 0.70

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # Filler logic
        filler = FillerChoice.NONE
        if route == RouteChoice.KOOKI_ORGANIZER and action in [
            IntentAction.SEARCH_EMAIL,
            IntentAction.GET_CALENDAR,
        ]:
            filler = FillerChoice.THINKING_FILLER

        route_probs = [
            ChoiceOptionProbability(option=route.value, probability=route_conf),
            ChoiceOptionProbability(
                option=RouteChoice.KAIRO_FALLBACK.value
                if route != RouteChoice.KAIRO_FALLBACK
                else RouteChoice.LOCAL_SYSTEM.value,
                probability=round(1.0 - route_conf, 4),
            ),
        ]

        entropy = -sum(
            p.probability * math.log(p.probability + 1e-9) for p in route_probs
        )

        return ClassificationDecision(
            turn_id=turn_id,
            transcript_revision=revision,
            stage=stage,
            route=route,
            route_confidence=route_conf,
            route_distribution=route_probs,
            action=action,
            action_confidence=action_conf,
            is_safe_direct_execution=is_safe,
            entropy=entropy,
            filler_action=filler,
            speculative=(stage == TranscriptStage.STABLE),
            latency_ms=elapsed_ms,
        )

    async def decide(
        self,
        transcript: str,
        stage: TranscriptStage = TranscriptStage.FINAL,
        turn_id: Optional[str] = None,
        revision: int = 0,
    ) -> ClassificationDecision:
        """
        Evaluate transcript using Laya Agent or deterministic fallback.
        Executes single pass across Route, Action, and Safety questions.
        """
        actual_turn_id = turn_id or uuid.uuid4().hex
        if self.agent is None:
            return self._heuristic_decide(transcript, stage, actual_turn_id, revision)

        t0 = time.perf_counter()
        questions = self._build_questions()

        try:
            results = self.agent.predict(state=transcript, questions=questions)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            # Laya may wrap output under "answers"
            answers = results.get("answers", results)

            # Route parsing
            route_res = answers.get("route", {})
            raw_distribution = (
                route_res.get("distribution") or route_res.get("probabilities") or {}
            )
            route_probs = [
                ChoiceOptionProbability(option=opt, probability=float(prob))
                for opt, prob in raw_distribution.items()
            ]
            top_route_str = (
                route_res.get("choice")
                or route_res.get("selection")
                or route_res.get("answer")
                or "KAIRO_FALLBACK"
            )
            route_conf = float(
                route_res.get("answer_confidence")
                or route_res.get("confidence")
                or route_res.get("probability", 0.0)
            )

            # Action parsing
            action_res = answers.get("action", {})
            top_action_str = (
                action_res.get("choice")
                or action_res.get("selection")
                or action_res.get("answer")
                or "general"
            )
            action_conf = float(
                action_res.get("answer_confidence")
                or action_res.get("confidence")
                or action_res.get("probability", 0.0)
            )

            # Noul safety parsing (configured threshold)
            noul_res = answers.get("is_safe_direct", {})
            noul_prob = float(
                noul_res.get("noul")
                or noul_res.get("probability")
                or noul_res.get("confidence", 0.0)
            )
            is_safe = noul_prob >= self.config.thresholds.direct_execute_confidence_min

            # Entropy calculation
            if route_probs:
                entropy = -sum(
                    p.probability * math.log(p.probability + 1e-9) for p in route_probs
                )
            else:
                entropy = 0.0

            # Route and action enum mappings
            route_enum = (
                RouteChoice(top_route_str)
                if top_route_str in RouteChoice._value2member_map_
                else RouteChoice.KAIRO_FALLBACK
            )
            action_enum = (
                IntentAction(top_action_str)
                if top_action_str in IntentAction._value2member_map_
                else IntentAction.GENERAL
            )

            # Hierarchical subsystem alignment: reconcile route if action belongs to a dedicated domain
            ACTION_SUBSYSTEM_MAP = {
                IntentAction.SET_VOLUME: RouteChoice.LOCAL_SYSTEM,
                IntentAction.MUTE_AUDIO: RouteChoice.LOCAL_SYSTEM,
                IntentAction.PAUSE_PLAYBACK: RouteChoice.LOCAL_SYSTEM,
                IntentAction.RESUME_PLAYBACK: RouteChoice.LOCAL_SYSTEM,
                IntentAction.STOP_PLAYBACK: RouteChoice.LOCAL_SYSTEM,
                IntentAction.CANCEL_TURN: RouteChoice.LOCAL_SYSTEM,
                IntentAction.SYSTEM_STATUS: RouteChoice.LOCAL_SYSTEM,
                IntentAction.OPEN_APP: RouteChoice.LOCAL_SYSTEM,
                IntentAction.CLOSE_APP: RouteChoice.LOCAL_SYSTEM,
                IntentAction.TAKE_SCREENSHOT: RouteChoice.LOCAL_SYSTEM,
                IntentAction.SET_BRIGHTNESS: RouteChoice.LOCAL_SYSTEM,
                IntentAction.GET_CALENDAR: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.SEARCH_EMAIL: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.READ_EMAIL: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.CREATE_EVENT: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.SEND_EMAIL: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.CREATE_TASK: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.UPDATE_TASK: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.COMPLETE_TASK: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.SET_TIMER: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.LIST_TASKS: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.PRIORITIZE_TASK: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.DELETE_TASK: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.FIND_AVAILABILITY: RouteChoice.KOOKI_ORGANIZER,
                IntentAction.MEMORY_RECALL: RouteChoice.MEMORY_RECALL,
            }
            if action_enum in ACTION_SUBSYSTEM_MAP and action_enum != IntentAction.GENERAL:
                canonical_route = ACTION_SUBSYSTEM_MAP[action_enum]
                if route_enum != canonical_route and (action_conf >= route_conf or route_conf < 0.60):
                    route_enum = canonical_route
                    route_conf = max(route_conf, action_conf)

            # Filler selection
            filler = FillerChoice.NONE
            if route_enum == RouteChoice.KOOKI_ORGANIZER and action_enum in [
                IntentAction.SEARCH_EMAIL,
                IntentAction.GET_CALENDAR,
            ]:
                filler = FillerChoice.THINKING_FILLER

            # If neural classifier matched action/route but produced uncalibrated low confidence,
            # blend with deterministic baseline if unambiguous
            if (route_conf < 0.60 or action_conf < 0.60) and self.agent is not None:
                h = self._heuristic_decide(transcript, stage, actual_turn_id, revision)
                if h.action != IntentAction.GENERAL and action_conf < 0.50:
                    action_enum = h.action
                    action_conf = max(action_conf, h.action_confidence)
                elif h.action == action_enum:
                    action_conf = max(action_conf, h.action_confidence)
                if h.route == route_enum or action_enum in ACTION_SUBSYSTEM_MAP:
                    route_conf = max(route_conf, h.route_confidence)
                    is_safe = is_safe or h.is_safe_direct_execution

            return ClassificationDecision(
                turn_id=actual_turn_id,
                transcript_revision=revision,
                stage=stage,
                route=route_enum,
                route_confidence=route_conf,
                route_distribution=route_probs,
                action=action_enum,
                action_confidence=action_conf,
                is_safe_direct_execution=is_safe,
                entropy=entropy,
                filler_action=filler,
                speculative=(stage == TranscriptStage.STABLE),
                latency_ms=elapsed_ms,
            )
        except Exception as e:
            logger.warning(
                "Laya inference failed (%s). Falling back to heuristic decision.", e
            )
            return self._heuristic_decide(transcript, stage, actual_turn_id, revision)
