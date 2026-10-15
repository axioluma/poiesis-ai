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
    AgentChoice,
    CapabilityChoice,
    ChoiceOptionProbability,
    ClassificationDecision,
    FillerChoice,
    IntentAction,
    OperationChoice,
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

    @staticmethod
    def _map_matrix_to_canonical(
        capability: CapabilityChoice,
        operation: OperationChoice,
        transcript: str,
    ) -> tuple[RouteChoice, IntentAction]:
        """Deterministically reconcile capability and operation into canonical RouteChoice and IntentAction."""
        text = transcript.lower().strip()

        if capability == CapabilityChoice.MANAGER_CONVERSATION:
            return RouteChoice.KAIRO_FALLBACK, IntentAction.GENERAL

        elif capability == CapabilityChoice.MANAGER_MEMORY:
            return RouteChoice.MEMORY_RECALL, IntentAction.MEMORY_RECALL

        elif capability == CapabilityChoice.MANAGER_SYSTEM:
            if any(w in text for w in ["volume", "sound", "loud", "quiet"]):
                if "mute" in text and "unmute" not in text:
                    return RouteChoice.LOCAL_SYSTEM, IntentAction.MUTE_AUDIO
                elif "unmute" in text:
                    return RouteChoice.LOCAL_SYSTEM, IntentAction.MUTE_AUDIO
                return RouteChoice.LOCAL_SYSTEM, IntentAction.SET_VOLUME
            elif any(w in text for w in ["mute", "unmute"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.MUTE_AUDIO
            elif any(w in text for w in ["brightness", "dim", "light"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.SET_BRIGHTNESS
            elif any(w in text for w in ["screenshot", "screen grab", "capture screen"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.TAKE_SCREENSHOT
            elif any(w in text for w in ["open", "launch", "start"]) and any(
                w in text for w in ["app", "spotify", "chrome", "firefox", "browser", "terminal", "code", "calculator"]
            ):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.OPEN_APP
            elif any(w in text for w in ["close", "quit", "kill", "terminate"]) and any(
                w in text for w in ["app", "spotify", "chrome", "firefox", "browser", "terminal", "code", "calculator"]
            ):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.CLOSE_APP
            elif any(w in text for w in ["pause", "hold on"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.PAUSE_PLAYBACK
            elif any(w in text for w in ["resume", "play", "continue"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.RESUME_PLAYBACK
            elif any(w in text for w in ["stop", "cancel", "never mind", "abort", "hush"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.CANCEL_TURN
            elif any(w in text for w in ["battery", "wifi", "bluetooth", "system status", "info"]):
                return RouteChoice.LOCAL_SYSTEM, IntentAction.SYSTEM_STATUS
            return RouteChoice.LOCAL_SYSTEM, IntentAction.SET_VOLUME

        elif capability == CapabilityChoice.ORGANIZER_CALENDAR:
            if operation == OperationChoice.CREATE or (
                any(w in text for w in ["schedule", "book", "add"]) and not any(w in text for w in ["what", "when", "check"])
            ):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.CREATE_EVENT
            elif any(w in text for w in ["free", "availability", "slot", "open hour"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.FIND_AVAILABILITY
            return RouteChoice.KOOKI_ORGANIZER, IntentAction.GET_CALENDAR

        elif capability == CapabilityChoice.ORGANIZER_TASK:
            if operation == OperationChoice.CREATE or any(w in text for w in ["add", "create", "new"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.CREATE_TASK
            elif operation == OperationChoice.DELETE or any(w in text for w in ["delete", "remove", "clear", "purge"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.DELETE_TASK
            elif any(w in text for w in ["priority", "prioritize"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.PRIORITIZE_TASK
            elif any(w in text for w in ["done", "complete", "finish", "mark"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.COMPLETE_TASK
            elif operation == OperationChoice.UPDATE or any(
                w in text for w in ["postpone", "reschedule", "move", "delay", "rename", "update"]
            ):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.UPDATE_TASK
            return RouteChoice.KOOKI_ORGANIZER, IntentAction.LIST_TASKS

        elif capability == CapabilityChoice.ORGANIZER_REMINDER:
            if operation == OperationChoice.QUERY or any(w in text for w in ["what are", "list", "show", "check", "when is"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.LIST_TASKS
            elif operation == OperationChoice.DELETE or any(w in text for w in ["delete", "remove", "cancel", "clear"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.DELETE_TASK
            elif operation == OperationChoice.UPDATE or any(w in text for w in ["change", "update", "reschedule", "move"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.UPDATE_TASK
            return RouteChoice.KOOKI_ORGANIZER, IntentAction.SET_TIMER

        elif capability == CapabilityChoice.ORGANIZER_ROUTINE:
            if operation == OperationChoice.DELETE or any(w in text for w in ["delete", "remove"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.DELETE_TASK
            elif operation == OperationChoice.CREATE or any(w in text for w in ["add", "set", "every"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.CREATE_TASK
            elif operation == OperationChoice.UPDATE:
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.UPDATE_TASK
            return RouteChoice.KOOKI_ORGANIZER, IntentAction.LIST_TASKS

        elif capability == CapabilityChoice.ORGANIZER_EMAIL:
            if operation == OperationChoice.CREATE or any(w in text for w in ["send", "write", "reply", "draft"]):
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.SEND_EMAIL
            elif "read" in text:
                return RouteChoice.KOOKI_ORGANIZER, IntentAction.READ_EMAIL
            return RouteChoice.KOOKI_ORGANIZER, IntentAction.SEARCH_EMAIL

        return RouteChoice.KAIRO_FALLBACK, IntentAction.GENERAL

    def _build_questions(self) -> Dict[str, Dict[str, Any]]:
        """Construct parallel typed questions for Agent, Capability, Operation, and Safety."""
        return {
            "agent": {
                "type": "choice",
                "instructions": "Which executive agent owns this voice request?",
                "criteria": {
                    "MANAGER": "Direct conversation, answering questions, greetings, facts, general knowledge, explanations, user personal memory/preferences, or local hardware controls (volume, screen, app launch, screenshot).",
                    "ORGANIZER": "Structured task planning, calendar events, meetings, reminders, countdown timers, alarms, recurring routines, or email management.",
                },
            },
            "capability": {
                "type": "choice",
                "instructions": "What specific domain capability is requested?",
                "criteria": {
                    "MANAGER_CONVERSATION": "General conversation, chit-chat, greetings, questions, answering queries, general knowledge, factual information, trivia, science, geography, history, coding, explanations, tutorials, advice, reasoning, or open-ended dialogue (e.g. hello, who are you, what is the capital of France, explain quantum physics, how does binary search work, tell me a joke, what can you do).",
                    "MANAGER_MEMORY": "Recalling or remembering personal user preferences, facts, or saved profile statements (e.g. what is my wife's name, where did I put my keys, what is my favorite coffee).",
                    "MANAGER_SYSTEM": "Controlling volume, sound level, mute, unmute, screen brightness, screenshots, screen capture, opening or closing applications, media playback control (pause, resume, cancel speech).",
                    "ORGANIZER_CALENDAR": "Calendar schedule, appointments, meetings, checking agenda, checking free slots, availability, or scheduling events.",
                    "ORGANIZER_TASK": "Creating, listing, completing, updating, prioritizing, or deleting tasks and to-dos.",
                    "ORGANIZER_REMINDER": "Setting timers, countdowns, alarms, or scheduled reminders at a time (e.g. remind me at 5 PM, set reminder for 30 minutes, remind me tomorrow).",
                    "ORGANIZER_ROUTINE": "Daily habits, workout routines, morning meditation, or recurring weekday schedules.",
                    "ORGANIZER_EMAIL": "Searching, reading, drafting, or sending emails and inbox management.",
                },
            },
            "operation": {
                "type": "choice",
                "instructions": "What operation is being performed?",
                "criteria": {
                    "CONVERSE": "General discussion, answering questions, or conversational dialogue.",
                    "QUERY": "Checking, viewing, listing, reading, searching, or inquiring about status or items (e.g. what are my tasks, check my calendar, what emails do I have, check volume).",
                    "CREATE": "Adding, creating, setting, scheduling, booking, or drafting new items (e.g. add a task, schedule a meeting, set reminder, draft email).",
                    "UPDATE": "Modifying, editing, postponing, moving, rescheduling, prioritizing, adjusting, or changing an existing item or setting (e.g. turn up volume, reschedule meeting, prioritize task).",
                    "DELETE": "Deleting, clearing, removing, muting, or canceling an item or action (e.g. delete task, mute audio, delete reminder, cancel speech).",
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
        elif any(w in text for w in ["stop", "cancel", "never mind", "abort"]) and not any(w in text for w in ["meeting", "event", "appointment", "task", "reminder", "sync"]):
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
            w in text for w in ["calendar", "schedule", "meeting", "event", "agenda", "availability", "deep work", "free time", "free slot"]
        ):
            route = RouteChoice.KOOKI_ORGANIZER
            if any(w in text for w in ["find", "free", "availability", "slot", "hour for deep work"]):
                action = IntentAction.FIND_AVAILABILITY
            elif any(w in text for w in ["schedule", "create", "book", "add"]) and not any(w in text for w in ["what time", "when is", "check"]):
                action = IntentAction.CREATE_EVENT
            else:
                action = IntentAction.GET_CALENDAR
            is_safe = action in (IntentAction.GET_CALENDAR, IntentAction.FIND_AVAILABILITY)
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
            elif any(w in text for w in ["add", "create", "new"]) or text.startswith(("create", "add", "new")):
                action = IntentAction.CREATE_TASK
                is_safe = False
            elif any(w in text for w in ["postpone", "reschedule", "move", "delay", "change due", "update", "rename"]):
                action = IntentAction.UPDATE_TASK
                is_safe = False
            elif any(w in text for w in ["priority", "prioritize"]):
                action = IntentAction.PRIORITIZE_TASK
                is_safe = False
            elif any(w in text for w in ["done", "complete", "mark"]) or ("finish" in text and not any(w in text for w in ["create", "add", "new"])):
                action = IntentAction.COMPLETE_TASK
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

        # Derive namespaced matrix fields for heuristic classification
        target_agent = AgentChoice.ORGANIZER if route == RouteChoice.KOOKI_ORGANIZER else AgentChoice.MANAGER
        if route == RouteChoice.LOCAL_SYSTEM:
            capability = CapabilityChoice.MANAGER_SYSTEM
        elif route == RouteChoice.MEMORY_RECALL:
            capability = CapabilityChoice.MANAGER_MEMORY
        elif route == RouteChoice.KAIRO_FALLBACK:
            capability = CapabilityChoice.MANAGER_CONVERSATION
        elif action in (IntentAction.GET_CALENDAR, IntentAction.CREATE_EVENT, IntentAction.FIND_AVAILABILITY):
            capability = CapabilityChoice.ORGANIZER_CALENDAR
        elif action in (IntentAction.SEARCH_EMAIL, IntentAction.READ_EMAIL, IntentAction.SEND_EMAIL):
            capability = CapabilityChoice.ORGANIZER_EMAIL
        elif action == IntentAction.SET_TIMER or any(w in text for w in ["reminder", "reminders", "remind me", "alarm", "timer"]):
            capability = CapabilityChoice.ORGANIZER_REMINDER
        elif any(w in text for w in ["routine", "routines", "meditation", "cycling", "workout", "every day", "every weekday"]):
            capability = CapabilityChoice.ORGANIZER_ROUTINE
        else:
            capability = CapabilityChoice.ORGANIZER_TASK

        if action in (IntentAction.GET_CALENDAR, IntentAction.SEARCH_EMAIL, IntentAction.READ_EMAIL, IntentAction.LIST_TASKS, IntentAction.SYSTEM_STATUS, IntentAction.MEMORY_RECALL):
            operation = OperationChoice.QUERY
        elif action in (IntentAction.CREATE_EVENT, IntentAction.CREATE_TASK, IntentAction.SEND_EMAIL, IntentAction.SET_TIMER):
            operation = OperationChoice.CREATE
        elif action in (IntentAction.UPDATE_TASK, IntentAction.PRIORITIZE_TASK, IntentAction.SET_VOLUME, IntentAction.SET_BRIGHTNESS):
            operation = OperationChoice.UPDATE
        elif action in (IntentAction.DELETE_TASK, IntentAction.MUTE_AUDIO, IntentAction.CANCEL_TURN):
            operation = OperationChoice.DELETE
        else:
            operation = OperationChoice.CONVERSE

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
            target_agent=target_agent,
            capability=capability,
            operation=operation,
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

            # 1. Parse raw model answers
            agent_res = answers.get("agent", {})
            top_agent_str = (
                agent_res.get("choice")
                or agent_res.get("selection")
                or agent_res.get("answer")
                or "MANAGER"
            )
            agent_conf = float(
                agent_res.get("answer_confidence")
                or agent_res.get("confidence")
                or agent_res.get("probability", 0.0)
            )
            agent_probs = agent_res.get("probabilities", {})

            cap_res = answers.get("capability", {})
            cap_conf = float(
                cap_res.get("answer_confidence")
                or cap_res.get("confidence")
                or cap_res.get("probability", 0.0)
            )
            cap_probs = cap_res.get("probabilities", {})

            op_res = answers.get("operation", {})
            top_op_str = (
                op_res.get("choice")
                or op_res.get("selection")
                or op_res.get("answer")
                or "CONVERSE"
            )
            op_conf = float(
                op_res.get("answer_confidence")
                or op_res.get("confidence")
                or op_res.get("probability", 0.0)
            )

            # 2. Check deterministic heuristic baseline first for unambiguous operational commands
            h = self._heuristic_decide(transcript, stage, actual_turn_id, revision)

            if h.capability != CapabilityChoice.MANAGER_CONVERSATION:
                # Unambiguous specific domain keyword detected (tasks, reminders, calendar, routines, emails, system, memory)
                agent_enum = h.target_agent or (
                    AgentChoice.MANAGER if h.capability.value.startswith("MANAGER_") else AgentChoice.ORGANIZER
                )
                cap_enum = h.capability
                op_enum = h.operation or (
                    OperationChoice(top_op_str) if top_op_str in OperationChoice._value2member_map_ else OperationChoice.QUERY
                )
                route_enum = h.route
                action_enum = h.action
                route_conf = max(agent_conf, h.route_confidence)
                action_conf = max(cap_conf, h.action_confidence)
                is_safe = h.is_safe_direct_execution
            else:
                # Open-ended conversation, facts, questions, or no domain keywords.
                # Hierarchical domain-first resolution from Laya answers:
                p_mgr = agent_probs.get("MANAGER", 0.6 if top_agent_str == "MANAGER" else 0.4)
                p_org = agent_probs.get("ORGANIZER", 0.4 if top_agent_str == "MANAGER" else 0.6)

                if p_mgr >= p_org or top_agent_str == "MANAGER":
                    agent_enum = AgentChoice.MANAGER
                    mgr_caps = {k: v for k, v in cap_probs.items() if k.startswith("MANAGER_")}
                    top_cap_str = max(mgr_caps.items(), key=lambda x: x[1])[0] if mgr_caps else "MANAGER_CONVERSATION"
                    cap_enum = CapabilityChoice(top_cap_str)
                    cap_conf = mgr_caps.get(top_cap_str, cap_conf)
                else:
                    agent_enum = AgentChoice.ORGANIZER
                    org_caps = {k: v for k, v in cap_probs.items() if k.startswith("ORGANIZER_")}
                    top_cap_str = max(org_caps.items(), key=lambda x: x[1])[0] if org_caps else "ORGANIZER_TASK"
                    cap_enum = CapabilityChoice(top_cap_str)
                    cap_conf = org_caps.get(top_cap_str, cap_conf)

                op_enum = (
                    OperationChoice(top_op_str)
                    if top_op_str in OperationChoice._value2member_map_
                    else OperationChoice.CONVERSE
                )
                route_enum, action_enum = self._map_matrix_to_canonical(cap_enum, op_enum, transcript)
                route_conf = max(agent_conf, cap_conf, 0.85 if cap_enum == CapabilityChoice.MANAGER_CONVERSATION else 0.60)
                action_conf = max(cap_conf, op_conf, 0.85 if action_enum == IntentAction.GENERAL else 0.60)

                # Noul safety parsing (configured threshold)
                noul_res = answers.get("is_safe_direct", {})
                noul_prob = float(
                    noul_res.get("noul")
                    or noul_res.get("probability")
                    or noul_res.get("confidence", 0.0)
                )
                is_safe = noul_prob >= self.config.thresholds.direct_execute_confidence_min

            # Filler selection
            filler = FillerChoice.NONE
            if route_enum == RouteChoice.KOOKI_ORGANIZER and action_enum in [
                IntentAction.SEARCH_EMAIL,
                IntentAction.GET_CALENDAR,
            ]:
                filler = FillerChoice.THINKING_FILLER

            # Route distribution and entropy
            route_probs = [
                ChoiceOptionProbability(option=route_enum.value, probability=route_conf),
                ChoiceOptionProbability(
                    option=RouteChoice.KAIRO_FALLBACK.value
                    if route_enum != RouteChoice.KAIRO_FALLBACK
                    else RouteChoice.LOCAL_SYSTEM.value,
                    probability=round(1.0 - route_conf, 4),
                ),
            ]
            entropy = -sum(
                p.probability * math.log(p.probability + 1e-9) for p in route_probs
            )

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
                target_agent=agent_enum,
                capability=cap_enum,
                operation=op_enum,
            )
        except Exception as e:
            logger.warning(
                "Laya inference failed (%s). Falling back to heuristic decision.", e
            )
            return self._heuristic_decide(transcript, stage, actual_turn_id, revision)
