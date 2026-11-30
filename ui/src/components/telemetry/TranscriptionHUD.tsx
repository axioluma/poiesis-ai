import { ChatExchange } from "../../types";

interface TranscriptionHUDProps {
  className?: string;
  voiceState: string;
  lastExchange?: ChatExchange | null;
  activeSkinLabel?: string;
}

export function TranscriptionHUD({
  className = "",
  voiceState,
  lastExchange,
  activeSkinLabel = "KAIRO",
}: TranscriptionHUDProps) {
  const isProcessing = voiceState === "processing";
  const isSpeaking = voiceState === "speaking";

  return (
    <aside
      aria-label="Live Voice Transcription HUD"
      className={`relative z-20 select-none ${className}`}
    >
      {/* Outer Cyberpunk Card 03 Silhouette Container (No Back Glow) */}
      <div className="relative w-[314px] sm:w-[324px] h-[240px]">
        {/* SVG Vector Background Frame: Card 03 (Dual-Tab Mechanical Frame & Solid Gold Module) */}
        <svg
          viewBox="0 0 324 240"
          className="absolute inset-0 w-full h-full pointer-events-none overflow-visible"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="card03BgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#0b0e14" stopOpacity="0.96" />
              <stop offset="100%" stopColor="#05070a" stopOpacity="0.98" />
            </linearGradient>
            <linearGradient id="card03BorderGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ffd700" />
              <stop offset="50%" stopColor="#ffea75" />
              <stop offset="100%" stopColor="#d4af37" />
            </linearGradient>
          </defs>

          {/* 1. Main Outer Hull */}
          <path
            d="M 36 14
               H 268
               V 26
               H 284
               L 302 44
               V 136
               L 314 148
               V 208
               L 294 228
               H 36
               L 16 208
               V 34
               Z"
            fill="url(#card03BgGrad)"
            stroke="url(#card03BorderGrad)"
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          {/* 2. Upper-Left Mechanical Slider Rail Bracket */}
          <rect x="13" y="44" width="5" height="54" rx="2" fill="#ffd700" />
          <line x1="8" y1="36" x2="8" y2="106" stroke="#ffd700" strokeWidth="1" strokeDasharray="3 3" opacity="0.6" />

          {/* 3. Stepped Top-Right Notch Tech Markings */}
          <circle cx="284" cy="26" r="1.5" fill="#ffd700" />
          <line x1="250" y1="14" x2="268" y2="14" stroke="#ffd700" strokeWidth="3" />

          {/* 4. Bottom-Right Solid Gold Interlocking Corner Module */}
          <polygon
            points="278,228 294,228 314,208 314,194 298,194 278,214"
            fill="url(#card03BorderGrad)"
            stroke="#121316"
            strokeWidth="1.2"
          />
        </svg>

        {/* Interior Transcription Content (Centered alignment inside Card 03 usable area) */}
        <div className="absolute left-[26px] right-[20px] top-[18px] bottom-[16px] flex flex-col space-y-2 z-10 overflow-hidden">
          {/* Header (Centered, No Tag, No Dot) */}
          <div className="flex items-center justify-center border-b border-white/10 pb-1.5 shrink-0 text-center">
            <span className="font-display text-xs font-normal tracking-[0.2em] text-[#e5e7e0]">
              TRANSCRIPTION
            </span>
          </div>

          {/* Transcript Content Feed */}
          <div className="space-y-2 max-h-[160px] overflow-y-auto pr-1">
            {lastExchange ? (
              <>
                {/* User Input (STT) */}
                <div className="p-2 rounded bg-white/5 border border-white/10 flex flex-col items-center justify-center text-center space-y-0.5">
                  <div className="flex items-center justify-center space-x-2 font-mono text-[8.5px] text-[#ffd700] tracking-wider font-bold">
                    <span>USER // SPEECH INPUT</span>
                    <span className="text-p-text-muted">
                      ({new Date(lastExchange.createdAt).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                        second: "2-digit",
                      })})
                    </span>
                  </div>
                  <p className="font-ui text-xs text-white leading-relaxed font-medium">
                    "{lastExchange.query}"
                  </p>
                </div>

                {/* Assistant Output (TTS / LLM) */}
                {lastExchange.reply ? (
                  <div className="p-2 rounded bg-[#00f0ff]/5 border border-[#00f0ff]/20 flex flex-col items-center justify-center text-center space-y-0.5">
                    <div className="flex items-center justify-center space-x-2 font-mono text-[8.5px] text-[#00f0ff] tracking-wider font-bold">
                      <span>{activeSkinLabel.toUpperCase()} // SYNTHESIS OUT</span>
                      <span className="text-emerald-400 text-[7.5px] uppercase">
                        [{isSpeaking ? "STREAMING" : "COMPLETE"}]
                      </span>
                    </div>
                    <p className="font-ui text-xs text-slate-200 leading-relaxed">
                      {lastExchange.reply}
                    </p>
                  </div>
                ) : isProcessing ? (
                  <div className="p-2 rounded bg-purple-500/10 border border-purple-500/30 font-mono text-[9.5px] text-purple-300 flex items-center justify-center space-x-2 text-center">
                    <span className="w-1.5 h-1.5 rounded-full bg-purple-400 animate-pulse" />
                    <span>SYNTHESIZING NEURAL RESPONSE...</span>
                  </div>
                ) : null}
              </>
            ) : (
              /* Idle Empty State */
              <div className="py-4 flex flex-col items-center justify-center text-center space-y-1">
                <span className="font-mono text-[9.5px] text-[#ffd700] font-bold tracking-widest uppercase">
                  AUDIO BUFFER // READY
                </span>
                <p className="font-mono text-[8.5px] text-p-text-muted max-w-[230px] leading-relaxed">
                  Hold Spacebar or speak to interact. STT and vocal responses stream here in real time.
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}
