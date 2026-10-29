import { useMemo, useState, useRef } from "react";
import { Mic, MessageSquare, ArrowRightLeft, Shield } from "lucide-react";
import { StatusState, PerformanceMetrics, RadialDestination } from "../../types";
import { AICore } from "../core/AICore";
import { RadialNavigation } from "../core/RadialNavigation";

interface HomeViewProps {
  status: StatusState;
  connected: boolean;
  isMorphing: boolean;
  isPttRecording: boolean;
  perfMetrics?: PerformanceMetrics | null;
  onNavigate: (destination: RadialDestination) => void;
  onOpenChat: () => void;
  onToggleTalk: () => void;
  onPttStart?: () => void;
  onPttStop?: () => void;
  onToggleAgentMode: () => void;
}

export function HomeView({
  status,
  connected,
  isMorphing,
  isPttRecording,
  perfMetrics,
  onNavigate,
  onOpenChat,
  onToggleTalk,
  onPttStart,
  onPttStop,
  onToggleAgentMode,
}: HomeViewProps) {
  const [isRadialOpen, setIsRadialOpen] = useState(false);
  const coreButtonRef = useRef<HTMLButtonElement | null>(null);

  // Context-aware dynamic greeting
  const greeting = useMemo(() => {
    const hour = new Date().getHours();
    if (hour >= 5 && hour < 12) return "Good morning.";
    if (hour >= 12 && hour < 17) return "Good afternoon.";
    if (hour >= 17 && hour < 22) return "Good evening.";
    return "Good night.";
  }, []);

  // Display name of active agent role
  const agentRoleLabel = useMemo(() => {
    if (status.agent === "organizer") {
      return "PERSONAL OPERATIONS SPECIALIST";
    }
    return "EXECUTIVE SUPERVISOR";
  }, [status.agent]);

  const activeSkinLabel = status.skin_name || (status.agent === "organizer" ? "Kooki" : "Kairo");

  const handleCoreClick = () => {
    setIsRadialOpen((prev) => !prev);
  };

  return (
    <div className="flex-1 flex flex-col justify-between overflow-hidden select-none font-ui w-full h-full bg-p-void">
      {/* ======================================================================= */}
      {/* MAIN CENTERED HERO STACK                                                */}
      {/* ======================================================================= */}
      <div className="flex-1 flex flex-col items-center justify-center p-6 overflow-y-auto w-full max-w-xl mx-auto space-y-5 sm:space-y-6">
        {/* 1. TOP HEADER: AGENT ROLE & GREETING */}
        <div className="flex flex-col items-center text-center space-y-1.5 shrink-0">
          {/* Agent Role & Skin Badge */}
          <div className="flex items-center space-x-2 px-3 py-1 rounded-full p-bg-steel border border-p-frame text-xs font-mono tracking-wider">
            <span className="w-1.5 h-1.5 rounded-full bg-p-signal" />
            <span className="text-p-text font-medium">{agentRoleLabel}</span>
            <span className="text-p-text-muted">·</span>
            <span className="text-p-text-secondary uppercase">{activeSkinLabel}</span>
          </div>

          {/* Dynamic Display Greeting */}
          <h1 className="font-display font-medium text-2xl sm:text-3xl text-p-text tracking-tight pt-1">
            {greeting}
          </h1>
          <p className="font-ui text-xs sm:text-sm text-p-text-secondary max-w-md">
            What would you like me to take care of?
          </p>
        </div>

        {/* 2. CENTER: AI CORE & RADIAL NAVIGATION */}
        <div className="flex flex-col items-center justify-center relative my-2">
          <RadialNavigation
            open={isRadialOpen}
            onClose={() => setIsRadialOpen(false)}
            onNavigate={(dest) => {
              setIsRadialOpen(false);
              onNavigate(dest);
            }}
            coreButtonRef={coreButtonRef}
          >
            <AICore
              coreButtonRef={coreButtonRef}
              skin={status.skin}
              skinName={status.skin_name}
              voiceState={status.voice_state}
              isMorphing={isMorphing}
              connected={connected}
              accentColor={status.accent_color}
              onCoreClick={handleCoreClick}
              interactive={true}
              isMenuOpen={isRadialOpen}
            />
          </RadialNavigation>
        </div>

        {/* 3. PRIMARY CONTROLS: TALK & OPEN CHAT */}
        <div className="flex items-center justify-center space-x-3 w-full max-w-md pt-2">
          {/* Talk / Push-to-Talk Action */}
          <button
            type="button"
            onClick={onToggleTalk}
            onMouseDown={onPttStart}
            onMouseUp={onPttStop}
            className={`flex-1 flex items-center justify-center space-x-2 py-2.5 px-4 rounded-xl font-mono text-xs font-semibold tracking-wider transition-all duration-200 cursor-pointer p-focus-ring ${
              isPttRecording || status.voice_state === "listening"
                ? "bg-p-signal text-p-signal-ink shadow-lg shadow-p-signal/30 animate-pulse"
                : "p-bg-steel hover:p-bg-graphite text-p-text border border-p-frame hover:border-p-signal/60"
            }`}
            aria-label="Talk or Push-to-Talk"
          >
            <Mic className="w-4 h-4" />
            <span>
              {isPttRecording
                ? "RECORDING..."
                : status.voice_state === "listening"
                ? "LISTENING..."
                : "TALK"}
            </span>
          </button>

          {/* Open Chat Action */}
          <button
            type="button"
            onClick={onOpenChat}
            className="flex-1 flex items-center justify-center space-x-2 py-2.5 px-4 rounded-xl font-mono text-xs font-semibold tracking-wider p-bg-steel hover:p-bg-graphite text-p-text border border-p-frame hover:border-p-signal/60 transition-all duration-200 cursor-pointer p-focus-ring"
            aria-label="Open Chat Workspace"
          >
            <MessageSquare className="w-4 h-4 text-p-signal" />
            <span>OPEN CHAT</span>
          </button>
        </div>
      </div>

      {/* ======================================================================= */}
      {/* 4. GROUNDED FULL-WIDTH FOOTER                                           */}
      {/* ======================================================================= */}
      <footer className="w-full px-6 py-2.5 border-t border-p-frame p-bg-void/80 flex items-center justify-between font-mono text-[11px] text-p-text-muted shrink-0 select-none">
        {/* Active Agent Mode Switcher Trigger */}
        <button
          type="button"
          onClick={onToggleAgentMode}
          title="Switch between Executive Supervisor and Operations Specialist"
          className="flex items-center space-x-1.5 text-p-text-secondary hover:text-p-text transition cursor-pointer p-focus-ring rounded py-1 px-2 hover:p-bg-steel/50"
        >
          <ArrowRightLeft className="w-3.5 h-3.5 text-p-signal" />
          <span>{status.agent === "manager" ? "Switch to Organizer" : "Switch to Manager"}</span>
        </button>

        {/* Privacy & Engine Status */}
        <div className="flex items-center space-x-3 text-p-text-secondary">
          <span className="flex items-center space-x-1.5">
            <Shield className="w-3.5 h-3.5 text-p-signal" />
            <span className="capitalize">{status.privacy_mode} Mode</span>
          </span>
          {perfMetrics?.full_response_ms && (
            <span className="text-[10px] text-p-text-muted">
              {Math.round(perfMetrics.full_response_ms)}ms
            </span>
          )}
        </div>
      </footer>
    </div>
  );
}

