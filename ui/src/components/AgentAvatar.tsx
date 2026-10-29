// Helper for Avatar halo / aura across all 5 voice states (TASK-043)
export const getAvatarAura = (state: string) => {
  switch (state) {
    case "listening":
      return "ring-2 ring-emerald-400 ring-offset-2 ring-offset-slate-900 border-emerald-400 shadow-lg shadow-emerald-500/40";
    case "processing":
      return "ring-2 ring-sky-400/80 ring-offset-2 ring-offset-slate-900 border-sky-400 shadow-md shadow-sky-500/20";
    case "speaking":
      return "ring-2 ring-[var(--hud-border-accent)] ring-offset-2 ring-offset-slate-900 shadow-lg shadow-[var(--hud-accent-glow)] border-[var(--hud-accent)]";
    case "waiting_for_confirmation":
      return "ring-2 ring-amber-400 ring-offset-2 ring-offset-slate-900 animate-amber-beacon border-amber-400 shadow-lg shadow-amber-500/40";
    default: // idle
      return "border-[var(--hud-avatar-border)]";
  }
};

// High-Fidelity Vector Avatar Component with Morphing Transitions (TASK-044)
export function AgentAvatar({
  skin,
  skinName,
  voiceState,
  isMorphing,
  connected,
  size = "md",
}: {
  skin: string;
  skinName: string;
  voiceState: string;
  isMorphing: boolean;
  connected: boolean;
  size?: "sm" | "md" | "lg";
}) {
  const isKooki = skin === "kooki";
  const sizeClasses =
    size === "sm"
      ? "w-8 h-8 text-xs"
      : size === "lg"
      ? "w-11 h-11 text-base"
      : "w-9 h-9 text-sm";

  return (
    <div
      className={`rounded-full flex items-center justify-center font-bold hud-avatar shadow-md relative transition-all duration-300 ${sizeClasses} ${
        isMorphing ? "animate-skin-morph" : ""
      } ${getAvatarAura(voiceState)}`}
    >
      {/* Background radial gradient based on active agent */}
      <div
        className={`absolute inset-0 rounded-full opacity-85 transition-all duration-500 ${
          isKooki
            ? "bg-gradient-to-tr from-purple-700 via-indigo-600 to-purple-400 shadow-inner"
            : "bg-gradient-to-tr from-sky-700 via-blue-600 to-cyan-400 shadow-inner"
        }`}
      />

      {/* High-tech stylized orbital markings */}
      <svg
        className="absolute inset-0 w-full h-full pointer-events-none p-0.5"
        viewBox="0 0 36 36"
      >
        {isKooki ? (
          // Kooki celestial planetary orbit ring & sparkles
          <>
            <circle
              cx="18"
              cy="18"
              r="15"
              fill="none"
              stroke="rgba(243, 232, 255, 0.45)"
              strokeWidth="1"
              strokeDasharray="4 2"
              className="animate-orbital"
            />
            <circle cx="18" cy="3" r="1.5" fill="#f3e8ff" />
            <polygon
              points="28,10 29.5,12 31.5,13.5 29.5,15 28,17 26.5,15 24.5,13.5 26.5,12"
              fill="#e9d5ff"
              opacity="0.8"
            />
          </>
        ) : (
          // Kairo cybernetic executive shield matrix
          <>
            <circle
              cx="18"
              cy="18"
              r="15"
              fill="none"
              stroke="rgba(224, 242, 254, 0.45)"
              strokeWidth="1"
              strokeDasharray="6 3"
            />
            <polygon points="18,4 22,9 18,14 14,9" fill="#e0f2fe" opacity="0.85" />
            <line
              x1="5"
              y1="18"
              x2="9"
              y2="18"
              stroke="#38bdf8"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
            <line
              x1="27"
              y1="18"
              x2="31"
              y2="18"
              stroke="#38bdf8"
              strokeWidth="1.5"
              strokeLinecap="round"
            />
          </>
        )}
      </svg>

      {/* Monogram / Initial */}
      <span className="relative z-10 text-white font-extrabold tracking-normal leading-none drop-shadow-md select-none">
        {skinName.charAt(0)}
      </span>

      {/* Live Connection Status Badge */}
      <span
        className={`absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full border-2 border-slate-900 ${
          connected ? "bg-emerald-400" : "bg-rose-500"
        }`}
      />

      {/* Dynamic Sonar / Thinking Halo */}
      {voiceState === "listening" && (
        <div className="absolute inset-0 rounded-full border-2 border-emerald-400 animate-sonar pointer-events-none" />
      )}
      {voiceState === "processing" && (
        <div className="absolute inset-0 rounded-full border-2 border-sky-400 border-t-transparent animate-orbital pointer-events-none" />
      )}
    </div>
  );
}
