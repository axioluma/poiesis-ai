import React from "react";
import {
  Sparkles,
  Minus,
  Minimize2,
  X,
  Mic,
  Cpu,
  Volume2,
  User,
  Settings as SettingsIcon,
} from "lucide-react";
import { StatusState, PerformanceMetrics } from "../../types";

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
      return {
        label: "DISCONNECTED",
        icon: <span className="w-1.5 h-1.5 rounded-full bg-p-error animate-pulse" />,
        color: "border-p-error/50 text-p-error bg-p-error/10",
      };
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
      default:
        return {
          label: "READY",
          icon: <span className="w-1.5 h-1.5 rounded-full bg-p-success" />,
          color: "border-p-frame text-p-text-secondary bg-p-steel",
        };
    }
  };

  const badge = getVoiceBadge();

  return (
    <div className="w-full h-full flex flex-col bg-p-void select-none overflow-hidden text-p-text font-ui">
      <div className="w-full h-full flex flex-col overflow-hidden bg-p-graphite">
        {/* ========================================================================= */}
        {/* GLOBAL SHELL TOP BAR                                                      */}
        {/* ========================================================================= */}
        <header
          data-tauri-drag-region
          onMouseDown={onDragMouseDown}
          className="h-11 px-4 flex items-center justify-between border-b border-p-frame p-bg-void/80 cursor-move shrink-0"
        >
          {/* Left: Product Wordmark & Connection */}
          <div className="flex items-center space-x-3">
            <button
              type="button"
              onClick={onNavigateHome}
              title="Return to Home"
              className="flex items-center space-x-1.5 p-focus-ring cursor-pointer group"
            >
              <span className="font-display font-semibold text-sm tracking-wider text-p-text group-hover:text-p-signal transition-colors">
                POIESIS
              </span>
              <span className="font-mono text-[10px] text-p-text-muted tracking-widest">
                / AITHER
              </span>
            </button>
            <span
              className={`w-2 h-2 rounded-full ${
                connected ? "bg-p-success" : "bg-p-error"
              }`}
              title={connected ? "Backend operational (port 8000)" : "Connecting to backend..."}
            />
          </div>

          {/* Center: System Status & Performance Telemetry */}
          <div className="flex items-center space-x-2">
            <div
              className={`flex items-center space-x-1.5 px-2.5 py-0.5 rounded font-mono text-[11px] font-medium border ${badge.color}`}
            >
              {badge.icon}
              <span className="tracking-wider">{badge.label}</span>
            </div>

            {perfMetrics?.ttfa_ms && (
              <span className="hidden sm:inline-block font-mono text-[10px] text-p-text-muted px-1.5 py-0.5 border border-p-frame-muted rounded">
                TTFA: {Math.round(perfMetrics.ttfa_ms)}ms
              </span>
            )}
          </div>

          {/* Right: Profile, Settings & Window Controls */}
          <div className="flex items-center space-x-1">
            {/* User Profile trigger */}
            <button
              type="button"
              onClick={onOpenProfile}
              title="User Profile & Identity"
              className="px-2 py-1 rounded text-xs text-p-text-secondary hover:text-p-text hover:bg-p-steel transition cursor-pointer flex items-center space-x-1 p-focus-ring"
              aria-label="User Profile"
            >
              <User className="w-3.5 h-3.5" />
              <span className="hidden md:inline font-mono text-[11px]">Profile</span>
            </button>

            {/* Settings trigger */}
            <button
              type="button"
              onClick={onOpenSettings}
              title="System Configuration & Diagnostics"
              className="p-1.5 rounded text-p-text-secondary hover:text-p-text hover:bg-p-steel transition cursor-pointer p-focus-ring"
              aria-label="Settings"
            >
              <SettingsIcon className="w-3.5 h-3.5" />
            </button>

            <span className="w-px h-4 bg-p-frame-muted mx-1" />

            {/* Dock to Capsule */}
            <button
              type="button"
              onClick={onDockToCapsule}
              title="Dock to Floating Capsule (310×60)"
              className="p-1.5 rounded hover:bg-p-steel text-p-text-muted hover:text-p-signal transition cursor-pointer p-focus-ring"
              aria-label="Dock to Capsule"
            >
              <Minimize2 className="w-3.5 h-3.5" />
            </button>

            {/* Minimize Window */}
            <button
              type="button"
              onClick={onMinimizeWindow}
              title="Minimize Window"
              className="p-1.5 rounded hover:bg-p-steel text-p-text-muted hover:text-p-text transition cursor-pointer p-focus-ring"
              aria-label="Minimize Window"
            >
              <Minus className="w-3.5 h-3.5" />
            </button>

            {/* Close Application */}
            <button
              type="button"
              onClick={onCloseWindow}
              title="Close Application"
              className="p-1.5 rounded hover:bg-p-error/20 text-p-text-muted hover:text-p-error transition cursor-pointer p-focus-ring"
              aria-label="Close Application"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Mode Switch Notification Banner */}
        {switchBanner && (
          <div className="px-4 py-1.5 bg-p-steel border-b border-p-frame flex items-center space-x-2 text-xs">
            <Sparkles className="w-3.5 h-3.5 text-p-signal shrink-0 animate-pulse" />
            <span className="text-p-text text-xs font-medium tracking-wide">{switchBanner}</span>
          </div>
        )}

        {/* Main Content Area */}
        <div className="flex-1 overflow-hidden flex flex-col relative p-bg-graphite">
          {children}
        </div>
      </div>
    </div>
  );
}
