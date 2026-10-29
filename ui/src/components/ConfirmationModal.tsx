import { AlertTriangle, Sparkles, Clock, CheckCircle2, XCircle } from "lucide-react";
import { ConfirmationData } from "../types";

interface ConfirmationModalProps {
  confirmation: ConfirmationData;
  countdown: number;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmationModal({
  confirmation,
  countdown,
  onConfirm,
  onCancel,
}: ConfirmationModalProps) {
  const isTier4 =
    confirmation.tier === 4 || confirmation.risk_level?.toUpperCase() === "CRITICAL";
  const paramEntries = Object.entries(confirmation.details || {}).filter(
    ([k]) => !["tier", "risk_level"].includes(k)
  );

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      className={`p-4 rounded-2xl border backdrop-blur-md shadow-2xl transition-all duration-300 animate-in fade-in zoom-in-95 ${
        isTier4
          ? "bg-rose-950/80 border-rose-500/50 shadow-rose-950/50 text-rose-100"
          : "bg-amber-950/80 border-amber-500/50 shadow-amber-950/40 text-amber-100"
      }`}
    >
      {/* Top Status & Timer Row */}
      <div className="flex items-center justify-between mb-2.5">
        <div className="flex items-center space-x-1.5">
          {isTier4 ? (
            <div className="flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/30 text-[10.5px] font-bold text-rose-300 uppercase tracking-wider">
              <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
              <span>Tier 4 Critical Action</span>
            </div>
          ) : (
            <div className="flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full bg-amber-500/20 border border-amber-500/30 text-[10.5px] font-bold text-amber-300 uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5 text-amber-400 shrink-0" />
              <span>Action Approval Required</span>
            </div>
          )}
        </div>

        {/* Auto-cancel 30s countdown pill */}
        <div
          className="flex items-center space-x-1 text-xs font-mono text-slate-300 bg-slate-900/80 px-2 py-0.5 rounded-md border border-white/10"
          title="Auto-cancels if no response is received within 30 seconds"
        >
          <Clock className="w-3.5 h-3.5 text-slate-400" />
          <span>{countdown}s</span>
        </div>
      </div>

      {/* Action Description */}
      <div className="mb-2.5">
        <div className="text-xs font-semibold text-slate-300 uppercase tracking-wide">
          {confirmation.action}
        </div>
        <div className="text-sm font-medium text-white mt-1 leading-snug">
          {confirmation.prompt || `Confirm action: ${confirmation.action}?`}
        </div>
      </div>

      {/* Formatted Parameters */}
      {paramEntries.length > 0 && (
        <div className="mb-3 p-2.5 rounded-xl bg-slate-900/80 border border-white/5 space-y-1">
          <div className="text-[10px] uppercase font-mono tracking-wider text-slate-400">
            Action Parameters
          </div>
          <div className="flex flex-wrap gap-1.5">
            {paramEntries.map(([key, val]) => (
              <div
                key={key}
                className="px-2 py-0.5 rounded bg-slate-800/80 border border-white/10 text-xs font-mono flex items-center space-x-1 max-w-full"
              >
                <span className="text-slate-400">{key}:</span>
                <span className="text-slate-200 font-medium truncate max-w-[280px]">
                  {typeof val === "object" ? JSON.stringify(val) : String(val)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Tier 4 Warning */}
      {isTier4 && (
        <div className="mb-3 px-3 py-1.5 rounded-lg bg-rose-500/20 border border-rose-500/40 text-rose-200 text-xs font-semibold flex items-center space-x-2 animate-pulse">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>This cannot be undone.</span>
        </div>
      )}

      {/* Voice Instruction */}
      <div className="text-[11px] text-slate-400 mb-3 italic">
        Say <strong className="text-white">&quot;Yes&quot;</strong> to confirm, or{" "}
        <strong className="text-white">&quot;No&quot;</strong> to cancel.
      </div>

      {/* Buttons */}
      <div className="flex items-center justify-end space-x-2.5 pt-2 border-t border-white/10">
        <button
          type="button"
          onClick={onCancel}
          className="flex items-center space-x-1.5 px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-300 border border-white/10 transition cursor-pointer"
        >
          <XCircle className="w-3.5 h-3.5 text-slate-400" />
          <span>Cancel (Esc)</span>
        </button>
        <button
          type="button"
          onClick={onConfirm}
          className={`flex items-center space-x-1.5 px-4 py-1.5 rounded-lg text-xs font-semibold shadow transition cursor-pointer ${
            isTier4
              ? "bg-rose-600 hover:bg-rose-500 text-white shadow-rose-600/30"
              : "bg-amber-500 hover:bg-amber-400 text-slate-950 shadow-amber-500/30"
          }`}
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>Confirm (↵)</span>
        </button>
      </div>

      {/* 30s Countdown Visual Progress Bar */}
      <div className="w-full bg-slate-900/80 h-1 rounded-full overflow-hidden mt-2.5">
        <div
          className={`h-full transition-all duration-1000 ease-linear rounded-full ${
            isTier4 ? "bg-rose-500" : "bg-amber-400"
          }`}
          style={{ width: `${(countdown / 30) * 100}%` }}
        />
      </div>
    </div>
  );
}
