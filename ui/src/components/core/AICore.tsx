import React, { useMemo } from "react";

interface AICoreProps {
  skin?: string;
  skinName?: string;
  voiceState: string;
  isMorphing?: boolean;
  connected: boolean;
  accentColor?: string | null;
  onCoreClick?: () => void;
  interactive?: boolean;
  isMenuOpen?: boolean;
  coreButtonRef?: React.Ref<HTMLButtonElement>;
  size?: "md" | "lg";
  showHousing?: boolean;
}

/**
 * AICore — The central visual and navigational anchor of Poiesis.
 * Features an octagonal mechanical frame with dynamic voice-state animations
 * and houses the reactive 4-state Voice Assistant Orb skin at its center.
 */
export function AICore({
  voiceState,
  onCoreClick,
  interactive = true,
  isMenuOpen = false,
  coreButtonRef,
  size = "lg",
  showHousing = true,
}: AICoreProps) {
  const isListening = voiceState === "listening";
  const isProcessing = voiceState === "processing";
  const isSpeaking = voiceState === "speaking";
  const isWaitingConfirmation = voiceState === "waiting_for_confirmation";

  // Initial astronomical chronometer offsets computed once on mount (0% JS CPU, pure GPU animation)
  const initialChronometer = useMemo(() => {
    const d = new Date();
    const s = d.getSeconds() + d.getMilliseconds() / 1000;
    const m = d.getMinutes() * 60 + s;
    const h = (Math.floor(d.getHours()) % 8) * 45;
    return {
      secondDelay: -s,
      minuteDelay: -m,
      hourDeg: h,
    };
  }, []);

  const sizeClasses = !showHousing
    ? "w-44 h-44 sm:w-52 sm:h-52 lg:w-56 lg:h-56"
    : size === "md"
    ? "w-48 h-48 sm:w-56 sm:h-56"
    : "w-72 h-72 sm:w-[460px] sm:h-[460px] lg:w-[520px] lg:h-[520px]";

  // Map application voiceState to orb.txt states: idle | listen | process | speak
  const orbState =
    voiceState === "listening"
      ? "listen"
      : voiceState === "processing"
      ? "process"
      : voiceState === "speaking"
      ? "speak"
      : "idle";

  // Resolve core ring styling based on voice state and menu state
  const getCoreGlow = () => {
    if (isMenuOpen) return "drop-shadow(0 0 28px rgba(229, 200, 75, 0.65))";
    if (isListening) return "drop-shadow(0 0 36px rgba(16, 185, 129, 0.7))";
    if (isProcessing) return "drop-shadow(0 0 32px rgba(139, 92, 246, 0.6))";
    if (isSpeaking) return `drop-shadow(0 0 40px rgba(245, 158, 11, 0.75))`;
    if (isWaitingConfirmation) return "drop-shadow(0 0 28px rgba(229, 168, 75, 0.6))";
    return "drop-shadow(0 0 30px rgba(6, 182, 212, 0.55))";
  };

  return (
    <div className="relative flex flex-col items-center justify-center select-none group">
      {/* Outer interactive trigger button (hover scale removed so only outer 2 circles react) */}
      <button
        ref={coreButtonRef}
        type="button"
        onClick={onCoreClick}
        disabled={!interactive}
        title={
          interactive
            ? isMenuOpen
              ? "Close navigation menu (Esc)"
              : !showHousing
              ? "Return to Core / Home"
              : "AI Core — Open navigation menu"
            : !showHousing
            ? "AI Companion Orb"
            : "AI Core"
        }
        className={`relative ${sizeClasses} rounded-full flex items-center justify-center p-focus-ring ${
          interactive ? "cursor-pointer" : "cursor-default"
        }`}
        style={{ filter: getCoreGlow() }}
        aria-label="AI Core"
        aria-expanded={isMenuOpen}
        aria-controls="radial-menu"
      >
        {/* Layer 1: Concentric SVG Mechanical Housing (Omitted when showHousing is false) */}
        {showHousing && (
          <svg
            className="absolute inset-0 w-full h-full pointer-events-none"
            viewBox="0 0 200 200"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            {/* Outermost calibration ring (Circle 1 - scales on open, sweeps continuously with seconds) */}
            <g
              style={{
                transform: isMenuOpen ? "scale(1.025)" : "scale(1)",
                transformOrigin: "100px 100px",
                transition: "transform 420ms cubic-bezier(0.16, 1, 0.3, 1)",
                transitionDelay: isMenuOpen ? "180ms" : "0ms",
              }}
            >
              <g
                style={{
                  animation: "spin 60s linear infinite",
                  animationDelay: `${initialChronometer.secondDelay}s`,
                  transformOrigin: "100px 100px",
                }}
              >
                <circle
                  cx="100"
                  cy="100"
                  r="94"
                  stroke="#00f0ff"
                  strokeWidth={isMenuOpen ? "2" : "1.6"}
                  strokeDasharray="14 6 3 6"
                  className="opacity-75 group-hover:opacity-100 transition-opacity duration-300"
                  style={{ filter: "drop-shadow(0 0 4px rgba(0, 240, 255, 0.6))" }}
                />
                {/* Chronometer Seconds Indicator Pip */}
                <circle
                  cx="100"
                  cy="6"
                  r="2.4"
                  fill="#00f0ff"
                  style={{ filter: "drop-shadow(0 0 5px #00f0ff)" }}
                />
              </g>
            </g>

            {/* Secondary concentric calibration ring (Circle 2 - scales up, sweeps with minutes) */}
            <g
              style={{
                transform: isMenuOpen ? "scale(1.06)" : "scale(1)",
                transformOrigin: "100px 100px",
                transition: "transform 420ms cubic-bezier(0.16, 1, 0.3, 1)",
                transitionDelay: isMenuOpen ? "120ms" : "50ms",
              }}
            >
              <g
                style={{
                  animation: "spin 3600s linear infinite",
                  animationDelay: `${initialChronometer.minuteDelay}s`,
                  transformOrigin: "100px 100px",
                }}
              >
                <circle
                  cx="100"
                  cy="100"
                  r="84"
                  stroke="#a855f7"
                  strokeWidth="1.5"
                  strokeDasharray="8 6"
                  className="opacity-70 group-hover:opacity-95 transition-opacity duration-300"
                  style={{ filter: "drop-shadow(0 0 4px rgba(168, 85, 247, 0.5))" }}
                />
                {/* Chronometer Minutes Indicator Pip */}
                <circle
                  cx="100"
                  cy="16"
                  r="2"
                  fill="#a855f7"
                  style={{ filter: "drop-shadow(0 0 4px #a855f7)" }}
                />
              </g>
            </g>

            {/* Active Voice Orbiting Rings (scales up second with moderate expansion) */}
            <g
              style={{
                transform: isMenuOpen ? "scale(1.10)" : "scale(1)",
                transformOrigin: "100px 100px",
                transition: "transform 420ms cubic-bezier(0.16, 1, 0.3, 1)",
                transitionDelay: isMenuOpen ? "60ms" : "100ms",
              }}
            >
              {isListening && (
                <circle
                  cx="100"
                  cy="100"
                  r="79"
                  stroke="#10b981"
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
                    r="79"
                    stroke="#8b5cf6"
                    strokeWidth="1.5"
                    strokeDasharray="30 15 10 15"
                    className="animate-spin-slow origin-center"
                  />
                  <circle
                    cx="100"
                    cy="100"
                    r="76"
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
                  r="79"
                  stroke="#f59e0b"
                  strokeWidth="2.5"
                  strokeDasharray="12 4 8 4"
                  className="animate-pulse origin-center"
                />
              )}

              {isWaitingConfirmation && (
                <circle
                  cx="100"
                  cy="100"
                  r="79"
                  stroke="var(--p-warning)"
                  strokeWidth="2"
                  strokeDasharray="10 6"
                  className="animate-spin-slow origin-center"
                />
              )}
            </g>

            {/* Octagon Aperture Layer: Scales up first, rotates 1 side (45deg) every hour */}
            <g
              style={{
                transform: isMenuOpen ? "scale(1.18)" : "scale(1)",
                transformOrigin: "100px 100px",
                transition: "transform 420ms cubic-bezier(0.16, 1, 0.3, 1)",
                transitionDelay: isMenuOpen ? "0ms" : "150ms",
              }}
            >
              <g
                style={{
                  transform: `rotate(${initialChronometer.hourDeg}deg)`,
                  transformOrigin: "100px 100px",
                  transition: "transform 800ms cubic-bezier(0.34, 1.56, 0.64, 1)",
                }}
              >
                {/* Inner Octagonal Anchor Frame (Thick Bold Lines, Gold Color, Transparent Fill to pass skin fades) */}
                <polygon
                  points="80,42 120,42 158,80 158,120 120,158 80,158 42,120 42,80"
                  fill="none"
                  stroke="#ffd700"
                  strokeWidth="3.5"
                  strokeLinejoin="round"
                  className="transition-colors duration-300"
                  style={{ filter: "drop-shadow(0 0 5px rgba(255, 215, 0, 0.45))" }}
                />

                {/* Octagonal Inner Track Guide */}
                <polygon
                  points="82,46 118,46 154,82 154,118 118,154 82,154 46,118 46,82"
                  fill="none"
                  stroke="#ffd700"
                  strokeWidth="1.2"
                  strokeDasharray="5 3"
                  opacity="0.7"
                  className="transition-colors duration-300"
                />

                {/* Secondary Concentric Guide */}
                <circle
                  cx="100"
                  cy="100"
                  r="38"
                  stroke="#00f0ff"
                  strokeWidth="1"
                  strokeDasharray="2 4"
                  opacity="0.5"
                />
              </g>
            </g>
          </svg>
        )}

        {/* Center: Voice Assistant Orb Skin (orb.txt) */}
        <div
          data-size={showHousing ? size : "chat"}
          className={`va-orb-container va-state--${orbState} relative z-10 transition-transform duration-300`}
        >
          <div className="va-orb">
            <div className="va-core" />
            <div className="va-glow" />
            <div className="va-glow-secondary" />
            <div className="va-rings" />
            <div className="va-rings va-rings--b" />
            <div className="va-wave va-wave--1" />
            <div className="va-wave va-wave--2" />
            <div className="va-wave va-wave--3" />
            <div className="va-mesh" />
            <div className="va-particles" />
          </div>

          <div className="va-center-icon">
            {/* 1. Idle state icon: concentric circles */}
            <div className="va-icon va-icon--idle" aria-hidden="true">
              <svg className="va-svg va-svg--idle" viewBox="0 0 48 48">
                <circle cx="24" cy="24" r="6" fill="currentColor" opacity="0.9" />
                <circle cx="24" cy="24" r="11" fill="none" stroke="currentColor" strokeWidth="2.5" opacity="0.5" />
                <circle cx="24" cy="24" r="16" fill="none" stroke="currentColor" strokeWidth="1.5" opacity="0.25" />
              </svg>
            </div>

            {/* 2. Listen state icon: microphone */}
            <div className="va-icon va-icon--listen" aria-hidden="true">
              <svg
                className="va-svg va-svg--mic"
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 1200 1200"
              >
                <path
                  fill="currentColor"
                  d="M567.626 0C537 2.389 506.974 8.271 477.905 17.065v160.913h-65.918V43.14c-29.282 14.495-57.049 32.007-82.251 52.808c-.133.11-.233.256-.366.366v657.275c.133.11.233.256.366.366C406.208 817.3 502.917 851.18 600 851.367c99.333-.036 195.305-35.544 270.264-97.412c.135-.11.234-.256.365-.366V96.313c-.133-.11-.232-.256-.365-.366c-25.031-20.735-52.406-37.949-81.078-52.222v134.253h-65.918V17.505C694.014 8.594 663.939 2.485 633.545 0v177.979h-65.918zM199.951 525.22v336.548c24.117 22.258 50.082 42.471 77.637 60.498c63.482 41.534 135.354 71.234 212.549 85.84v-38.817h219.727v38.817c77.195-14.604 149.066-44.306 212.549-85.84c27.555-18.027 53.52-38.24 77.637-60.498V525.22h-77.637v297.876c-87.98 71.849-200.15 114.99-322.412 114.99s-234.432-43.143-322.412-114.99V525.22zm509.912 482.885c-35.59 6.732-72.324 10.254-109.864 10.254s-74.274-3.521-109.863-10.254v109.496H360.131V1200h479.738v-82.396H709.863z"
                />
              </svg>
            </div>

            {/* 3. Process state icon: spinner */}
            <div className="va-icon va-icon--process" aria-hidden="true">
              <svg
                className="va-svg va-svg--spinner"
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
              >
                <path
                  fill="currentColor"
                  d="M21.939 5.27C21.211 4.183 20 2.941 18.784 2.137C16.258.407 13.332-.207 10.744.061c-2.699.291-5.01 1.308-6.91 3.004C2.074 4.637.912 6.559.4 8.392c-.518 1.833-.449 3.53-.264 4.808c.195 1.297.841 2.929.841 2.929c.132.313.315.44.41.493c.472.258 1.247.031 1.842-.637c.03-.041.046-.098.03-.146c-.166-.639-.226-1.12-.285-1.492c-.135-.736-.195-1.969-.105-3.109a9 9 0 0 1 .375-1.969c.406-1.367 1.262-2.794 2.6-3.98c1.441-1.277 3.289-2.066 5.046-2.27a9 9 0 0 1 3.199.203a9.6 9.6 0 0 1 2.975 1.348a8.9 8.9 0 0 1 2.374 2.363c.568.797 1.185 2.141 1.366 3.125c.256 1.12.256 2.307.074 3.463c-.225 1.158-.631 2.284-1.262 3.275c-.435.768-1.337 1.783-2.403 2.545a9.4 9.4 0 0 1-3.184 1.434a8.7 8.7 0 0 1-1.728.24c-.521.016-1.212 0-1.697-.082c-.721-.115-.871-.299-1.036-.549c0 0-.115-.18-.147-.662c.011-4.405.009-3.229.009-5.516c0-.646-.021-1.232-.015-1.764c.03-.873.104-1.473.728-2.123a2.43 2.43 0 0 1 1.777-.768c.211 0 .938.01 1.577.541c.685.572.8 1.354.827 1.563c.156 1.223-.652 2.134-.962 2.365a3.5 3.5 0 0 1-.962.51a4.1 4.1 0 0 1-1.531.182a.15.15 0 0 0-.158.119l-.165.856c-.161.65.2.888.41.972c.671.207 1.266.293 1.971.24a4.93 4.93 0 0 0 3.052-1.346a4.47 4.47 0 0 0 1.359-2.645a5.9 5.9 0 0 0-.556-3.35a5.37 5.37 0 0 0-2.81-2.583c-1.291-.508-2.318-.526-3.642-.188l-.015.005c-.86.296-1.596.661-2.362 1.452a5.4 5.4 0 0 0-1.217 1.953c-.26.752-.33 1.313-.342 2.185c-.016.646.015 1.246.015 1.808v3.701c0 1.184-.04 1.389 0 1.998c.022.404.078.861.255 1.352c.182.541.564 1.096.826 1.352c.367.391.834.705 1.293.9c1.051.467 2.478.541 3.635.496a12 12 0 0 0 2.291-.314a12.2 12.2 0 0 0 4.235-1.918c1.367-.963 2.555-2.277 3.211-3.393c.841-1.326 1.385-2.814 1.668-4.343c.255-1.532.243-3.103-.099-4.612c-.27-1.4-.991-2.936-1.823-4.176z"
                />
              </svg>
            </div>

            {/* 4. Speak state icon: speaker */}
            <div className="va-icon va-icon--speak" aria-hidden="true">
              <svg
                className="va-svg va-svg--speaker"
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
              >
                <path
                  fill="currentColor"
                  fillRule="evenodd"
                  d="M12 2.12a1 1 0 0 1 .812.362c.16.194.197.434.213.609c.016.182.016.415.016.68v16.5c0 .265 0 .498-.016.68c-.016.175-.053.415-.213.609a1 1 0 0 1-.812.362c-.252-.01-.455-.144-.595-.249a9 9 0 0 1-.516-.442l-3.23-2.9c-.185-.167-.223-.197-.26-.218a.5.5 0 0 0-.136-.052c-.041-.01-.09-.012-.339-.012h-1.61c-.821 0-1.47 0-1.99-.043c-.531-.043-.975-.134-1.38-.339a3.52 3.52 0 0 1-1.53-1.53c-.205-.403-.296-.847-.339-1.38c-.043-.52-.043-1.17-.043-1.99v-1.44c0-.82 0-1.47.043-1.99c.043-.53.134-.975.339-1.38a3.52 3.52 0 0 1 1.53-1.53c.403-.205.847-.296 1.38-.339c.521-.042 1.17-.042 1.99-.042h1.61c.249 0 .298-.003.339-.012a.5.5 0 0 0 .136-.053c.037-.02.075-.051.26-.218l3.23-2.9c.197-.177.37-.333.516-.443c.14-.105.343-.238.595-.249zm.005 1.05c-.106.08-.245.204-.464.401L8.3 6.481c-.14.127-.264.238-.41.32a1.5 1.5 0 0 1-.41.157a2.4 2.4 0 0 1-.518.036h-1.62c-.848 0-1.45 0-1.93.04c-.47.038-.767.111-1.01.232a2.5 2.5 0 0 0-1.09 1.09c-.122.24-.195.536-.233 1.01c-.04.475-.04 1.08-.04 1.93v1.4c0 .848 0 1.45.04 1.93c.038.47.112.767.233 1.01c.24.47.622.853 1.09 1.09c.239.122.536.195 1.01.233c.475.04 1.08.04 1.93.04h1.62c.189 0 .356 0 .519.036q.215.048.409.157c.146.081.269.194.41.32l3.24 2.91a8 8 0 0 0 .486.417l.002-.027a8 8 0 0 0 .013-.613v-16.4a8 8 0 0 0-.015-.64l-.022.016z"
                  clipRule="evenodd"
                />
                <path
                  fill="currentColor"
                  d="M17.8 2.62a.5.5 0 0 1 .682-.187c3.32 1.89 5.56 5.47 5.56 9.56c0 4.11-2.25 7.69-5.58 9.58a.501.501 0 0 1-.494-.87c3.03-1.72 5.08-4.97 5.08-8.71c0-3.72-2.03-6.97-5.05-8.69a.5.5 0 0 1-.187-.682z"
                />
                <path
                  fill="currentColor"
                  d="M16.5 5.91a.5.5 0 0 0-.494.87a6.004 6.004 0 0 1 0 10.44a.5.5 0 0 0 .494.87A6.99 6.99 0 0 0 20.05 12c0-2.61-1.43-4.89-3.55-6.09"
                />
              </svg>
            </div>
          </div>
        </div>
      </button>
    </div>
  );
}
