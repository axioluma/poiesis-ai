import React from "react";
import { Sparkles, Mic, Cpu, Volume2 } from "lucide-react";
import { StatusState, PerformanceMetrics } from "../../types";
import { HUDViewportFrame } from "./HUDViewportFrame";

interface AppShellProps {
  status: StatusState;
  connected: boolean;
  switchBanner: string | null;
  perfMetrics?: PerformanceMetrics | null;
  onNavigateHome: () => void;
  onOpenSettings: () => void;
  onOpenProfile: () => void;
  onDockToCapsule: () => void;
  onMinimizeWindow: () => void;
  onCloseWindow: () => void;
  onDragMouseDown: (e: React.MouseEvent) => void;
  children: React.ReactNode;
}

export function AppShell({
  status,
  connected,
  switchBanner,
  perfMetrics,
  onNavigateHome,
  onOpenSettings,
  onOpenProfile,
  onDockToCapsule,
  onMinimizeWindow,
  onCloseWindow,
  onDragMouseDown,
  children,
}: AppShellProps) {
  const getVoiceBadge = () => {
    if (!connected) {
      return null;
    }

    switch (status.voice_state) {
      case "listening":
        return {
          label: "LISTENING",
          icon: <Mic className="w-3.5 h-3.5 text-p-signal animate-pulse" />,
          color: "border-p-signal text-p-signal bg-p-signal/10",
        };
      case "processing":
        return {
          label: "PROCESSING",
          icon: <Cpu className="w-3.5 h-3.5 text-p-kairo animate-spin" />,
          color: "border-p-kairo/60 text-p-kairo bg-p-kairo/10",
        };
      case "speaking":
        return {
          label: "SPEAKING",
          icon: <Volume2 className="w-3.5 h-3.5 text-emerald-400 animate-bounce" />,
          color: "border-emerald-500/50 text-emerald-300 bg-emerald-950/30",
        };
      case "waiting_for_confirmation":
        return {
          label: "CONFIRMATION",
          icon: <Sparkles className="w-3.5 h-3.5 text-p-warning animate-pulse" />,
          color: "border-p-warning text-p-warning bg-p-warning/10",
        };
      default: // idle
        return {
          label: "READY",
          icon: <span className="w-1.5 h-1.5 rounded-full bg-p-success" />,
          color: "border-p-frame text-p-text-secondary bg-p-steel",
        };
    }
  };

  const badge = getVoiceBadge();

  return (
    <HUDViewportFrame
      connected={connected}
      perfMetrics={perfMetrics}
      voiceBadge={badge}
      onNavigateHome={onNavigateHome}
      onOpenSettings={onOpenSettings}
      onOpenProfile={onOpenProfile}
      onDockToCapsule={onDockToCapsule}
      onMinimizeWindow={onMinimizeWindow}
      onCloseWindow={onCloseWindow}
      onDragMouseDown={onDragMouseDown}
    >
      {/* Mode Switch Notification Banner (if active) */}
      {switchBanner && (
        <div className="mb-2 px-4 py-1.5 bg-p-steel/80 border border-p-frame rounded flex items-center space-x-2 text-xs backdrop-blur-sm shrink-0">
          <Sparkles className="w-3.5 h-3.5 text-p-signal shrink-0 animate-pulse" />
          <span className="text-p-text text-xs font-medium tracking-wide">
            {switchBanner}
          </span>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 overflow-hidden flex flex-col relative w-full h-full">
        {children}
      </div>
    </HUDViewportFrame>
  );
}
