import { Maximize2 } from "lucide-react";
import { AgentAvatar } from "./AgentAvatar";
import { StatusState } from "../types";

interface CapsuleWidgetProps {
  status: StatusState;
  skinKey: string;
  isMorphing: boolean;
  connected: boolean;
  isPttRecording: boolean;
  onToggleMode: () => void;
  onExpandToFull: () => void;
  onDragMouseDown: (e: React.MouseEvent) => void;
}

export function CapsuleWidget({
  status,
  skinKey,
  isMorphing,
  connected,
  isPttRecording,
  onToggleMode,
  onExpandToFull,
  onDragMouseDown,
}: CapsuleWidgetProps) {
  const isKooki = status.agent === "organizer" || status.skin === "kooki";

  return (
    <div className="w-full h-full flex items-center justify-center p-1.5 select-none bg-transparent">
      <div
        data-tauri-drag-region
        onMouseDown={onDragMouseDown}
        className={`w-full max-w-[298px] h-[54px] px-3 py-1.5 rounded-full glass-capsule flex items-center justify-between cursor-move shadow-2xl transition-all duration-300 hover:scale-[1.02] border ${
          isPttRecording
            ? "border-emerald-400 ring-2 ring-emerald-400/40 bg-emerald-950/40"
            : "border-white/10"
        }`}
      >
        {/* Agent Avatar with Reactive Aura & Morph */}
        <div
          onClick={onToggleMode}
          title="Click to toggle Specialist Mode (Kairo <-> Kooki)"
          className="flex items-center space-x-2.5 cursor-pointer group"
        >
          <AgentAvatar
            skin={skinKey}
            skinName={status.skin_name}
            voiceState={status.voice_state}
            isMorphing={isMorphing}
            connected={connected}
            size="sm"
          />

          {/* Label & Active State */}
          <div className="flex flex-col">
            <div className="flex items-center space-x-1.5">
              <span className="font-semibold text-xs tracking-wide text-white group-hover:text-[var(--hud-text-accent)] transition truncate max-w-[85px]">
                {status.skin_name}
              </span>
              <span
                className={`text-[8.5px] uppercase font-mono px-1 py-0.2 rounded font-medium border ${
                  isKooki
                    ? "bg-purple-900/50 border-purple-500/40 text-purple-200"
                    : "bg-sky-900/50 border-sky-500/40 text-sky-200"
                }`}
              >
                {status.agent}
              </span>
            </div>
            <span className="text-[9.5px] text-slate-400 capitalize">
              {isPttRecording ? "Listening (PTT)..." : status.voice_state.replace(/_/g, " ")}
            </span>
          </div>
        </div>

        {/* Dynamic Waveform Visualizer & Expand Action */}
        <div className="flex items-center space-x-2">
          {/* Visualizer based on voice state */}
          {status.voice_state === "listening" || isPttRecording ? (
            <div className="flex items-center space-x-0.5 px-1">
              <span className="w-1 h-3 rounded-full bg-emerald-400 animate-eq-1" />
              <span className="w-1 h-5 rounded-full bg-emerald-400 animate-eq-2" />
              <span className="w-1 h-4 rounded-full bg-emerald-400 animate-eq-3" />
              <span className="w-1 h-2.5 rounded-full bg-emerald-400 animate-eq-4" />
            </div>
          ) : status.voice_state === "processing" ? (
            <div className="w-4 h-4 rounded-full border-2 border-sky-400 border-t-transparent animate-orbital mx-1" />
          ) : status.voice_state === "speaking" ? (
            <div className="flex items-center space-x-0.5 px-1">
              <span className="w-1 h-2 rounded-full hud-text-accent bg-current animate-eq-1" />
              <span className="w-1 h-5 rounded-full hud-text-accent bg-current animate-eq-2" />
              <span className="w-1 h-4 rounded-full hud-text-accent bg-current animate-eq-3" />
              <span className="w-1 h-2.5 rounded-full hud-text-accent bg-current animate-eq-4" />
            </div>
          ) : status.voice_state === "waiting_for_confirmation" ? (
            <div className="flex items-center space-x-1 px-1">
              <span className="w-1.5 h-3.5 rounded-full bg-amber-400 animate-amber-beacon" />
              <span className="w-1.5 h-4.5 rounded-full bg-amber-400 animate-amber-beacon" />
            </div>
          ) : (
            <div className="flex items-center space-x-0.5 px-1 opacity-50 animate-breathing">
              <span className="w-1 h-2 rounded-full bg-slate-400" />
              <span className="w-1 h-3 rounded-full bg-slate-400" />
              <span className="w-1 h-2 rounded-full bg-slate-400" />
            </div>
          )}

          {/* Expand to Full Application Window */}
          <button
            type="button"
            onClick={onExpandToFull}
            title="Open Full Application (1024×700)"
            className="p-1.5 rounded-full bg-white/5 hover:bg-white/15 text-slate-300 hover:text-white transition cursor-pointer"
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
