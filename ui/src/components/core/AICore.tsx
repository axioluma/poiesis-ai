import React from "react";
import { AgentAvatar } from "../AgentAvatar";

interface AICoreProps {
  skin: string;
  skinName: string;
  voiceState: string;
  isMorphing: boolean;
  connected: boolean;
  accentColor?: string | null;
  onCoreClick?: () => void;
  interactive?: boolean;
  isMenuOpen?: boolean;
  coreButtonRef?: React.Ref<HTMLButtonElement>;
}

/**
 * AICore — The central visual and navigational anchor of Poiesis.
 * Features a mechanical concentric frame with dynamic voice-state animations
 * and houses the active companion skin at its center.
 */
export function AICore({
  skin,
  skinName,
  voiceState,
  isMorphing,
  connected,
  accentColor = "#0ea5e9",
  onCoreClick,
  interactive = true,
  isMenuOpen = false,
  coreButtonRef,
}: AICoreProps) {
  const isListening = voiceState === "listening";
  const isProcessing = voiceState === "processing";
  const isSpeaking = voiceState === "speaking";
  const isWaitingConfirmation = voiceState === "waiting_for_confirmation";
  const isError = voiceState === "error" || !connected;

  // Resolve core ring styling based on voice state and menu state
  const getCoreGlow = () => {
    if (isMenuOpen) return "drop-shadow(0 0 24px rgba(229, 200, 75, 0.6))";
    if (isError) return "drop-shadow(0 0 14px rgba(214, 90, 85, 0.45))";
    if (isListening) return "drop-shadow(0 0 20px rgba(229, 200, 75, 0.55))";
    if (isProcessing) return "drop-shadow(0 0 16px rgba(14, 165, 233, 0.45))";
    if (isSpeaking) return `drop-shadow(0 0 22px ${accentColor || "#0ea5e9"}80)`;
    if (isWaitingConfirmation) return "drop-shadow(0 0 20px rgba(229, 168, 75, 0.55))";
    return "drop-shadow(0 0 10px rgba(52, 58, 52, 0.35))";
  };

  return (
    <div className="relative flex flex-col items-center justify-center select-none group">
      {/* Outer interactive trigger button */}
      <button
        ref={coreButtonRef}
        type="button"
        onClick={onCoreClick}
        disabled={!interactive}
        title={interactive ? (isMenuOpen ? "Close navigation menu (Esc)" : "AI Core — Open navigation menu") : "AI Core"}
        className={`relative w-48 h-48 sm:w-56 sm:h-56 rounded-full flex items-center justify-center p-focus-ring transition-transform duration-300 ${
          interactive ? "cursor-pointer hover:scale-[1.02] active:scale-[0.98]" : "cursor-default"
        } ${isMenuOpen ? "scale-[1.03]" : ""}`}
        style={{ filter: getCoreGlow() }}
        aria-label="AI Core"
        aria-expanded={isMenuOpen}
        aria-controls="radial-menu"
      >
        {/* Layer 1: Concentric SVG Mechanical Housing */}
        <svg
          className="absolute inset-0 w-full h-full pointer-events-none"
          viewBox="0 0 200 200"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          {/* Outer chamfered calibration ring */}
          <circle
            cx="100"
            cy="100"
            r="94"
            stroke={isMenuOpen ? "var(--p-signal)" : "var(--p-frame)"}
            strokeWidth={isMenuOpen ? "1.5" : "1"}
            strokeDasharray={isMenuOpen ? "8 4" : "4 6"}
            className={isProcessing || isMenuOpen ? "animate-spin-slow origin-center" : "opacity-60"}
          />


          {/* Precision Corner / Cardinal Tick Marks */}
          <path d="M 100 2 L 100 8" stroke="var(--p-signal)" strokeWidth="1.5" strokeLinecap="round" />
          <path d="M 100 192 L 100 198" stroke="var(--p-signal)" strokeWidth="1.5" strokeOpacity="0.5" strokeLinecap="round" />
          <path d="M 2 100 L 8 100" stroke="var(--p-frame)" strokeWidth="1.5" strokeLinecap="round" />
          <path d="M 192 100 L 198 100" stroke="var(--p-frame)" strokeWidth="1.5" strokeLinecap="round" />

          {/* Diagonal mechanical notches */}
          <path d="M 31 31 L 36 36" stroke="var(--p-frame-muted)" strokeWidth="1.5" />
          <path d="M 169 31 L 164 36" stroke="var(--p-frame-muted)" strokeWidth="1.5" />
          <path d="M 31 169 L 36 164" stroke="var(--p-frame-muted)" strokeWidth="1.5" />
          <path d="M 169 169 L 164 164" stroke="var(--p-frame-muted)" strokeWidth="1.5" />

          {/* Active Voice Orbiting Ring */}
          {isListening && (
            <circle
              cx="100"
              cy="100"
              r="84"
              stroke="var(--p-signal-bright)"
              strokeWidth="2"
              strokeDasharray="16 8 4 8"
              className="animate-spin-slow origin-center"
            />
          )}

          {isProcessing && (
            <>
              <circle
                cx="100"
                cy="100"
                r="84"
                stroke="var(--p-kairo)"
                strokeWidth="1.5"
                strokeDasharray="30 15 10 15"
                className="animate-spin-slow origin-center"
              />
              <circle
                cx="100"
                cy="100"
                r="74"
                stroke="var(--p-frame)"
                strokeWidth="1"
                strokeDasharray="8 8"
                className="animate-spin-reverse origin-center"
              />
            </>
          )}

          {isSpeaking && (
            <circle
              cx="100"
              cy="100"
              r="86"
              stroke={accentColor || "var(--p-signal)"}
              strokeWidth="2.5"
              strokeDasharray="12 4 8 4"
              className="animate-pulse origin-center"
            />
          )}

          {isWaitingConfirmation && (
            <circle
              cx="100"
              cy="100"
              r="86"
              stroke="var(--p-warning)"
              strokeWidth="2"
              strokeDasharray="10 6"
              className="animate-spin-slow origin-center"
            />
          )}

          {isError && (
            <circle
              cx="100"
              cy="100"
              r="86"
              stroke="var(--p-error)"
              strokeWidth="1.5"
              strokeDasharray="6 4"
              className="opacity-75"
            />
          )}

          {/* Inner Hexagonal Anchor Frame */}
          <polygon
            points="100,28 162,64 162,136 100,172 38,136 38,64"
            fill="var(--p-steel)"
            fillOpacity="0.45"
            stroke={isListening || isSpeaking ? "var(--p-signal)" : "var(--p-frame)"}
            strokeWidth="1"
            className="transition-colors duration-300"
          />

          {/* Secondary Concentric Guide */}
          <circle
            cx="100"
            cy="100"
            r="54"
            stroke="var(--p-frame-muted)"
            strokeWidth="1"
            strokeDasharray="2 4"
          />
        </svg>

        {/* Center: Companion Skin Avatar */}
        <div className="relative z-10 scale-125 transition-transform duration-300 group-hover:scale-130">
          <AgentAvatar
            skin={skin}
            skinName={skinName}
            voiceState={voiceState}
            isMorphing={isMorphing}
            connected={connected}
            size="lg"
          />
        </div>
      </button>

      {/* Subtle Technical Core Label */}
      <div className="mt-3 flex items-center space-x-1.5 pointer-events-none">
        <span
          className={`w-1.5 h-1.5 rounded-full ${
            !connected
              ? "bg-p-error"
              : isListening
              ? "bg-p-signal animate-ping"
              : isProcessing
              ? "bg-p-kairo animate-pulse"
              : isSpeaking
              ? "bg-emerald-400 animate-pulse"
              : "bg-p-text-muted"
          }`}
        />
        <span className="font-mono text-[10px] tracking-widest uppercase text-p-text-muted">
          CORE // {voiceState.toUpperCase()}
        </span>
      </div>
    </div>
  );
}
