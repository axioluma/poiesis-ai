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
} from "lucide-react";
import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";

interface StatusState {
  agent: string;
  skin: string;
  skin_name: string;
  voice_state: string;
  privacy_mode: string;
  session_id: string;
}

interface ConfirmationData {
  request_id?: string;
  action: string;
  prompt?: string;
  details?: Record<string, any>;
}

interface CurrentActionData {
  tool_name: string;
  status: "running" | "completed" | "failed";
}

const API_BASE = "http://localhost:8000";

// Safely invoke Tauri window actions if running in Tauri environment
const isTauriEnv = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

export default function App() {
  const [status, setStatus] = useState<StatusState>({
    agent: "manager",
    skin: "kairo",
    skin_name: "Kairo",
    voice_state: "idle",
    privacy_mode: "balanced",
    session_id: "",
  });

  const [connected, setConnected] = useState(false);
  const [inputText, setInputText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [partialTranscript, setPartialTranscript] = useState("");
  const [finalTranscript, setFinalTranscript] = useState("");
  const [lastResponse, setLastResponse] = useState("");
  const [confirmation, setConfirmation] = useState<ConfirmationData | null>(null);
  const [currentAction, setCurrentAction] = useState<CurrentActionData | null>(null);
  
  // State: "expanded" vs "compact" (Minimum State)
  const [isExpanded, setIsExpanded] = useState(true);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Resize window dynamically between compact and expanded states
  const syncWindowSize = useCallback(async (expanded: boolean) => {
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      if (expanded) {
        await appWindow.setSize(new LogicalSize(400, 600));
      } else {
        await appWindow.setSize(new LogicalSize(310, 76));
      }
    } catch {
      // Gracefully continue in mock/browser environments
    }
  }, []);

  const toggleExpand = (targetState?: boolean) => {
    const nextState = targetState !== undefined ? targetState : !isExpanded;
    setIsExpanded(nextState);
    syncWindowSize(nextState);
  };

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
    // Only drag on primary left button
    if (e.button !== 0 || !isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      appWindow.startDragging();
    } catch {
      // Ignored
    }
  };

  // Auto-scroll to bottom of transcript
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [partialTranscript, finalTranscript, lastResponse, currentAction]);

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

      eventSource.addEventListener("speech_started", () => {
        setStatus((prev) => ({ ...prev, voice_state: "listening" }));
        // Expand on active voice communication
        toggleExpand(true);
      });

      eventSource.addEventListener("speech_ended", () => {
        setStatus((prev) => ({ ...prev, voice_state: "processing" }));
      });

      eventSource.addEventListener("transcript_partial", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setPartialTranscript(data.transcript || "");
      });

      eventSource.addEventListener("transcript_final", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setFinalTranscript(data.transcript || "");
        setPartialTranscript("");
      });

      eventSource.addEventListener("tts_started", () => {
        setStatus((prev) => ({ ...prev, voice_state: "speaking" }));
      });

      eventSource.addEventListener("tts_finished", () => {
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
      });

      eventSource.addEventListener("agent_changed", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setStatus((prev) => ({
          ...prev,
          agent: data.to_agent || prev.agent,
          skin: data.skin_id || prev.skin,
          skin_name: data.skin_name || (data.to_agent === "organizer" ? "Kooki" : "Kairo"),
        }));
      });

      eventSource.addEventListener("skin_changed", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setStatus((prev) => ({
          ...prev,
          agent: data.agent_type || prev.agent,
          skin: data.skin_id || prev.skin,
          skin_name: data.name || prev.skin_name,
        }));
      });

      eventSource.addEventListener("tool_started", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setCurrentAction({
            tool_name: data.tool_name || "action",
            status: "running",
          });
          toggleExpand(true);
        } catch {
          // Ignored
        }
      });

      eventSource.addEventListener("tool_finished", () => {
        setCurrentAction((prev) => (prev ? { ...prev, status: "completed" } : null));
        setTimeout(() => {
          setCurrentAction(null);
        }, 3000);
      });

      eventSource.addEventListener("confirmation_required", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setConfirmation(data);
        setStatus((prev) => ({ ...prev, voice_state: "waiting_for_confirmation" }));
        // Automatically expand so the user can review and confirm immediately
        toggleExpand(true);
      });

      eventSource.addEventListener("confirmation_received", () => {
        setConfirmation(null);
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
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
    };
  }, []);

  // Send text message to Python backend
  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || isSubmitting) return;

    const textToSend = inputText.trim();
    setInputText("");
    setIsSubmitting(true);
    setFinalTranscript(textToSend);
    setPartialTranscript("");
    setStatus((prev) => ({ ...prev, voice_state: "processing" }));

    try {
      const res = await fetch(`${API_BASE}/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: textToSend }),
      });

      if (res.ok) {
        const data = await res.json();
        setLastResponse(data.response);
        fetchStatus();
      }
    } catch {
      setLastResponse("Unable to reach Poiesis backend.");
    } finally {
      setIsSubmitting(false);
      setStatus((prev) => ({ ...prev, voice_state: "idle" }));
    }
  };

  // Submit confirmation decision
  const handleConfirmation = async (confirmed: boolean) => {
    try {
      await fetch(`${API_BASE}/confirmation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_id: confirmation?.request_id,
          confirmed,
        }),
      });
      setConfirmation(null);
    } catch {
      // Ignored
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
          icon: <div className="w-2 h-2 rounded-full bg-slate-400" />,
          color: "border-slate-700/50 text-slate-400 bg-slate-900/40",
        };
    }
  };

  const voiceBadge = getVoiceStateBadge();
  const skinKey = status.skin || (status.agent === "organizer" ? "kooki" : "kairo");

  return (
    <div
      data-skin={skinKey}
      className="w-full h-screen p-2.5 flex flex-col justify-start items-center select-none"
    >
      {/* 1. MINIMUM STATE (Compact Pill Layout) */}
      {!isExpanded && (
        <div
          data-tauri-drag-region
          onMouseDown={handleDragMouseDown}
          className="w-full max-w-[290px] h-[58px] px-3 py-2 rounded-full glass-capsule flex items-center justify-between cursor-move shadow-2xl transition-all duration-300 hover:scale-[1.02]"
        >
          {/* Agent Avatar */}
          <div className="flex items-center space-x-2.5 pointer-events-none">
            <div className="w-9 h-9 rounded-full flex items-center justify-center font-bold text-sm hud-avatar shadow-md relative">
              {status.skin_name.charAt(0)}
              <span
                className={`absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full border-2 border-slate-900 ${
                  connected ? "bg-emerald-400" : "bg-rose-500"
                }`}
              />
            </div>

            {/* Label & Active State */}
            <div className="flex flex-col">
              <div className="flex items-center space-x-1.5">
                <span className="font-semibold text-xs tracking-wide text-white">
                  {status.skin_name}
                </span>
                <span className="text-[9px] uppercase font-mono px-1 py-0.2 rounded bg-white/10 text-slate-300">
                  {status.agent}
                </span>
              </div>
              <span className="text-[10px] text-slate-400 capitalize">
                {status.voice_state}
              </span>
            </div>
          </div>

          {/* Voice Indicator Bars & Expand Trigger */}
          <div className="flex items-center space-x-2">
            <div className="flex items-center space-x-1 px-1">
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-1 bg-current"
                    : "h-2 bg-slate-500/40"
                }`}
              />
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-2 bg-current"
                    : "h-3.5 bg-slate-500/40"
                }`}
              />
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-3 bg-current"
                    : "h-2 bg-slate-500/40"
                }`}
              />
            </div>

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
        <div className="w-full max-w-[380px] rounded-2xl glass-panel flex flex-col overflow-hidden transition-all duration-300 animate-in fade-in zoom-in-95">
          {/* Header with Draggable Region */}
          <div
            data-tauri-drag-region
            onMouseDown={handleDragMouseDown}
            className="px-3.5 py-2.5 glass-header flex items-center justify-between cursor-move select-none border-b border-white/10"
          >
            {/* Agent Identity */}
            <div className="flex items-center space-x-2.5 pointer-events-none">
              <div className="w-8 h-8 rounded-full flex items-center justify-center font-bold text-sm hud-avatar shadow-inner">
                {status.skin_name.charAt(0)}
              </div>
              <div>
                <div className="flex items-center space-x-1.5">
                  <span className="font-semibold text-sm tracking-wide text-white">
                    {status.skin_name}
                  </span>
                  <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-white/10 text-slate-300">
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
              {/* Privacy Pill */}
              <div className="flex items-center space-x-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-black/40 border border-white/5 text-slate-300">
                {status.privacy_mode === "privacy" ? (
                  <Lock className="w-3 h-3 text-emerald-400" />
                ) : status.privacy_mode === "intelligence" ? (
                  <Zap className="w-3 h-3 text-amber-400" />
                ) : (
                  <Shield className="w-3 h-3 text-sky-400" />
                )}
                <span className="capitalize">{status.privacy_mode}</span>
              </div>

              {/* Minimize Native Window */}
              <button
                onClick={handleMinimize}
                title="Minimize Window"
                className="p-1 rounded-md hover:bg-white/10 text-slate-400 hover:text-white transition"
              >
                <Minus className="w-3.5 h-3.5" />
              </button>

              {/* Collapse to Capsule/Pill (Minimum State) */}
              <button
                onClick={() => toggleExpand(false)}
                title="Collapse to Pill"
                className="p-1 rounded-md hover:bg-white/10 text-slate-400 hover:text-white transition"
              >
                <Minimize2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Voice State & Activity Waveform Bar */}
          <div className="px-3.5 py-2 flex items-center justify-between bg-black/20 border-b border-white/5">
            <div
              className={`flex items-center space-x-2 px-2.5 py-0.5 rounded-full border text-xs font-medium ${voiceBadge.color}`}
            >
              {voiceBadge.icon}
              <span>{voiceBadge.label}</span>
            </div>

            {/* Real-time Waveform Bars */}
            <div className="flex items-center space-x-1 px-1">
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-1 bg-current"
                    : "h-2 bg-slate-500/30"
                }`}
              />
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-2 bg-current"
                    : "h-4 bg-slate-500/30"
                }`}
              />
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-3 bg-current"
                    : "h-3 bg-slate-500/30"
                }`}
              />
              <span
                className={`w-1 rounded-full hud-text-accent ${
                  status.voice_state === "listening" || status.voice_state === "speaking"
                    ? "animate-voice-wave-4 bg-current"
                    : "h-2 bg-slate-500/30"
                }`}
              />
            </div>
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

          {/* Content Area: Transcripts & Confirmations */}
          <div className="p-3.5 flex flex-col space-y-3 max-h-[340px] overflow-y-auto">
            {/* Confirmation Dialog Box */}
            {confirmation && (
              <div className="p-3 rounded-xl bg-amber-950/40 border border-amber-500/40 text-amber-200 shadow-lg animate-in fade-in zoom-in-95">
                <div className="flex items-start space-x-2 mb-2">
                  <Sparkles className="w-4 h-4 text-amber-400 mt-0.5 shrink-0" />
                  <div>
                    <div className="text-xs font-semibold text-amber-300">
                      Confirmation Required
                    </div>
                    <div className="text-sm text-slate-200 mt-0.5">
                      {confirmation.prompt || `Confirm action: ${confirmation.action}?`}
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-end space-x-2 mt-3 pt-2 border-t border-amber-500/20">
                  <button
                    onClick={() => handleConfirmation(false)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800/80 hover:bg-slate-700 text-xs font-medium text-slate-300 border border-white/10 transition"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>Cancel</span>
                  </button>
                  <button
                    onClick={() => handleConfirmation(true)}
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-xs font-semibold text-slate-950 shadow transition"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Confirm</span>
                  </button>
                </div>
              </div>
            )}

            {/* Live Transcript Display */}
            {(finalTranscript || partialTranscript) && (
              <div className="flex flex-col space-y-1">
                <span className="text-[10px] uppercase font-mono tracking-wider text-slate-400">
                  You
                </span>
                <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-xs text-slate-200 shadow-inner">
                  {finalTranscript}
                  {partialTranscript && (
                    <span className="text-slate-400 italic"> {partialTranscript}...</span>
                  )}
                </div>
              </div>
            )}

            {/* Assistant Response Display */}
            {lastResponse && (
              <div className="flex flex-col space-y-1">
                <span className="text-[10px] uppercase font-mono tracking-wider hud-text-accent">
                  {status.skin_name}
                </span>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-white/10 text-xs text-slate-100 shadow-sm leading-relaxed">
                  {lastResponse}
                </div>
              </div>
            )}

            {!finalTranscript && !lastResponse && !confirmation && (
              <div className="py-8 text-center text-xs text-slate-400 italic flex flex-col items-center justify-center space-y-2">
                <Radio className="w-5 h-5 text-slate-500 animate-pulse" />
                <span>Ready. Speak naturally or type below...</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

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
