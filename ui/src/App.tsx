import React, { useEffect, useState, useRef } from "react";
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
  ChevronDown,
  ChevronUp,
} from "lucide-react";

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

const API_BASE = "http://localhost:8000";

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
  const [isExpanded, setIsExpanded] = useState(true);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom of transcript
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [partialTranscript, finalTranscript, lastResponse]);

  // Fetch initial status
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

      eventSource.addEventListener("confirmation_required", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setConfirmation(data);
        setStatus((prev) => ({ ...prev, voice_state: "waiting_for_confirmation" }));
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

  // Agent accent styling (Kairo cyan vs Kooki purple)
  const isKooki = status.agent === "organizer" || status.skin === "kooki";
  const accentColor = isKooki ? "from-purple-500/20 to-indigo-500/10" : "from-sky-500/20 to-blue-500/10";
  const accentBorder = isKooki ? "border-purple-500/30" : "border-sky-500/30";
  const accentText = isKooki ? "text-purple-400" : "text-sky-400";
  const avatarBg = isKooki ? "bg-purple-600/30 text-purple-200 border-purple-400/40" : "bg-sky-600/30 text-sky-200 border-sky-400/40";

  const voiceBadge = getVoiceStateBadge();

  return (
    <div className="w-full h-screen p-3 flex flex-col justify-start items-center">
      {/* Floating HUD Main Panel */}
      <div
        className={`w-full max-w-[390px] rounded-2xl glass-panel border ${accentBorder} shadow-2xl flex flex-col overflow-hidden transition-all duration-300`}
      >
        {/* Header with Draggable Region */}
        <div
          data-tauri-drag-region
          className={`px-4 py-3 bg-gradient-to-r ${accentColor} flex items-center justify-between cursor-move select-none border-b border-white/5`}
        >
          {/* Agent Identity */}
          <div className="flex items-center space-x-2.5 pointer-events-none">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center font-bold text-sm border shadow-inner ${avatarBg}`}>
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

          {/* Controls: Mode & Collapse */}
          <div className="flex items-center space-x-2">
            <div className="flex items-center space-x-1 px-2 py-1 rounded-full text-[10px] font-medium bg-black/30 border border-white/5 text-slate-300">
              {status.privacy_mode === "privacy" ? (
                <Lock className="w-3 h-3 text-emerald-400" />
              ) : status.privacy_mode === "intelligence" ? (
                <Zap className="w-3 h-3 text-amber-400" />
              ) : (
                <Shield className="w-3 h-3 text-sky-400" />
              )}
              <span className="capitalize">{status.privacy_mode}</span>
            </div>

            <button
              onClick={() => setIsExpanded(!isExpanded)}
              className="p-1 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white transition"
            >
              {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Voice State Indicator */}
        <div className="px-4 py-2 flex items-center justify-between bg-black/10 border-b border-white/5">
          <div
            className={`flex items-center space-x-2 px-2.5 py-1 rounded-full border text-xs font-medium ${voiceBadge.color}`}
          >
            {voiceBadge.icon}
            <span>{voiceBadge.label}</span>
          </div>

          {/* Visual Waveform / Activity Dots */}
          <div className="flex items-center space-x-1">
            <span
              className={`w-1.5 h-3 rounded-full ${accentText} ${
                status.voice_state !== "idle" ? "animate-pulse" : "opacity-30"
              }`}
            />
            <span
              className={`w-1.5 h-5 rounded-full ${accentText} ${
                status.voice_state === "speaking" || status.voice_state === "listening"
                  ? "animate-pulse"
                  : "opacity-30"
              }`}
            />
            <span
              className={`w-1.5 h-4 rounded-full ${accentText} ${
                status.voice_state !== "idle" ? "animate-pulse" : "opacity-30"
              }`}
            />
          </div>
        </div>

        {/* Expandable Content Area */}
        {isExpanded && (
          <div className="p-4 flex flex-col space-y-3 max-h-[360px] overflow-y-auto">
            {/* Confirmation Dialog Box */}
            {confirmation && (
              <div className="p-3.5 rounded-xl bg-amber-950/40 border border-amber-500/40 text-amber-200 shadow-lg animate-in fade-in zoom-in-95">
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
                    className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-xs font-medium text-slate-950 font-semibold shadow transition"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Confirm</span>
                  </button>
                </div>
              </div>
            )}

            {/* Live Transcript Display */}
            {(finalTranscript || partialTranscript) && (
              <div className="flex flex-col space-y-1.5">
                <span className="text-[10px] uppercase font-mono tracking-wider text-slate-400">
                  You
                </span>
                <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 text-xs text-slate-200">
                  {finalTranscript}
                  {partialTranscript && (
                    <span className="text-slate-400 italic"> {partialTranscript}...</span>
                  )}
                </div>
              </div>
            )}

            {/* Assistant Response Display */}
            {lastResponse && (
              <div className="flex flex-col space-y-1.5">
                <span className={`text-[10px] uppercase font-mono tracking-wider ${accentText}`}>
                  {status.skin_name}
                </span>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-white/10 text-xs text-slate-100 shadow-sm leading-relaxed">
                  {lastResponse}
                </div>
              </div>
            )}

            {!finalTranscript && !lastResponse && (
              <div className="py-6 text-center text-xs text-slate-400 italic">
                Speak naturally or type a message below...
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        )}

        {/* Interactive Text Input Bar */}
        <form onSubmit={handleSendMessage} className="p-2.5 bg-black/20 border-t border-white/5">
          <div className="flex items-center rounded-xl bg-slate-900/80 border border-white/10 px-3 py-1.5 focus-within:border-sky-500/50 transition">
            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder={`Ask ${status.skin_name}...`}
              className="w-full bg-transparent text-xs text-white placeholder-slate-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!inputText.trim() || isSubmitting}
              className="p-1 rounded-lg text-slate-400 hover:text-white disabled:opacity-30 transition"
            >
              <Send className="w-3.5 h-3.5" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
