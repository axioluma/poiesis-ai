import React, { useRef, useEffect } from "react";
import {
  Mic,
  Send,
  User,
  Bot,
  Activity,
  Wrench,
  ChevronLeft,
  Terminal,
} from "lucide-react";
import { ChatExchange, PerformanceMetrics, StatusState, CurrentActionData } from "../../types";

interface ChatViewProps {
  exchanges: ChatExchange[];
  status: StatusState;
  inputText: string;
  setInputText: (text: string) => void;
  isSubmitting: boolean;
  isPttRecording: boolean;
  perfMetrics: PerformanceMetrics | null;
  currentAction: CurrentActionData | null;
  onSendMessage: (e: React.FormEvent) => void;
  onStartPtt: () => void;
  onStopPtt: () => void;
  onCollapse?: () => void;
}

export function ChatView({
  exchanges,
  status,
  inputText,
  setInputText,
  isSubmitting,
  isPttRecording,
  perfMetrics,
  currentAction,
  onSendMessage,
  onStartPtt,
  onStopPtt,
  onCollapse,
}: ChatViewProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to latest message on change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [exchanges, currentAction]);

  const activeAgentTitle =
    status.agent === "organizer"
      ? "OPERATIONS SPECIALIST"
      : "EXECUTIVE SUPERVISOR";

  const activeSkinLabel = status.skin_name || (status.agent === "organizer" ? "Kooki" : "Kairo");

  const formatTimestamp = (timestamp?: number) => {
    if (!timestamp) return "--:--:--";
    try {
      return new Date(timestamp).toLocaleTimeString([], {
        hour12: false,
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
    } catch {
      return "--:--:--";
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden font-ui select-none text-p-text">
      {/* ===================================================================== */}
      {/* 1. CHAT HEADER                                                        */}
      {/* ===================================================================== */}
      <header className="h-11 px-4 flex items-center justify-between border-b border-p-frame/80 bg-[#0d1422]/90 shrink-0">
        <div className="flex items-center space-x-2.5">
          {onCollapse && (
            <button
              type="button"
              onClick={onCollapse}
              title="Collapse Chat (Return to Home)"
              className="p-1 rounded text-p-text-muted hover:text-p-text hover:bg-[#1a2536] transition cursor-pointer p-focus-ring md:hidden"
              aria-label="Return to Home"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}

          <div className="flex items-center space-x-2">
            <Terminal className="w-4 h-4 text-p-signal" />
            <span className="font-mono font-medium text-xs sm:text-sm tracking-wider">
              CONVERSATION
            </span>
          </div>

          <span className="text-p-frame-muted">|</span>

          {/* Active Agent & Skin Badge */}
          <div className="flex items-center space-x-1.5 font-mono text-[11px]">
            <span className="w-1.5 h-1.5 rounded-full bg-p-signal" />
            <span className="text-p-text font-semibold uppercase">{activeAgentTitle}</span>
            <span className="text-p-text-muted hidden sm:inline">({activeSkinLabel})</span>
          </div>
        </div>

        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            title="Collapse Chat View"
            className="hidden md:flex items-center space-x-1 px-2.5 py-1 rounded font-mono text-[11px] text-p-text-secondary hover:text-p-text hover:bg-[#1a2536] transition cursor-pointer p-focus-ring"
          >
            <span>[CLOSE]</span>
          </button>
        )}
      </header>

      {/* ===================================================================== */}
      {/* 2. REALTIME TURN LATENCY METRICS STRIP                                */}
      {/* ===================================================================== */}
      {perfMetrics && (
        <div className="px-4 py-1.5 bg-[#101826]/90 border-b border-p-frame/70 flex items-center justify-between text-[11px] font-mono shrink-0">
          <div className="flex items-center space-x-1.5 text-p-text-secondary">
            <Activity className="w-3.5 h-3.5 text-p-signal" />
            <span className="text-p-text font-medium">Telemetry:</span>
          </div>
          <div className="flex items-center space-x-2">
            {perfMetrics.ttfa_ms != null && (
              <span
                title="Time To First Audio (Voice responsiveness)"
                className="px-2 py-0.5 rounded bg-[#162234] border border-p-success/40 text-p-success font-semibold"
              >
                TTFA {Math.round(perfMetrics.ttfa_ms)}ms
              </span>
            )}
            {perfMetrics.stt_latency_ms != null && (
              <span
                title="STT transcription latency"
                className="px-2 py-0.5 rounded bg-[#162234] border border-p-kairo/40 text-p-kairo"
              >
                STT {Math.round(perfMetrics.stt_latency_ms)}ms
              </span>
            )}
            {perfMetrics.llm_ttft_ms != null && (
              <span
                title="LLM Time To First Token"
                className="px-2 py-0.5 rounded bg-[#162234] border border-p-frame text-p-text-secondary"
              >
                LLM {Math.round(perfMetrics.llm_ttft_ms)}ms
              </span>
            )}
          </div>
        </div>
      )}

      {/* Current Tool Execution Banner */}
      {currentAction && (
        <div className="px-4 py-1.5 bg-[#121c2c] border-b border-p-frame/70 flex items-center space-x-2 text-xs shrink-0 font-mono">
          <Wrench className="w-3.5 h-3.5 text-p-signal" />
          <span className="text-p-text-secondary text-[11px]">Executing tool: {currentAction.tool_name}</span>
          <span
            className={`text-[10px] px-2 py-0.5 rounded ${
              currentAction.status === "running"
                ? "bg-[#1f2b3e] text-p-signal border border-p-signal/30"
                : "bg-[#142820] text-p-success border border-p-success/30"
            }`}
          >
            {currentAction.status}
          </span>
        </div>
      )}

      {/* ===================================================================== */}
      {/* 3. MESSAGE FEED (SCROLLABLE TACTICAL STREAM)                           */}
      {/* ===================================================================== */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
        {exchanges.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-p-text-muted space-y-3 select-none my-auto">
            <div className="w-12 h-12 rounded-lg bg-[#141d2c] border border-p-frame flex items-center justify-center">
              <Terminal className="w-6 h-6 text-p-signal/70" />
            </div>
            <div className="text-center font-mono space-y-1">
              <p className="text-xs text-p-text font-semibold uppercase tracking-wider">
                // COMMS CHANNEL STANDBY
              </p>
              <p className="text-[11px] text-p-text-muted max-w-xs leading-relaxed">
                Type an instruction below or hold Spacebar to initiate tactical voice transmission with {activeSkinLabel}.
              </p>
            </div>
          </div>
        ) : (
          exchanges.map((item) => (
            <div key={item.id} className="flex flex-col space-y-1.5">
              {/* User Entry (Right Aligned Tactical Card) */}
              <div className="flex flex-col items-end space-y-1 pl-8 sm:pl-16">
                <div className="flex items-center space-x-2 text-[10px] font-mono text-p-text-muted">
                  <span>[OPERATOR // TX]</span>
                  <span>{formatTimestamp(item.createdAt)}</span>
                </div>
                <div className="flex items-start justify-end space-x-2 w-full">
                  <div className="bg-[#121c2d] border border-p-frame/90 rounded-lg rounded-tr-none px-4 py-2.5 text-xs text-p-text shadow-sm max-w-[85%] break-words select-text">
                    {item.query}
                  </div>
                  <div className="w-7 h-7 rounded bg-[#162132] border border-p-frame flex items-center justify-center shrink-0 mt-0.5 text-p-signal">
                    <User className="w-3.5 h-3.5" />
                  </div>
                </div>
              </div>

              {/* Assistant Entry (Left Aligned Tactical Card) */}
              <div className="flex flex-col items-start space-y-1 pr-8 sm:pr-16 pt-1">
                <div className="flex items-center space-x-2 text-[10px] font-mono text-p-text-muted">
                  <span className={item.skin === "kooki" ? "text-purple-400" : "text-p-kairo"}>
                    [SYS // {item.skin === "kooki" ? "KOOKI" : "KAIRO"}]
                  </span>
                  <span>{formatTimestamp(item.createdAt)}</span>
                </div>
                <div className="flex items-start justify-start space-x-2 w-full">
                  <div
                    className={`w-7 h-7 rounded border flex items-center justify-center shrink-0 mt-0.5 ${
                      item.skin === "kooki"
                        ? "bg-[#181528] border-purple-500/40 text-purple-300"
                        : "bg-[#101b2a] border-p-kairo/40 text-p-kairo"
                    }`}
                  >
                    <Bot className="w-3.5 h-3.5" />
                  </div>
                  <div className="bg-[#0b121e] border border-p-frame/90 rounded-lg rounded-tl-none px-4 py-2.5 text-xs text-p-text shadow-sm max-w-[85%] break-words leading-relaxed select-text">
                    {item.status === "thinking" && !item.reply && (
                      <div className="flex items-center space-x-2 py-0.5 text-p-text-secondary font-mono text-[11px]">
                        <span className="w-1.5 h-1.5 bg-p-signal" />
                        <span className="w-1.5 h-1.5 bg-p-signal opacity-75" />
                        <span className="text-p-signal font-mono tracking-wider">[PROCESSING_INFERENCE]</span>
                      </div>
                    )}
                    {item.reply && (
                      <div className="whitespace-pre-wrap select-text">
                        {item.reply}
                        {item.status === "speaking" && (
                          <span className="inline-block w-1.5 h-3 ml-1 bg-p-signal align-middle" />
                        )}
                      </div>
                    )}
                    {item.status === "error" && (
                      <div className="text-p-error font-medium font-mono text-xs">
                        [INFERENCE_FAILURE]: {item.reply || "Failed to generate reply."}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* ===================================================================== */}
      {/* 4. FLOATING DETACHED COMMAND BAR (INSET WITH CLEARANCE)               */}
      {/* ===================================================================== */}
      <form onSubmit={onSendMessage} className="p-3 sm:p-4 bg-transparent shrink-0">
        <div
          className={`flex items-center rounded-lg bg-[#0e1726] border px-3 py-2 transition ${
            isPttRecording
              ? "border-p-signal bg-[#142034]"
              : "border-p-frame focus-within:border-p-signal/80"
          }`}
        >
          {/* Push-to-Talk Mic Trigger */}
          <button
            type="button"
            onMouseDown={(e) => {
              e.preventDefault();
              onStartPtt();
            }}
            onMouseUp={(e) => {
              e.preventDefault();
              onStopPtt();
            }}
            onTouchStart={(e) => {
              e.preventDefault();
              onStartPtt();
            }}
            onTouchEnd={(e) => {
              e.preventDefault();
              onStopPtt();
            }}
            title="Hold Spacebar or hold this button to speak"
            className={`p-1.5 mr-2 rounded transition cursor-pointer p-focus-ring ${
              isPttRecording
                ? "text-slate-950 bg-p-signal font-semibold"
                : "text-p-text-muted hover:text-p-text hover:bg-[#1a2538]"
            }`}
            aria-label="Push to Talk"
          >
            <Mic className="w-4 h-4" />
          </button>

          {/* Text Input Composer */}
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder={
              isPttRecording
                ? "// RECORDING_VOICE_STREAM... (RELEASE_TO_DISPATCH)"
                : `// COMMAND_${activeSkinLabel.toUpperCase()}... (OR HOLD SPACE TO TRANSMIT)`
            }
            className="w-full bg-transparent text-xs font-mono text-p-text placeholder-p-text-muted/60 focus:outline-none"
            aria-label="Tactical Command Composer"
          />

          {/* Send Action */}
          <button
            type="submit"
            disabled={!inputText.trim() || isSubmitting}
            className="p-1.5 rounded text-p-signal hover:text-p-signal-bright disabled:opacity-20 transition cursor-pointer p-focus-ring"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
