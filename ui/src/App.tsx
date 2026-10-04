import React, { useEffect, useState, useRef, useCallback } from "react";
import {
  Mic,
  Volume2,
  Cpu,
  CheckCircle2,
  XCircle,
  Send,
  Shield,
  Zap,
  Lock,
  Sparkles,
  Minus,
  Maximize2,
  Minimize2,
  Wrench,
  Radio,
  User,
  Bot,
  RefreshCw,
  AlertTriangle,
  Clock,
  Scale,
  Check,
  Info,
  X,
  Terminal,
  Pin,
  Trash2,
  Activity,
} from "lucide-react";
import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";

interface DebugLogItem {
  id: string;
  timestamp: string;
  source: "vad" | "stt" | "router" | "manager" | "organizer" | "tool" | "tts" | "policy" | "system";
  level: "info" | "debug" | "warning" | "error";
  message: string;
  details?: Record<string, any> | null;
}

interface PerformanceMetrics {
  ttfa_ms?: number | null;
  stt_latency_ms?: number | null;
  llm_ttft_ms?: number | null;
  tts_latency_ms?: number | null;
  full_response_ms?: number | null;
}

interface StatusState {
  agent: string;
  skin: string;
  skin_name: string;
  voice_state: string;
  privacy_mode: string;
  session_id: string;
  avatar_path?: string | null;
  accent_color?: string | null;
}

interface ConfirmationData {
  request_id?: string;
  action: string;
  prompt?: string;
  details?: Record<string, any>;
  tier?: number;
  risk_level?: string;
}

interface CurrentActionData {
  tool_name: string;
  status: "running" | "completed" | "failed";
}

const API_BASE = "http://localhost:8000";

// Safely invoke Tauri window actions if running in Tauri environment
const isTauriEnv = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

// Helper for Avatar halo / aura across all 5 voice states (TASK-043)
const getAvatarAura = (state: string) => {
  switch (state) {
    case "listening":
      return "ring-2 ring-emerald-400 ring-offset-2 ring-offset-slate-900 border-emerald-400 shadow-lg shadow-emerald-500/40";
    case "processing":
      return "ring-2 ring-sky-400/80 ring-offset-2 ring-offset-slate-900 border-sky-400 shadow-md shadow-sky-500/20";
    case "speaking":
      return "ring-2 ring-[var(--hud-border-accent)] ring-offset-2 ring-offset-slate-900 shadow-lg shadow-[var(--hud-accent-glow)] border-[var(--hud-accent)]";
    case "waiting_for_confirmation":
      return "ring-2 ring-amber-400 ring-offset-2 ring-offset-slate-900 animate-amber-beacon border-amber-400 shadow-lg shadow-amber-500/40";
    default: // idle
      return "border-[var(--hud-avatar-border)]";
  }
};

// Privacy / Intelligence Mode definitions (TASK-046)
interface PrivacyModeOption {
  id: "privacy" | "balanced" | "intelligence";
  label: string;
  badge: string;
  tagline: string;
  description: string;
  bullets: string[];
}

const PRIVACY_MODES: PrivacyModeOption[] = [
  {
    id: "privacy",
    label: "Privacy",
    badge: "100% On-Device",
    tagline: "Your data doesn't leave this device",
    description: "Uses local AI models running on your machine. Voice, messages, and files are processed strictly offline.",
    bullets: ["Zero cloud telemetry", "Local Ollama models", "Full offline capability"],
  },
  {
    id: "balanced",
    label: "Balanced",
    badge: "Recommended",
    tagline: "Local-first with intelligent privacy filters",
    description: "Balances local-first speed with cloud assistance. Passwords, API tokens, and personal data are scrubbed on-device before any transmission.",
    bullets: ["Context firewall active", "Automatic PII & credential scrubbing", "Selective cloud fallback"],
  },
  {
    id: "intelligence",
    label: "Intelligence",
    badge: "Max Reasoning",
    tagline: "Maximum AI capability via cloud models",
    description: "Connects to high-reasoning cloud models for multi-step problem solving, complex tool orchestration, and in-depth analysis.",
    bullets: ["Frontier LLM reasoning", "Full autonomous planning", "Advanced coding & synthesis"],
  },
];

const getPrivacyTooltip = (mode: string) => {
  switch (mode) {
    case "privacy":
      return "Privacy Mode: uses local models. Your data doesn't leave this device.";
    case "intelligence":
      return "Intelligence Mode: uses high-reasoning cloud models for maximum AI capability.";
    default:
      return "Balanced Mode: local-first with intelligent privacy filters and credential scrubbing.";
  }
};

// High-Fidelity Vector Avatar Component with Morphing Transitions (TASK-044)
function AgentAvatar({
  skin,
  skinName,
  voiceState,
  isMorphing,
  connected,
  size = "md",
}: {
  skin: string;
  skinName: string;
  voiceState: string;
  isMorphing: boolean;
  connected: boolean;
  size?: "sm" | "md" | "lg";
}) {
  const isKooki = skin === "kooki";
  const sizeClasses =
    size === "sm"
      ? "w-8 h-8 text-xs"
      : size === "lg"
      ? "w-11 h-11 text-base"
      : "w-9 h-9 text-sm";

  return (
    <div
      className={`rounded-full flex items-center justify-center font-bold hud-avatar shadow-md relative transition-all duration-300 ${sizeClasses} ${
        isMorphing ? "animate-skin-morph" : ""
      } ${getAvatarAura(voiceState)}`}
    >
      {/* Background radial gradient based on active agent */}
      <div
        className={`absolute inset-0 rounded-full opacity-85 transition-all duration-500 ${
          isKooki
            ? "bg-gradient-to-tr from-purple-700 via-indigo-600 to-purple-400 shadow-inner"
            : "bg-gradient-to-tr from-sky-700 via-blue-600 to-cyan-400 shadow-inner"
        }`}
      />

      {/* High-tech stylized orbital markings */}
      <svg
        className="absolute inset-0 w-full h-full pointer-events-none p-0.5"
        viewBox="0 0 36 36"
      >
        {isKooki ? (
          // Kooki celestial planetary orbit ring & sparkles
          <>
            <circle
              cx="18"
              cy="18"
              r="15"
              fill="none"
              stroke="rgba(243, 232, 255, 0.45)"
              strokeWidth="1"
              strokeDasharray="4 2"
              className="animate-orbital"
            />
            <circle cx="18" cy="3" r="1.5" fill="#f3e8ff" />
            <polygon
              points="28,10 29.5,12 31.5,13.5 29.5,15 28,17 26.5,15 24.5,13.5 26.5,12"
              fill="#e9d5ff"
              opacity="0.8"
            />
          </>
        ) : (
          // Kairo cybernetic executive shield matrix
          <>
            <circle
              cx="18"
              cy="18"
              r="15"
              fill="none"
              stroke="rgba(224, 242, 254, 0.45)"
              strokeWidth="1"
              strokeDasharray="6 3"
            />
            <polygon points="18,4 22,9 18,14 14,9" fill="#e0f2fe" opacity="0.85" />
            <line
              x1="5"
              y1="18"
              x2="9"
              y2="18"
              stroke="#38bdf8"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
            <line
              x1="27"
              y1="18"
              x2="31"
              y2="18"
              stroke="#38bdf8"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
          </>
        )}
      </svg>

      {/* Monogram / Initial */}
      <span className="relative z-10 text-white font-extrabold tracking-tight drop-shadow-md select-none">
        {skinName.charAt(0)}
      </span>

      {/* Live Connection Status Badge */}
      <span
        className={`absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full border-2 border-slate-900 ${
          connected ? "bg-emerald-400" : "bg-rose-500"
        }`}
      />

      {/* Dynamic Sonar / Thinking Halo */}
      {voiceState === "listening" && (
        <div className="absolute inset-0 rounded-full border-2 border-emerald-400 animate-sonar pointer-events-none" />
      )}
      {voiceState === "processing" && (
        <div className="absolute inset-0 rounded-full border-2 border-sky-400 border-t-transparent animate-orbital pointer-events-none" />
      )}
    </div>
  );
}

export default function App() {
  const [status, setStatus] = useState<StatusState>({
    agent: "manager",
    skin: "kairo",
    skin_name: "Kairo",
    voice_state: "idle",
    privacy_mode: "balanced",
    session_id: "",
    avatar_path: null,
    accent_color: "#0ea5e9",
  });

  const [connected, setConnected] = useState(false);
  const [inputText, setInputText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Live Transcript State (TASK-042)
  const [partialTranscript, setPartialTranscript] = useState("");
  const [finalTranscript, setFinalTranscript] = useState("");
  const [assistantResponse, setAssistantResponse] = useState("");
  const [isFading, setIsFading] = useState(false);

  // Agent Morphing & Switch Notification (TASK-044)
  const [isMorphing, setIsMorphing] = useState(false);
  const [switchBanner, setSwitchBanner] = useState<string | null>(null);

  const [confirmation, setConfirmation] = useState<ConfirmationData | null>(null);
  const [countdown, setCountdown] = useState<number>(30);
  const confirmationRef = useRef<ConfirmationData | null>(null);
  useEffect(() => {
    confirmationRef.current = confirmation;
  }, [confirmation]);

  const [currentAction, setCurrentAction] = useState<CurrentActionData | null>(null);

  // Live Activity & Debug Logs State
  const [logs, setLogs] = useState<DebugLogItem[]>([]);
  const [isLogsOpen, setIsLogsOpen] = useState(false);
  const [keepTranscript, setKeepTranscript] = useState(true);
  const [perfMetrics, setPerfMetrics] = useState<PerformanceMetrics | null>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);

  // Helper to append structured diagnostic logs
  const addLog = useCallback(
    (
      source: DebugLogItem["source"],
      message: string,
      level: DebugLogItem["level"] = "info",
      details?: Record<string, any> | null
    ) => {
      const now = new Date();
      const timeStr =
        String(now.getHours()).padStart(2, "0") +
        ":" +
        String(now.getMinutes()).padStart(2, "0") +
        ":" +
        String(now.getSeconds()).padStart(2, "0") +
        "." +
        String(now.getMilliseconds()).padStart(3, "0");

      setLogs((prev) => [
        ...prev.slice(-149),
        {
          id: Math.random().toString(36).substring(2, 9),
          timestamp: timeStr,
          source,
          level,
          message,
          details,
        },
      ]);
    },
    []
  );

  // Privacy & Intelligence Mode Popover State (TASK-046)
  const [isPrivacyPopoverOpen, setIsPrivacyPopoverOpen] = useState(false);
  const [isChangingPrivacy, setIsChangingPrivacy] = useState(false);
  const privacyPopoverRef = useRef<HTMLDivElement>(null);

  // State: "expanded" vs "compact" (Minimum State)
  const [isExpanded, setIsExpanded] = useState(true);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fadeTimerRef = useRef<any>(null);
  const isHoveredRef = useRef(false);

  // Auto-scroll logs drawer to newest entry
  useEffect(() => {
    if (isLogsOpen && logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs, isLogsOpen]);

  // Helper to clear pending 3s fade timer
  const clearFadeTimer = useCallback(() => {
    if (fadeTimerRef.current) {
      clearTimeout(fadeTimerRef.current);
      fadeTimerRef.current = null;
    }
  }, []);

  // Trigger 3-second auto-fade after response finishes
  const triggerAutoFade = useCallback(() => {
    if (keepTranscript) {
      return; // Do not auto-fade when keepTranscript is active!
    }
    clearFadeTimer();
    fadeTimerRef.current = setTimeout(() => {
      if (isHoveredRef.current || keepTranscript) {
        return;
      }
      setIsFading(true);
      setTimeout(() => {
        setFinalTranscript("");
        setPartialTranscript("");
        setAssistantResponse("");
        setIsFading(false);
      }, 700);
    }, 3000);
  }, [clearFadeTimer, keepTranscript]);

  // Resize window dynamically between compact and expanded states
  const syncWindowSize = useCallback(async (expanded: boolean, withLogs: boolean = false) => {
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      if (expanded) {
        if (withLogs) {
          await appWindow.setSize(new LogicalSize(420, 720));
        } else {
          await appWindow.setSize(new LogicalSize(400, 600));
        }
      } else {
        await appWindow.setSize(new LogicalSize(310, 76));
      }
    } catch {
      // Gracefully continue in mock/browser environments
    }
  }, []);

  const toggleExpand = useCallback((targetState?: boolean) => {
    setIsExpanded((prev) => {
      const nextState = targetState !== undefined ? targetState : !prev;
      syncWindowSize(nextState, isLogsOpen);
      return nextState;
    });
  }, [syncWindowSize, isLogsOpen]);

  const toggleLogs = useCallback(() => {
    setIsLogsOpen((prev) => {
      const next = !prev;
      if (isExpanded) {
        syncWindowSize(true, next);
      }
      return next;
    });
  }, [isExpanded, syncWindowSize]);

  const handleMinimize = async () => {
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      await appWindow.minimize();
    } catch {
      // Fallback
    }
  };

  const handleDragMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0 || !isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      appWindow.startDragging();
    } catch {
      // Ignored
    }
  };

  // Interactive mode switcher (Manager <-> Organizer)
  const handleToggleMode = async () => {
    const nextMode = status.agent === "manager" ? "organizer" : "manager";
    const nextSkin = nextMode === "organizer" ? "kooki" : "kairo";
    const nextName = nextMode === "organizer" ? "Kooki" : "Kairo";

    setIsMorphing(true);
    setSwitchBanner(`Switching to ${nextName} (${nextMode === "organizer" ? "Organizer Specialist" : "Executive Manager"})...`);
    setTimeout(() => setIsMorphing(false), 550);
    setTimeout(() => setSwitchBanner(null), 3200);

    try {
      const res = await fetch(`${API_BASE}/mode`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: nextMode }),
      });
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
      } else {
        await fetchStatus();
      }
    } catch {
      // Optimistic local state fallback
      setStatus((prev) => ({
        ...prev,
        agent: nextMode,
        skin: nextSkin,
        skin_name: nextName,
      }));
    }
  };

  // Auto-scroll to bottom of transcript
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [partialTranscript, finalTranscript, assistantResponse, currentAction]);

  // Fetch initial system status
  const fetchStatus = async () => {
    try {
      const res = await fetch(`${API_BASE}/status`);
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
      }
    } catch {
      // Backend not yet reachable
    }
  };

  // Connect to SSE stream
  useEffect(() => {
    fetchStatus();

    let eventSource: EventSource | null = null;
    let reconnectTimeout: any = null;

    const connectSSE = () => {
      eventSource = new EventSource(`${API_BASE}/events`);

      eventSource.onopen = () => {
        setConnected(true);
      };

      eventSource.addEventListener("connected", () => {
        setConnected(true);
        fetchStatus();
      });

      // User starts speaking
      eventSource.addEventListener("speech_started", () => {
        clearFadeTimer();
        setIsFading(false);
        setStatus((prev) => ({ ...prev, voice_state: "listening" }));
        toggleExpand(true);
        addLog("vad", "Speech onset detected (microphone active)");
      });

      eventSource.addEventListener("speech_ended", () => {
        setStatus((prev) => ({ ...prev, voice_state: "processing" }));
        addLog("vad", "Speech ended (silence detected, finalizing STT)");
      });

      // Streaming STT partial transcript
      eventSource.addEventListener("transcript_partial", (e: MessageEvent) => {
        clearFadeTimer();
        setIsFading(false);
        try {
          const data = JSON.parse(e.data);
          const tr = data.transcript || "";
          setPartialTranscript(tr);
          if (tr) {
            addLog("stt", `Partial: "${tr}"`, "debug");
          }
        } catch {
          // Ignored
        }
      });

      // Streaming STT finalized transcript
      eventSource.addEventListener("transcript_final", (e: MessageEvent) => {
        clearFadeTimer();
        setIsFading(false);
        try {
          const data = JSON.parse(e.data);
          const tr = data.transcript || "";
          setFinalTranscript(tr);
          setPartialTranscript("");
          if (tr) {
            addLog("stt", `Final transcript: "${tr}"`, "info");
          }
        } catch {
          // Ignored
        }
      });

      // Assistant starts speaking / streaming response sentences
      eventSource.addEventListener("tts_started", (e: MessageEvent) => {
        clearFadeTimer();
        setIsFading(false);
        setStatus((prev) => ({ ...prev, voice_state: "speaking" }));
        try {
          const data = JSON.parse(e.data);
          if (data && data.text) {
            setAssistantResponse((prev) => (prev ? `${prev} ${data.text}` : data.text));
            addLog("tts", `Speaking: "${data.text.substring(0, 50)}..."`, "info");
          }
        } catch {
          // Plain notification
        }
      });

      // Assistant finished speaking -> start 3-second fade countdown
      eventSource.addEventListener("tts_finished", () => {
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
        addLog("tts", "Speech playback complete", "info");
        triggerAutoFade();
      });

      // Barge-in (interrupt)
      eventSource.addEventListener("barge_in", () => {
        clearFadeTimer();
        setIsFading(false);
        setStatus((prev) => ({ ...prev, voice_state: "listening" }));
        addLog("vad", "Barge-in interrupt triggered!", "warning");
      });

      // Agent Switch Event (TASK-044)
      eventSource.addEventListener("agent_changed", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          const toAgent = data.to_agent;
          const skinName = data.skin_name || (toAgent === "organizer" ? "Kooki" : "Kairo");
          setStatus((prev) => ({
            ...prev,
            agent: toAgent || prev.agent,
            skin: data.skin_id || prev.skin,
            skin_name: skinName,
          }));
          setIsMorphing(true);
          setSwitchBanner(
            `Switched to ${skinName} (${toAgent === "organizer" ? "Organizer Mode" : "Manager Mode"})`
          );
          addLog("manager", `Mode switched to ${toAgent} (${skinName})`, "info", data);
          setTimeout(() => setIsMorphing(false), 550);
          setTimeout(() => setSwitchBanner(null), 3200);
        } catch {
          // Ignored
        }
      });

      // Dynamic Skin Change Event (TASK-044)
      eventSource.addEventListener("skin_changed", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setStatus((prev) => ({
            ...prev,
            agent: data.agent_type || prev.agent,
            skin: data.skin_id || prev.skin,
            skin_name: data.name || prev.skin_name,
          }));
          setIsMorphing(true);
          setSwitchBanner(`Skin updated: ${data.name}`);
          addLog("manager", `Skin updated: ${data.name} (${data.agent_type})`, "info", data);
          setTimeout(() => setIsMorphing(false), 550);
          setTimeout(() => setSwitchBanner(null), 3200);
        } catch {
          // Ignored
        }
      });

      eventSource.addEventListener("tool_started", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setCurrentAction({
            tool_name: data.tool_name || "action",
            status: "running",
          });
          toggleExpand(true);
          addLog("tool", `Started: ${data.tool_name}`, "info", data.arguments);
        } catch {
          // Ignored
        }
      });

      eventSource.addEventListener("tool_finished", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setCurrentAction((prev) => (prev ? { ...prev, status: "completed" } : null));
          addLog("tool", `Finished: ${data.tool_name || "action"} (${data.status || "completed"})`, "info", data.result_data);
        } catch {
          setCurrentAction((prev) => (prev ? { ...prev, status: "completed" } : null));
        }
        setTimeout(() => {
          setCurrentAction(null);
        }, 3000);
      });

      eventSource.addEventListener("confirmation_required", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setConfirmation(data);
        setStatus((prev) => ({ ...prev, voice_state: "waiting_for_confirmation" }));
        toggleExpand(true);
        addLog("policy", `Confirmation required: ${data.action}`, "warning", data);
      });

      eventSource.addEventListener("confirmation_received", () => {
        setConfirmation(null);
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
        addLog("policy", "Confirmation decision received", "info");
      });

      // Dynamic Privacy Mode Change Event (TASK-046)
      eventSource.addEventListener("privacy_mode_changed", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setStatus((prev) => ({ ...prev, privacy_mode: data.mode }));
          setSwitchBanner(data.description || `Privacy mode set to ${data.mode}`);
          addLog("policy", `Privacy mode set to ${data.mode}`, "info");
          setTimeout(() => setSwitchBanner(null), 3500);
        } catch {
          // Ignored
        }
      });

      // Structured System Activity Logs
      eventSource.addEventListener("system_log", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          addLog(data.source || "system", data.message, data.level || "info", data.details);
        } catch {
          // Ignored
        }
      });

      // Turn Performance & TTFA Metrics (TASK-047)
      eventSource.addEventListener("metrics_recorded", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setPerfMetrics(data);
          const ttfa = data.ttfa_ms ? `${Math.round(data.ttfa_ms)}ms` : "n/a";
          const stt = data.stt_latency_ms ? `${Math.round(data.stt_latency_ms)}ms` : "n/a";
          const llm = data.llm_ttft_ms ? `${Math.round(data.llm_ttft_ms)}ms` : "n/a";
          addLog("system", `Turn complete — TTFA: ${ttfa} | STT: ${stt} | LLM: ${llm}`, "info", data.metrics);
        } catch {
          // Ignored
        }
      });

      eventSource.onerror = () => {
        setConnected(false);
        eventSource?.close();
        reconnectTimeout = setTimeout(connectSSE, 2500);
      };
    };

    connectSSE();

    return () => {
      eventSource?.close();
      clearTimeout(reconnectTimeout);
      clearFadeTimer();
    };
  }, [clearFadeTimer, triggerAutoFade, toggleExpand]);

  // Send text message to Python backend (REPL mode)
  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || isSubmitting) return;

    const textToSend = inputText.trim();
    setInputText("");
    setIsSubmitting(true);
    clearFadeTimer();
    setIsFading(false);
    setFinalTranscript(textToSend);
    setPartialTranscript("");
    setAssistantResponse("");
    setStatus((prev) => ({ ...prev, voice_state: "processing" }));

    try {
      const res = await fetch(`${API_BASE}/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: textToSend }),
      });

      if (res.ok) {
        const data = await res.json();
        setAssistantResponse(data.response);
        fetchStatus();
        triggerAutoFade();
      }
    } catch {
      setAssistantResponse("Unable to reach Poiesis backend.");
      triggerAutoFade();
    } finally {
      setIsSubmitting(false);
      setStatus((prev) => ({ ...prev, voice_state: "idle" }));
    }
  };

  // Submit confirmation decision (TASK-045)
  const handleConfirmation = useCallback(async (confirmed: boolean) => {
    const current = confirmationRef.current;
    try {
      await fetch(`${API_BASE}/confirmation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_id: current?.request_id,
          confirmed,
        }),
      });
    } catch {
      // Ignored
    } finally {
      setConfirmation(null);
    }
  }, []);

  // Auto-cancel confirmation dialog after 30 seconds of no response (TASK-045)
  useEffect(() => {
    if (!confirmation) {
      setCountdown(30);
      return;
    }

    setCountdown(30);
    const interval = setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          handleConfirmation(false);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [confirmation, handleConfirmation]);

  // Keyboard accessibility for confirmation dialog: Enter / 'y' to Confirm, Escape / 'n' to Cancel (TASK-045)
  useEffect(() => {
    if (!confirmation) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target?.tagName === "INPUT" || target?.tagName === "TEXTAREA") {
        if (e.key === "Escape") {
          handleConfirmation(false);
        }
        return;
      }

      if (e.key === "Enter" || e.key === "y" || e.key === "Y") {
        e.preventDefault();
        handleConfirmation(true);
      } else if (e.key === "Escape" || e.key === "n" || e.key === "N") {
        e.preventDefault();
        handleConfirmation(false);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [confirmation, handleConfirmation]);

  // Close privacy popover on outside click or Escape key (TASK-046)
  useEffect(() => {
    if (!isPrivacyPopoverOpen) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (
        privacyPopoverRef.current &&
        !privacyPopoverRef.current.contains(e.target as Node)
      ) {
        setIsPrivacyPopoverOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setIsPrivacyPopoverOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isPrivacyPopoverOpen]);

  // Switch privacy / intelligence mode immediately (TASK-046)
  const handleSelectPrivacyMode = async (mode: "privacy" | "balanced" | "intelligence") => {
    if (status.privacy_mode === mode || isChangingPrivacy) return;
    setIsChangingPrivacy(true);
    try {
      const res = await fetch(`${API_BASE}/privacy`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      if (res.ok) {
        const data = await res.json();
        setStatus((prev) => ({ ...prev, privacy_mode: data.privacy_mode }));
        setSwitchBanner(data.message || `Switched to ${data.privacy_mode} mode`);
        setTimeout(() => setSwitchBanner(null), 3500);
      }
    } catch {
      // Backend error fallback
    } finally {
      setIsChangingPrivacy(false);
      setIsPrivacyPopoverOpen(false);
    }
  };

  // Pause fade on hover
  const handleTranscriptMouseEnter = () => {
    isHoveredRef.current = true;
    clearFadeTimer();
  };

  const handleTranscriptMouseLeave = () => {
    isHoveredRef.current = false;
    if (assistantResponse && !isFading) {
      triggerAutoFade();
    }
  };

  // Voice state visual configuration
  const getVoiceStateBadge = () => {
    switch (status.voice_state) {
      case "listening":
        return {
          label: "Listening",
          icon: <Mic className="w-3.5 h-3.5 text-emerald-400 animate-pulse" />,
          color: "border-emerald-500/40 text-emerald-300 bg-emerald-950/40",
        };
      case "processing":
        return {
          label: "Processing",
          icon: <Cpu className="w-3.5 h-3.5 text-sky-400 animate-spin" />,
          color: "border-sky-500/40 text-sky-300 bg-sky-950/40",
        };
      case "speaking":
        return {
          label: "Speaking",
          icon: <Volume2 className="w-3.5 h-3.5 text-indigo-400 animate-bounce" />,
          color: "border-indigo-500/40 text-indigo-300 bg-indigo-950/40",
        };
      case "waiting_for_confirmation":
        return {
          label: "Confirmation Required",
          icon: <Sparkles className="w-3.5 h-3.5 text-amber-400 animate-pulse" />,
          color: "border-amber-500/40 text-amber-300 bg-amber-950/40",
        };
      default:
        return {
          label: "Idle",
          icon: <div className="w-2 h-2 rounded-full bg-slate-400 animate-pulse" />,
          color: "border-slate-700/50 text-slate-400 bg-slate-900/40",
        };
    }
  };

  const voiceBadge = getVoiceStateBadge();
  const isKooki = status.agent === "organizer" || status.skin === "kooki";
  const skinKey = isKooki ? "kooki" : "kairo";
  const hasTranscript = Boolean(finalTranscript || partialTranscript || assistantResponse);

  return (
    <div
      data-skin={skinKey}
      className="w-full h-screen p-2.5 flex flex-col justify-start items-center select-none"
    >
      {/* 1. MINIMUM STATE (Compact Capsule/Pill Layout) */}
      {!isExpanded && (
        <div
          data-tauri-drag-region
          onMouseDown={handleDragMouseDown}
          className="w-full max-w-[290px] h-[58px] px-3 py-2 rounded-full glass-capsule flex items-center justify-between cursor-move shadow-2xl transition-all duration-300 hover:scale-[1.02]"
        >
          {/* Agent Avatar with Reactive Aura & Morph (TASK-044) */}
          <div
            onClick={handleToggleMode}
            title="Click to switch Specialist mode"
            className="flex items-center space-x-2.5 cursor-pointer group"
          >
            <AgentAvatar
              skin={skinKey}
              skinName={status.skin_name}
              voiceState={status.voice_state}
              isMorphing={isMorphing}
              connected={connected}
              size="sm"
            />

            {/* Label & Active State */}
            <div className="flex flex-col">
              <div className="flex items-center space-x-1.5">
                <span className="font-semibold text-xs tracking-wide text-white group-hover:text-[var(--hud-text-accent)] transition">
                  {status.skin_name}
                </span>
                <span
                  className={`text-[9px] uppercase font-mono px-1 py-0.2 rounded font-medium border ${
                    isKooki
                      ? "bg-purple-900/50 border-purple-500/40 text-purple-200"
                      : "bg-sky-900/50 border-sky-500/40 text-sky-200"
                  }`}
                >
                  {status.agent}
                </span>
              </div>
              <span className="text-[10px] text-slate-400 capitalize">
                {status.voice_state.replace(/_/g, " ")}
              </span>
            </div>
          </div>

          {/* Voice Indicator Waveform & Expand Trigger */}
          <div className="flex items-center space-x-2">
            {/* 5-State Visualizer (Compact) */}
            {status.voice_state === "listening" ? (
              <div className="flex items-center space-x-0.5 px-1">
                <span className="w-1 h-3 rounded-full bg-emerald-400 animate-eq-1" />
                <span className="w-1 h-5 rounded-full bg-emerald-400 animate-eq-2" />
                <span className="w-1 h-4 rounded-full bg-emerald-400 animate-eq-3" />
                <span className="w-1 h-2.5 rounded-full bg-emerald-400 animate-eq-4" />
              </div>
            ) : status.voice_state === "processing" ? (
              <div className="w-4 h-4 rounded-full border-2 border-sky-400 border-t-transparent animate-orbital mx-1" />
            ) : status.voice_state === "speaking" ? (
              <div className="flex items-center space-x-0.5 px-1">
                <span className="w-1 h-2 rounded-full hud-text-accent bg-current animate-eq-1" />
                <span className="w-1 h-5 rounded-full hud-text-accent bg-current animate-eq-2" />
                <span className="w-1 h-4 rounded-full hud-text-accent bg-current animate-eq-3" />
                <span className="w-1 h-2.5 rounded-full hud-text-accent bg-current animate-eq-4" />
              </div>
            ) : status.voice_state === "waiting_for_confirmation" ? (
              <div className="flex items-center space-x-1 px-1">
                <span className="w-1.5 h-3.5 rounded-full bg-amber-400 animate-amber-beacon" />
                <span className="w-1.5 h-4.5 rounded-full bg-amber-400 animate-amber-beacon" />
              </div>
            ) : (
              <div className="flex items-center space-x-0.5 px-1 opacity-50 animate-breathing">
                <span className="w-1 h-2 rounded-full bg-slate-400" />
                <span className="w-1 h-3 rounded-full bg-slate-400" />
                <span className="w-1 h-2 rounded-full bg-slate-400" />
              </div>
            )}

            {/* Compact Privacy Indicator Button (TASK-046) */}
            <button
              type="button"
              onClick={() => {
                toggleExpand(true);
                setIsPrivacyPopoverOpen(true);
              }}
              title={getPrivacyTooltip(status.privacy_mode)}
              className="flex items-center space-x-1 px-1.5 py-0.5 rounded-full text-[10px] bg-black/40 hover:bg-black/70 border border-white/10 text-slate-300 transition hover:scale-105 cursor-pointer"
            >
              {status.privacy_mode === "privacy" ? (
                <Lock className="w-3 h-3 text-emerald-400" />
              ) : status.privacy_mode === "intelligence" ? (
                <Zap className="w-3 h-3 text-amber-400" />
              ) : (
                <Scale className="w-3 h-3 text-sky-400" />
              )}
            </button>

            <button
              onClick={() => toggleExpand(true)}
              title="Expand HUD"
              className="p-1.5 rounded-full hover:bg-white/15 text-slate-300 hover:text-white transition"
            >
              <Maximize2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* 2. EXPANDED STATE (Full Glassmorphic HUD) */}
      {isExpanded && (
        <div className={`w-full ${isLogsOpen ? "max-w-[420px]" : "max-w-[380px]"} rounded-2xl glass-panel flex flex-col overflow-hidden transition-all duration-300 animate-in fade-in zoom-in-95`}>
          {/* Header with Draggable Region */}
          <div
            data-tauri-drag-region
            onMouseDown={handleDragMouseDown}
            className="px-3.5 py-2.5 glass-header flex items-center justify-between cursor-move select-none border-b border-white/10"
          >
            {/* Agent Identity with Morphing Avatar (TASK-044) */}
            <div
              onClick={handleToggleMode}
              title="Click to toggle Specialist Mode (Kairo <-> Kooki)"
              className="flex items-center space-x-2.5 cursor-pointer group"
            >
              <AgentAvatar
                skin={skinKey}
                skinName={status.skin_name}
                voiceState={status.voice_state}
                isMorphing={isMorphing}
                connected={connected}
                size="md"
              />

              <div>
                <div className="flex items-center space-x-1.5">
                  <span className="font-semibold text-sm tracking-wide text-white group-hover:text-[var(--hud-text-accent)] transition flex items-center space-x-1">
                    <span>{status.skin_name}</span>
                    <RefreshCw className="w-3 h-3 text-slate-400 opacity-0 group-hover:opacity-100 transition" />
                  </span>
                  <span
                    className={`text-[10px] uppercase font-mono px-1.5 py-0.5 rounded font-medium border transition ${
                      isKooki
                        ? "bg-purple-900/50 border-purple-500/40 text-purple-200 group-hover:bg-purple-800/60"
                        : "bg-sky-900/50 border-sky-500/40 text-sky-200 group-hover:bg-sky-800/60"
                    }`}
                  >
                    {status.agent}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 flex items-center space-x-1">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      connected ? "bg-emerald-400" : "bg-rose-500"
                    }`}
                  />
                  <span>{connected ? "Connected" : "Connecting..."}</span>
                </div>
              </div>
            </div>

            {/* Window Controls */}
            <div className="flex items-center space-x-1.5">
              {/* Privacy Mode Indicator & Popover Trigger (TASK-046) */}
              <button
                type="button"
                onClick={() => setIsPrivacyPopoverOpen((prev) => !prev)}
                title={getPrivacyTooltip(status.privacy_mode)}
                className={`flex items-center space-x-1.5 px-2 py-0.5 rounded-full text-[10px] font-medium transition cursor-pointer border shadow-sm ${
                  status.privacy_mode === "privacy"
                    ? "bg-emerald-950/60 border-emerald-500/40 text-emerald-300 hover:bg-emerald-900/60 hover:border-emerald-500/60"
                    : status.privacy_mode === "intelligence"
                    ? "bg-amber-950/60 border-amber-500/40 text-amber-300 hover:bg-amber-900/60 hover:border-amber-500/60"
                    : "bg-sky-950/60 border-sky-500/40 text-sky-300 hover:bg-sky-900/60 hover:border-sky-500/60"
                }`}
              >
                {status.privacy_mode === "privacy" ? (
                  <Lock className="w-3 h-3 text-emerald-400" />
                ) : status.privacy_mode === "intelligence" ? (
                  <Zap className="w-3 h-3 text-amber-400" />
                ) : (
                  <Scale className="w-3 h-3 text-sky-400" />
                )}
                <span className="capitalize">{status.privacy_mode}</span>
              </button>

              {/* Pin Transcript Toggle Button */}
              <button
                type="button"
                onClick={() => setKeepTranscript((prev) => !prev)}
                title={keepTranscript ? "Transcripts Pinned (Auto-fade OFF)" : "Transcripts Unpinned (Auto-fade after 3s)"}
                className={`p-1 rounded-md transition cursor-pointer ${
                  keepTranscript
                    ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                    : "hover:bg-white/10 text-slate-400 hover:text-white"
                }`}
              >
                <Pin className={`w-3.5 h-3.5 ${keepTranscript ? "text-sky-400" : ""}`} />
              </button>

              {/* Activity & Debug Logs Toggle Button */}
              <button
                type="button"
                onClick={toggleLogs}
                title={isLogsOpen ? "Hide Pipeline Logs" : "Show Live Pipeline Logs"}
                className={`p-1 rounded-md transition cursor-pointer relative ${
                  isLogsOpen
                    ? "bg-purple-500/25 text-purple-300 border border-purple-500/40"
                    : "hover:bg-white/10 text-slate-400 hover:text-white"
                }`}
              >
                <Terminal className="w-3.5 h-3.5" />
                {logs.length > 0 && !isLogsOpen && (
                  <span className="absolute -top-0.5 -right-0.5 w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                )}
              </button>

              {/* Minimize Native Window */}
              <button
                onClick={handleMinimize}
                title="Minimize Window"
                className="p-1 rounded-md hover:bg-white/10 text-slate-400 hover:text-white transition cursor-pointer"
              >
                <Minus className="w-3.5 h-3.5" />
              </button>

              {/* Collapse to Capsule/Pill (Minimum State) */}
              <button
                onClick={() => toggleExpand(false)}
                title="Collapse to Pill"
                className="p-1 rounded-md hover:bg-white/10 text-slate-400 hover:text-white transition cursor-pointer"
              >
                <Minimize2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Privacy & Intelligence Mode Popover Modal (TASK-046) */}
          {isPrivacyPopoverOpen && (
            <div
              ref={privacyPopoverRef}
              role="dialog"
              aria-label="Privacy & Intelligence Mode Selector"
              className="m-2.5 p-3 rounded-xl bg-slate-950/95 border border-white/15 backdrop-blur-xl shadow-2xl animate-in fade-in zoom-in-95 flex flex-col space-y-2.5 z-50"
            >
              {/* Popover Header */}
              <div className="flex items-center justify-between pb-2 border-b border-white/10">
                <div className="flex items-center space-x-1.5">
                  <Shield className="w-4 h-4 text-sky-400" />
                  <span className="text-xs font-semibold text-white tracking-wide">
                    Privacy & Intelligence Mode
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setIsPrivacyPopoverOpen(false)}
                  title="Close"
                  className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-white/10 transition cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>

              {/* Explanatory intro */}
              <p className="text-[11px] text-slate-300 leading-relaxed">
                Configure how Poiesis balances offline data privacy against cloud model reasoning capabilities.
              </p>

              {/* 3 Selectable Mode Cards */}
              <div className="flex flex-col space-y-2">
                {PRIVACY_MODES.map((mode) => {
                  const isSelected = status.privacy_mode === mode.id;
                  return (
                    <button
                      key={mode.id}
                      type="button"
                      disabled={isChangingPrivacy}
                      onClick={() => handleSelectPrivacyMode(mode.id)}
                      className={`w-full text-left p-2.5 rounded-lg border transition flex flex-col space-y-1 relative group cursor-pointer ${
                        isSelected
                          ? mode.id === "privacy"
                            ? "bg-emerald-950/50 border-emerald-500/60 ring-1 ring-emerald-500/40 text-slate-100"
                            : mode.id === "intelligence"
                            ? "bg-amber-950/50 border-amber-500/60 ring-1 ring-amber-500/40 text-slate-100"
                            : "bg-sky-950/50 border-sky-500/60 ring-1 ring-sky-500/40 text-slate-100"
                          : "bg-slate-900/60 hover:bg-slate-800/80 border-white/5 text-slate-300 hover:border-white/15"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          {mode.id === "privacy" ? (
                            <Lock className="w-3.5 h-3.5 text-emerald-400" />
                          ) : mode.id === "intelligence" ? (
                            <Zap className="w-3.5 h-3.5 text-amber-400" />
                          ) : (
                            <Scale className="w-3.5 h-3.5 text-sky-400" />
                          )}
                          <span className="text-xs font-semibold text-white">
                            {mode.label}
                          </span>
                          <span
                            className={`text-[9px] uppercase font-mono px-1.5 py-0.5 rounded font-medium border ${
                              mode.id === "privacy"
                                ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30"
                                : mode.id === "intelligence"
                                ? "bg-amber-500/20 text-amber-300 border-amber-500/30"
                                : "bg-sky-500/20 text-sky-300 border-sky-500/30"
                            }`}
                          >
                            {mode.badge}
                          </span>
                        </div>

                        {isSelected && (
                          <div className="flex items-center space-x-1 text-[10px] font-semibold text-emerald-400">
                            <Check className="w-3 h-3" />
                            <span>Active</span>
                          </div>
                        )}
                      </div>

                      <div className="text-[11px] font-medium text-slate-200">
                        {mode.tagline}
                      </div>

                      <div className="text-[10px] text-slate-400 leading-normal">
                        {mode.description}
                      </div>

                      <div className="pt-0.5 flex flex-wrap gap-1">
                        {mode.bullets.map((b, idx) => (
                          <span
                            key={idx}
                            className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-black/40 text-slate-400 border border-white/5"
                          >
                            {b}
                          </span>
                        ))}
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Immediate effect note */}
              <div className="pt-1.5 border-t border-white/10 flex items-center justify-between text-[10px] text-slate-400">
                <div className="flex items-center space-x-1">
                  <Info className="w-3 h-3 text-slate-400" />
                  <span>Immediate effect on next request</span>
                </div>
                <span className="font-mono text-[9px] text-slate-500">Poiesis Privacy</span>
              </div>
            </div>
          )}

          {/* Mode Switch Notification Banner (TASK-044) */}
          {switchBanner && (
            <div className="px-3 py-1.5 bg-gradient-to-r from-[var(--hud-accent-gradient-start)] to-transparent border-b border-white/10 flex items-center space-x-2 text-xs animate-banner-slide">
              <Sparkles className="w-3.5 h-3.5 text-amber-300 shrink-0 animate-pulse" />
              <span className="text-white text-[11px] font-medium tracking-wide">
                {switchBanner}
              </span>
            </div>
          )}

          {/* Voice State & Activity Waveform Bar (TASK-043) */}
          <div className="px-3.5 py-2 flex items-center justify-between bg-black/20 border-b border-white/5">
            <div
              className={`flex items-center space-x-2 px-2.5 py-0.5 rounded-full border text-xs font-medium ${voiceBadge.color}`}
            >
              {voiceBadge.icon}
              <span>{voiceBadge.label}</span>
            </div>

            {/* 60fps Dynamic Equalizer / Activity Bars */}
            {status.voice_state === "listening" ? (
              <div className="flex items-center space-x-1 px-1">
                <span className="w-1 h-3 rounded-full bg-emerald-400 animate-eq-1" />
                <span className="w-1 h-5 rounded-full bg-emerald-400 animate-eq-2" />
                <span className="w-1 h-4 rounded-full bg-emerald-400 animate-eq-3" />
                <span className="w-1 h-6 rounded-full bg-emerald-400 animate-eq-4" />
                <span className="w-1 h-3.5 rounded-full bg-emerald-400 animate-eq-5" />
                <span className="w-1 h-2 rounded-full bg-emerald-400 animate-eq-6" />
              </div>
            ) : status.voice_state === "processing" ? (
              <div className="flex items-center space-x-1.5 px-1">
                <div className="w-3.5 h-3.5 rounded-full border-2 border-sky-400 border-t-transparent animate-orbital" />
                <span className="text-[10px] text-sky-400 font-mono tracking-tight animate-pulse">
                  Thinking
                </span>
              </div>
            ) : status.voice_state === "speaking" ? (
              <div className="flex items-center space-x-1 px-1">
                <span className="w-1 h-2.5 rounded-full hud-text-accent bg-current animate-eq-1" />
                <span className="w-1 h-5 rounded-full hud-text-accent bg-current animate-eq-2" />
                <span className="w-1 h-3.5 rounded-full hud-text-accent bg-current animate-eq-3" />
                <span className="w-1 h-6 rounded-full hud-text-accent bg-current animate-eq-4" />
                <span className="w-1 h-4 rounded-full hud-text-accent bg-current animate-eq-5" />
                <span className="w-1 h-2 rounded-full hud-text-accent bg-current animate-eq-6" />
              </div>
            ) : status.voice_state === "waiting_for_confirmation" ? (
              <div className="flex items-center space-x-1 px-1">
                <span className="w-1.5 h-3.5 rounded-full bg-amber-400 animate-amber-beacon" />
                <span className="w-1.5 h-4.5 rounded-full bg-amber-400 animate-amber-beacon" />
                <span className="w-1.5 h-3.5 rounded-full bg-amber-400 animate-amber-beacon" />
              </div>
            ) : (
              <div className="flex items-center space-x-1 px-1 opacity-50 animate-breathing">
                <span className="w-1 h-2 rounded-full bg-slate-400" />
                <span className="w-1 h-2.5 rounded-full bg-slate-400" />
                <span className="w-1 h-3 rounded-full bg-slate-400" />
                <span className="w-1 h-2 rounded-full bg-slate-400" />
                <span className="w-1 h-1.5 rounded-full bg-slate-400" />
                <span className="w-1 h-2 rounded-full bg-slate-400" />
              </div>
            )}
          </div>

          {/* Current Action Chip */}
          {currentAction && (
            <div className="px-3.5 py-1.5 bg-slate-900/60 border-b border-white/5 flex items-center space-x-2 text-xs">
              <Wrench className="w-3.5 h-3.5 hud-text-accent animate-pulse" />
              <span className="text-slate-300 font-mono text-[11px]">
                {currentAction.tool_name}
              </span>
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded ${
                  currentAction.status === "running"
                    ? "bg-sky-500/20 text-sky-300"
                    : "bg-emerald-500/20 text-emerald-300"
                }`}
              >
                {currentAction.status}
              </span>
            </div>
          )}

          {/* Real-time Turn Latencies & TTFA Strip */}
          {perfMetrics && (
            <div className="px-3.5 py-1 bg-black/40 border-b border-white/5 flex items-center justify-between text-[10px] font-mono">
              <div className="flex items-center space-x-1 text-slate-400">
                <Activity className="w-3 h-3 text-cyan-400" />
                <span className="text-slate-300 font-medium">Turn Latency:</span>
              </div>
              <div className="flex items-center space-x-1.5">
                {perfMetrics.ttfa_ms != null && (
                  <span
                    title="Time To First Audio (Voice responsiveness)"
                    className="px-1.5 py-0.5 rounded bg-emerald-950/70 border border-emerald-500/30 text-emerald-300 font-semibold"
                  >
                    TTFA {Math.round(perfMetrics.ttfa_ms)}ms
                  </span>
                )}
                {perfMetrics.stt_latency_ms != null && (
                  <span
                    title="STT transcription latency"
                    className="px-1.5 py-0.5 rounded bg-sky-950/70 border border-sky-500/30 text-sky-300"
                  >
                    STT {Math.round(perfMetrics.stt_latency_ms)}ms
                  </span>
                )}
                {perfMetrics.llm_ttft_ms != null && (
                  <span
                    title="LLM Time To First Token"
                    className="px-1.5 py-0.5 rounded bg-purple-950/70 border border-purple-500/30 text-purple-300"
                  >
                    LLM {Math.round(perfMetrics.llm_ttft_ms)}ms
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Content Area: Live Transcripts & Confirmations */}
          <div className="p-3.5 flex flex-col space-y-3 max-h-[340px] overflow-y-auto">
            {/* Confirmation Dialog Box (TASK-045) */}
            {confirmation && (() => {
              const isTier4 =
                confirmation.tier === 4 ||
                confirmation.risk_level?.toUpperCase() === "CRITICAL";
              const paramEntries = Object.entries(confirmation.details || {}).filter(
                ([k]) => !["tier", "risk_level"].includes(k)
              );

              return (
                <div
                  role="alertdialog"
                  aria-modal="true"
                  aria-labelledby="confirmation-title"
                  aria-describedby="confirmation-desc"
                  className={`p-3.5 rounded-xl border backdrop-blur-md shadow-xl transition-all duration-300 animate-in fade-in zoom-in-95 ${
                    isTier4
                      ? "bg-rose-950/70 border-rose-500/50 shadow-rose-950/50 text-rose-100"
                      : "bg-amber-950/60 border-amber-500/40 shadow-amber-950/40 text-amber-100"
                  }`}
                >
                  {/* Top Status & Timer Row */}
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center space-x-1.5">
                      {isTier4 ? (
                        <div className="flex items-center space-x-1 px-2 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/30 text-[10px] font-bold text-rose-300 uppercase tracking-wider">
                          <AlertTriangle className="w-3 h-3 text-rose-400 shrink-0" />
                          <span>Tier 4 Critical Action</span>
                        </div>
                      ) : (
                        <div className="flex items-center space-x-1 px-2 py-0.5 rounded-full bg-amber-500/20 border border-amber-500/30 text-[10px] font-bold text-amber-300 uppercase tracking-wider">
                          <Sparkles className="w-3 h-3 text-amber-400 shrink-0" />
                          <span>Tier 3 Action Approval</span>
                        </div>
                      )}
                    </div>

                    {/* Auto-cancel 30s countdown pill */}
                    <div
                      className="flex items-center space-x-1 text-[11px] font-mono text-slate-300 bg-slate-900/60 px-2 py-0.5 rounded-md border border-white/10"
                      title="Auto-cancels if no response is received within 30 seconds"
                    >
                      <Clock className="w-3 h-3 text-slate-400" />
                      <span>{countdown}s</span>
                    </div>
                  </div>

                  {/* Action Description */}
                  <div className="mb-2">
                    <div id="confirmation-title" className="text-xs font-semibold text-slate-300 uppercase tracking-wide">
                      {confirmation.action}
                    </div>
                    <div id="confirmation-desc" className="text-sm font-medium text-white mt-0.5 leading-snug">
                      {confirmation.prompt || `Confirm action: ${confirmation.action}?`}
                    </div>
                  </div>

                  {/* Formatted Parameters (e.g. recipient, subject, command) */}
                  {paramEntries.length > 0 && (
                    <div className="mb-2.5 p-2 rounded-lg bg-slate-900/70 border border-white/5 space-y-1">
                      <div className="text-[10px] uppercase font-mono tracking-wider text-slate-400">
                        Parameters
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {paramEntries.map(([key, val]) => (
                          <div
                            key={key}
                            className="px-2 py-0.5 rounded bg-slate-800/80 border border-white/10 text-[11px] font-mono flex items-center space-x-1 max-w-full"
                          >
                            <span className="text-slate-400">{key}:</span>
                            <span className="text-slate-200 font-medium truncate max-w-[200px]">
                              {typeof val === "object" ? JSON.stringify(val) : String(val)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Tier 4 Warning Banner */}
                  {isTier4 && (
                    <div className="mb-3 px-2.5 py-1.5 rounded-lg bg-rose-500/20 border border-rose-500/40 text-rose-200 text-xs font-semibold flex items-center space-x-2 animate-pulse">
                      <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                      <span>This cannot be undone.</span>
                    </div>
                  )}

                  {/* Voice instructions footnote */}
                  <div className="text-[10px] text-slate-400 mb-2.5 italic">
                    Say <span className="font-semibold text-slate-200">"Yes"</span> to confirm, or{" "}
                    <span className="font-semibold text-slate-200">"No"</span> /{" "}
                    <span className="font-semibold text-slate-200">"Cancel"</span>.
                  </div>

                  {/* Action Buttons: Cancel | Confirm */}
                  <div className="flex items-center justify-end space-x-2 pt-2 border-t border-white/10">
                    <button
                      type="button"
                      onClick={() => handleConfirmation(false)}
                      className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800/90 hover:bg-slate-700 active:scale-95 text-xs font-medium text-slate-300 border border-white/10 transition focus:outline-none focus:ring-2 focus:ring-slate-400"
                    >
                      <XCircle className="w-3.5 h-3.5 text-slate-400" />
                      <span>Cancel (Esc)</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleConfirmation(true)}
                      className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold active:scale-95 shadow transition focus:outline-none focus:ring-2 ${
                        isTier4
                          ? "bg-rose-600 hover:bg-rose-500 text-white shadow-rose-600/30 focus:ring-rose-400"
                          : "bg-amber-500 hover:bg-amber-400 text-slate-950 shadow-amber-500/30 focus:ring-amber-400"
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Confirm (↵)</span>
                    </button>
                  </div>

                  {/* 30s Countdown Visual Progress Bar */}
                  <div className="w-full bg-slate-900/80 h-1 rounded-full overflow-hidden mt-2.5">
                    <div
                      className={`h-full transition-all duration-1000 ease-linear rounded-full ${
                        isTier4 ? "bg-rose-500" : "bg-amber-400"
                      }`}
                      style={{ width: `${(countdown / 30) * 100}%` }}
                    />
                  </div>
                </div>
              );
            })()}

            {/* Live Transcript Display as Floating Pills (TASK-042) */}
            {hasTranscript && (
              <div
                className={`flex flex-col space-y-2.5 transition-all duration-700 ${
                  isFading ? "transcript-fade-exit" : "transcript-fade-enter"
                }`}
                onMouseEnter={handleTranscriptMouseEnter}
                onMouseLeave={handleTranscriptMouseLeave}
              >
                {/* User Speech Pill (partial vs finalized) */}
                {(finalTranscript || partialTranscript) && (
                  <div className="flex flex-col space-y-1">
                    <div className="flex items-center space-x-1.5 text-[10px] uppercase font-mono tracking-wider text-slate-400">
                      <User className="w-3 h-3 text-slate-400" />
                      <span>You</span>
                      {partialTranscript && !finalTranscript && (
                        <span className="flex items-center space-x-1 text-sky-400 font-sans normal-case text-[10px] animate-pulse">
                          <span className="w-1.5 h-1.5 rounded-full bg-sky-400" />
                          <span>listening</span>
                        </span>
                      )}
                    </div>
                    <div
                      className={`p-3 rounded-2xl transcript-pill-user text-xs leading-relaxed transition-opacity duration-150 ${
                        finalTranscript
                          ? "text-slate-100 opacity-100"
                          : "text-slate-400 opacity-80 italic"
                      }`}
                    >
                      {finalTranscript || partialTranscript}
                      {partialTranscript && !finalTranscript && (
                        <span className="inline-block w-1.5 h-3 ml-1 bg-sky-400/80 animate-pulse align-middle" />
                      )}
                    </div>
                  </div>
                )}

                {/* Assistant Streaming Response Pill */}
                {assistantResponse && (
                  <div className="flex flex-col space-y-1">
                    <div className="flex items-center space-x-1.5 text-[10px] uppercase font-mono tracking-wider hud-text-accent">
                      <Bot className="w-3 h-3" />
                      <span>{status.skin_name}</span>
                      {status.voice_state === "speaking" && (
                        <span className="flex items-center space-x-1 text-[10px] font-sans normal-case animate-pulse">
                          <span className="w-1.5 h-1.5 rounded-full bg-current" />
                          <span>speaking</span>
                        </span>
                      )}
                    </div>
                    <div className="p-3.5 rounded-2xl transcript-pill-agent text-xs text-slate-100 shadow-md leading-relaxed">
                      {assistantResponse}
                      {status.voice_state === "speaking" && (
                        <span className="inline-block w-1.5 h-3 ml-1 bg-current animate-pulse align-middle" />
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {!hasTranscript && !confirmation && (
              <div className="py-8 text-center text-xs text-slate-400 italic flex flex-col items-center justify-center space-y-2">
                <Radio className="w-5 h-5 text-slate-500 animate-pulse" />
                <span>Ready. Speak naturally or type below...</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Expandable Debug & Voice Pipeline Console Drawer */}
          {isLogsOpen && (
            <div className="border-t border-white/10 bg-slate-950/95 flex flex-col">
              {/* Drawer Header */}
              <div className="px-3 py-1.5 bg-black/50 border-b border-white/10 flex items-center justify-between select-none">
                <div className="flex items-center space-x-1.5 text-xs text-slate-300 font-mono">
                  <Terminal className="w-3.5 h-3.5 text-cyan-400" />
                  <span className="font-semibold text-white">Live Pipeline Logs</span>
                  <span className="text-[10px] text-slate-400 font-mono">({logs.length})</span>
                </div>
                <div className="flex items-center space-x-1.5">
                  <button
                    type="button"
                    onClick={() => setLogs([])}
                    title="Clear activity logs"
                    className="p-1 rounded text-slate-400 hover:text-rose-400 hover:bg-white/10 transition cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    onClick={toggleLogs}
                    title="Close logs"
                    className="p-1 rounded text-slate-400 hover:text-white hover:bg-white/10 transition cursor-pointer"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </div>
              </div>

              {/* Logs Stream List */}
              <div className="p-2.5 overflow-y-auto space-y-1.5 font-mono text-[10px] max-h-[175px]">
                {logs.length === 0 ? (
                  <div className="text-center py-5 text-slate-500 italic text-[11px]">
                    No activity recorded yet. Speak or type to see real-time pipeline events.
                  </div>
                ) : (
                  logs.map((log) => {
                    const sourceBadgeColors: Record<string, string> = {
                      vad: "bg-emerald-900/60 text-emerald-300 border-emerald-500/30",
                      stt: "bg-sky-900/60 text-sky-300 border-sky-500/30",
                      router: "bg-purple-900/60 text-purple-300 border-purple-500/30",
                      manager: "bg-blue-900/60 text-blue-300 border-blue-500/30",
                      organizer: "bg-fuchsia-900/60 text-fuchsia-300 border-fuchsia-500/30",
                      tool: "bg-amber-900/60 text-amber-300 border-amber-500/30",
                      tts: "bg-indigo-900/60 text-indigo-300 border-indigo-500/30",
                      policy: "bg-rose-900/60 text-rose-300 border-rose-500/30",
                      system: "bg-slate-800 text-slate-300 border-slate-700",
                    };
                    const badgeClass =
                      sourceBadgeColors[log.source] || "bg-slate-800 text-slate-300 border-slate-700";

                    return (
                      <div
                        key={log.id}
                        className="p-1.5 rounded-lg bg-slate-900/90 border border-white/5 flex flex-col space-y-1 leading-snug hover:bg-slate-800/80 transition"
                      >
                        <div className="flex items-center space-x-1.5">
                          <span className="text-slate-500 text-[9px] shrink-0">{log.timestamp}</span>
                          <span
                            className={`px-1 py-0.2 rounded uppercase text-[8px] font-bold border shrink-0 ${badgeClass}`}
                          >
                            {log.source}
                          </span>
                          <span
                            className={`truncate ${
                              log.level === "error"
                                ? "text-rose-400 font-bold"
                                : log.level === "warning"
                                ? "text-amber-300 font-medium"
                                : log.level === "debug"
                                ? "text-slate-400"
                                : "text-slate-200"
                            }`}
                          >
                            {log.message}
                          </span>
                        </div>
                        {log.details && (
                          <div className="text-[9px] text-slate-400 pl-2 border-l border-white/10 truncate font-mono opacity-80">
                            {typeof log.details === "object"
                              ? JSON.stringify(log.details)
                              : String(log.details)}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
                <div ref={logsEndRef} />
              </div>
            </div>
          )}

          {/* Interactive Text Input Bar */}
          <form onSubmit={handleSendMessage} className="p-2.5 bg-black/25 border-t border-white/5">
            <div className="flex items-center rounded-xl bg-slate-900/90 border border-white/10 px-3 py-1.5 focus-within:border-[var(--hud-accent)] transition">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder={`Message ${status.skin_name}...`}
                className="w-full bg-transparent text-xs text-white placeholder-slate-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!inputText.trim() || isSubmitting}
                className="p-1 rounded-lg hud-text-accent hover:text-white disabled:opacity-30 transition"
              >
                <Send className="w-3.5 h-3.5" />
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
