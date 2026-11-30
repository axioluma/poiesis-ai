import { useMemo, useState, useRef } from "react";
import {
  StatusState,
  PerformanceMetrics,
  RadialDestination,
  ConfirmationData,
  ReminderData,
  TaskData,
  ChatExchange,
} from "../../types";
import { AICore } from "../core/AICore";
import { RadialNavigation } from "../core/RadialNavigation";
import { SystemStatusHUD } from "../telemetry/SystemStatusHUD";
import { NotificationsHUD } from "../telemetry/NotificationsHUD";
import { TranscriptionHUD } from "../telemetry/TranscriptionHUD";

interface HomeViewProps {
  status: StatusState;
  connected: boolean;
  isMorphing: boolean;
  isPttRecording: boolean;
  perfMetrics?: PerformanceMetrics | null;
  confirmation?: ConfirmationData | null;
  reminders?: ReminderData[];
  tasks?: TaskData[];
  lastExchange?: ChatExchange | null;
  onNavigate: (destination: RadialDestination) => void;
  onOpenChat?: () => void;
  onToggleTalk: () => void;
  onPttStart?: () => void;
  onPttStop?: () => void;
  onToggleAgentMode?: () => void;
}

export function HomeView({
  status,
  connected,
  isMorphing,
  confirmation,
  reminders = [],
  tasks = [],
  lastExchange,
  onNavigate,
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
    <div className="flex-1 flex flex-col justify-between items-center overflow-hidden select-none font-ui w-full h-full bg-transparent relative">
      {/* LEFT SIDE: Real-time Cyberpunk System Status HUD & Notifications Box (Increased X-axis distance from border) */}
      <div className="hidden lg:flex flex-col space-y-3.5 absolute left-10 sm:left-14 xl:left-18 top-14 sm:top-16 z-20">
        <SystemStatusHUD />
        <NotificationsHUD
          confirmation={confirmation}
          reminders={reminders}
          tasks={tasks}
          onOpenAgenda={() => onNavigate("calendar")}
        />
      </div>

      {/* RIGHT SIDE: Real-time Live Voice Transcription HUD (Increased X-axis distance from border) */}
      <div className="hidden lg:block absolute right-10 sm:right-14 xl:right-18 top-14 sm:top-16 z-20">
        <TranscriptionHUD
          voiceState={status.voice_state}
          lastExchange={lastExchange}
          activeSkinLabel={activeSkinLabel}
        />
      </div>

      {/* ======================================================================= */}
      {/* 1. TOP HEADER: SUPERVISOR BADGE & GREETING                              */}
      {/* ======================================================================= */}
      <div className="pt-8 sm:pt-12 px-6 flex flex-col items-center text-center space-y-3 shrink-0">
        {/* Agent Role & Skin Cyberpunk Box with Thick Gold Border */}
        <div
          style={{
            clipPath:
              "polygon(8px 0, 100% 0, 100% calc(100% - 8px), calc(100% - 8px) 100%, 0 100%, 0 8px)",
          }}
          className="p-[2.5px] bg-[#ffd700] shadow-[0_0_16px_rgba(255,215,0,0.35)]"
        >
          <div
            style={{
              clipPath:
                "polygon(6.5px 0, 100% 0, 100% calc(100% - 6.5px), calc(100% - 6.5px) 100%, 0 100%, 0 6.5px)",
            }}
            className="flex items-center space-x-2.5 px-4 py-1.5 bg-[#080a0f] text-xs font-mono tracking-wider"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-[#ffd700] animate-pulse" />
            <span className="text-p-text font-bold uppercase">{agentRoleLabel}</span>
            <span className="text-[#ffd700] font-bold">·</span>
            <span className="text-[#ffd700] uppercase font-bold">{activeSkinLabel}</span>
          </div>
        </div>

        {/* Dynamic Display Greeting */}
        <h1 className="font-display font-medium text-2xl sm:text-3xl text-p-text tracking-tight pt-1">
          {greeting}
        </h1>
      </div>

      {/* ======================================================================= */}
      {/* 2. CENTER: AI CORE & RADIAL NAVIGATION                                  */}
      {/* ======================================================================= */}
      <div className="flex-1 flex flex-col items-center justify-center relative my-auto p-4">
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
      <div className="pb-4" />
    </div>
  );
}
