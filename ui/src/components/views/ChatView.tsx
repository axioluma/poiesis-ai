import React, { useRef, useEffect } from "react";
import {
  Mic,
  Send,
  User,
  Bot,
  Activity,
  Wrench,
  ChevronLeft,
  MessageSquare,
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
      ? "PERSONAL OPERATIONS SPECIALIST"
      : "EXECUTIVE SUPERVISOR";

  const activeSkinLabel = status.skin_name || (status.agent === "organizer" ? "Kooki" : "Kairo");

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden p-bg-graphite font-ui select-none text-p-text">
      {/* ===================================================================== */}
      {/* 1. CHAT HEADER                                                        */}
      {/* ===================================================================== */}
      <header className="h-11 px-4 flex items-center justify-between border-b border-p-frame p-bg-void/70 shrink-0">
        <div className="flex items-center space-x-2.5">
          {onCollapse && (
            <button
              type="button"
              onClick={onCollapse}
              title="Collapse Chat (Return to Home)"
              className="p-1 rounded text-p-text-muted hover:text-p-text hover:p-bg-steel transition cursor-pointer p-focus-ring md:hidden"
              aria-label="Return to Home"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}

          <div className="flex items-center space-x-2">
            <MessageSquare className="w-4 h-4 text-p-signal" />
            <span className="font-display font-medium text-xs sm:text-sm tracking-wide">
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
            className="hidden md:flex items-center space-x-1 px-2.5 py-1 rounded font-mono text-[11px] text-p-text-secondary hover:text-p-text hover:p-bg-steel transition cursor-pointer p-focus-ring"
          >
            <span>Close Panel</span>
          </button>
        )}
      </header>

      {/* ===================================================================== */}
      {/* 2. REALTIME TURN LATENCY METRICS STRIP                                */}
      {/* ===================================================================== */}
      {perfMetrics && (
        <div className="px-4 py-1.5 p-bg-steel/60 border-b border-p-frame flex items-center justify-between text-[11px] font-mono shrink-0">
          <div className="flex items-center space-x-1.5 text-p-text-secondary">
            <Activity className="w-3.5 h-3.5 text-p-signal" />
            <span className="text-p-text font-medium">Turn Latency:</span>
          </div>
          <div className="flex items-center space-x-2">
            {perfMetrics.ttfa_ms != null && (
              <span
                title="Time To First Audio (Voice responsiveness)"
                className="px-2 py-0.5 rounded p-bg-steel border border-p-success/40 text-p-success font-semibold"
              >
                TTFA {Math.round(perfMetrics.ttfa_ms)}ms
              </span>
            )}
            {perfMetrics.stt_latency_ms != null && (
              <span
                title="STT transcription latency"
                className="px-2 py-0.5 rounded p-bg-steel border border-p-kairo/40 text-p-kairo"
              >
                STT {Math.round(perfMetrics.stt_latency_ms)}ms
              </span>
            )}
            {perfMetrics.llm_ttft_ms != null && (
              <span
                title="LLM Time To First Token"
                className="px-2 py-0.5 rounded p-bg-steel border border-p-frame text-p-text-secondary"
              >
                LLM {Math.round(perfMetrics.llm_ttft_ms)}ms
              </span>
            )}
          </div>
        </div>
      )}

      {/* Current Tool Execution Banner */}
      {currentAction && (
        <div className="px-4 py-1.5 p-bg-steel border-b border-p-frame flex items-center space-x-2 text-xs shrink-0 font-mono">
          <Wrench className="w-3.5 h-3.5 text-p-signal animate-pulse" />
          <span className="text-p-text-secondary text-[11px]">Executing tool: {currentAction.tool_name}</span>
          <span
            className={`text-[10px] px-2 py-0.5 rounded ${
              currentAction.status === "running"
                ? "bg-p-signal/20 text-p-signal border border-p-signal/30"
                : "bg-p-success/20 text-p-success border border-p-success/30"
            }`}
          >
            {currentAction.status}
          </span>
        </div>
      )}

      {/* ===================================================================== */}
      {/* 3. MESSAGE FEED (SCROLLABLE)                                          */}
      {/* ===================================================================== */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {exchanges.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-p-text-muted space-y-2 select-none my-auto">
            <div className="w-12 h-12 rounded-xl p-bg-steel border border-p-frame flex items-center justify-center">
              <MessageSquare className="w-6 h-6 text-p-signal/60 animate-pulse" />
            </div>
            <p className="font-display text-sm text-p-text font-medium">Start a conversation</p>
            <p className="font-mono text-xs text-p-text-muted text-center max-w-xs">
              Type a request or hold Spacebar to speak with {activeAgentTitle.toLowerCase()}.
            </p>
          </div>
        ) : (
          exchanges.map((item) => (
            <div key={item.id} className="flex flex-col space-y-2 animate-in fade-in duration-150">
              {/* User Bubble (Right Aligned) */}
              <div className="flex items-start justify-end space-x-2 pl-10 sm:pl-16">
                <div className="p-bg-steel border border-p-frame rounded-xl rounded-tr-none px-4 py-2.5 text-xs text-p-text shadow-sm max-w-[85%] break-words">
                  {item.query}
                </div>
                <div className="w-7 h-7 rounded-full p-bg-steel border border-p-signal/40 flex items-center justify-center shrink-0 mt-0.5 text-p-signal">
                  <User className="w-4 h-4" />
                </div>
              </div>

              {/* Assistant Bubble (Left Aligned) */}
              <div className="flex items-start justify-start space-x-2 pr-10 sm:pr-16">
                <div
                  className={`w-7 h-7 rounded-full border flex items-center justify-center shrink-0 mt-0.5 ${
                    item.skin === "kooki"
                      ? "p-bg-steel border-purple-500/40 text-purple-300"
                      : "p-bg-steel border-p-kairo/40 text-p-kairo"
                  }`}
                >
                  <Bot className="w-4 h-4" />
                </div>
                <div className="p-bg-void/90 border border-p-frame rounded-xl rounded-tl-none px-4 py-2.5 text-xs text-p-text shadow-sm max-w-[85%] break-words leading-relaxed">
                  {item.status === "thinking" && !item.reply && (
                    <div className="flex items-center space-x-1.5 py-0.5 text-p-text-secondary font-mono text-[11px]">
                      <span className="w-1.5 h-1.5 rounded-full bg-p-signal animate-pulse" />
                      <span className="w-1.5 h-1.5 rounded-full bg-p-signal animate-pulse delay-75" />
                      <span className="w-1.5 h-1.5 rounded-full bg-p-signal animate-pulse delay-150" />
                      <span className="ml-1 text-p-signal">Reasoning...</span>
                    </div>
                  )}
                  {item.reply && (
                    <div className="whitespace-pre-wrap select-text">
                      {item.reply}
                      {item.status === "speaking" && (
                        <span className="inline-block w-1.5 h-3 ml-1 bg-p-signal animate-pulse align-middle" />
                      )}
                    </div>
                  )}
                  {item.status === "error" && (
                    <div className="text-p-error font-medium font-mono text-xs">
                      {item.reply || "Failed to generate reply."}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* ===================================================================== */}
      {/* 4. COMPOSER & VOICE PTT BAR                                           */}
      {/* ===================================================================== */}
      <form onSubmit={onSendMessage} className="p-3 border-t border-p-frame p-bg-void/80 shrink-0">
        <div
          className={`flex items-center rounded-lg p-bg-steel border px-3 py-1.5 transition ${
            isPttRecording
              ? "border-p-signal ring-2 ring-p-signal/30"
              : "border-p-frame focus-within:border-p-signal"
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
                ? "text-p-signal-ink bg-p-signal animate-pulse"
                : "text-p-text-muted hover:text-p-text hover:p-bg-graphite"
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
                ? "Recording voice... (Release to send)"
                : `Message ${activeSkinLabel}... (or hold Space to speak)`
            }
            className="w-full bg-transparent text-xs text-p-text placeholder-p-text-muted focus:outline-none"
            aria-label="Message Composer"
          />

          {/* Send Action */}
          <button
            type="submit"
            disabled={!inputText.trim() || isSubmitting}
            className="p-1.5 rounded text-p-signal hover:text-p-signal-bright disabled:opacity-30 transition cursor-pointer p-focus-ring"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
