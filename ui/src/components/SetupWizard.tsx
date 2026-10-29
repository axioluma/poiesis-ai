import { useState } from "react";
import {
  Sparkles,
  X,
  ChevronLeft,
  ChevronRight,
  Sliders,
  Cpu,
  Zap,
  CheckCircle2,
  Check,
  AlertTriangle,
  RefreshCw,
  Key,
} from "lucide-react";
import { SetupStatusResponse, AudioDevicesResponse } from "../types";

interface SetupWizardProps {
  isOpen: boolean;
  setupStatus: SetupStatusResponse | null;
  audioDevices: AudioDevicesResponse | null;
  selectedInputDev: number | null;
  selectedOutputDev: number | null;
  setSelectedInputDev: (id: number | null) => void;
  setSelectedOutputDev: (id: number | null) => void;
  onSaveDevices: () => Promise<void>;
  onFinishWizard: () => Promise<void>;
  onClose: () => void;
  onSaveLlmConfig: (provider: "local" | "cloudflare" | "openrouter") => Promise<void>;
  localLlmModel: string;
  setLocalLlmModel: (m: string) => void;
  cfAccountId: string;
  setCfAccountId: (s: string) => void;
  cfApiToken: string;
  setCfApiToken: (s: string) => void;
  openrouterApiKey: string;
  setOpenrouterApiKey: (s: string) => void;
}

export function SetupWizard({
  isOpen,
  setupStatus,
  audioDevices,
  selectedInputDev,
  selectedOutputDev,
  setSelectedInputDev,
  setSelectedOutputDev,
  onSaveDevices,
  onFinishWizard,
  onClose,
  onSaveLlmConfig,
  localLlmModel,
  setLocalLlmModel,
  cfAccountId,
  setCfAccountId,
  cfApiToken,
  setCfApiToken,
  openrouterApiKey,
  setOpenrouterApiKey,
}: SetupWizardProps) {
  const [wizardStep, setWizardStep] = useState(1);
  const [llmMode, setLlmMode] = useState<"local" | "api">("local");
  const [cloudProvider, setCloudProvider] = useState<"openrouter" | "cloudflare">("openrouter");

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-md flex items-center justify-center p-3 animate-in fade-in select-none">
      <div className="w-full max-w-[420px] bg-slate-900/95 border border-white/15 rounded-2xl shadow-2xl overflow-hidden flex flex-col">
        {/* Wizard Header with Steps */}
        <div className="px-4 py-3 bg-black/40 border-b border-white/10 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-4 h-4 text-amber-300 animate-pulse" />
            <span className="font-semibold text-xs tracking-wide text-white">Poiesis Setup Wizard</span>
          </div>
          <div className="flex items-center space-x-1.5">
            {[1, 2, 3, 4, 5].map((step) => (
              <span
                key={step}
                className={`w-2 h-2 rounded-full transition-all ${
                  wizardStep === step
                    ? "bg-sky-400 w-4"
                    : wizardStep > step
                    ? "bg-emerald-400"
                    : "bg-slate-700"
                }`}
              />
            ))}
            <button
              type="button"
              onClick={onClose}
              title="Close Setup Wizard"
              className="ml-2 text-slate-500 hover:text-white p-1 rounded transition cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Step Contents */}
        <div className="p-4 space-y-3.5">
          {/* Step 1: Welcome */}
          {wizardStep === 1 && (
            <div className="space-y-3 text-center py-4">
              <div className="w-12 h-12 rounded-full bg-sky-500/20 text-sky-400 border border-sky-500/30 flex items-center justify-center mx-auto mb-1">
                <Sparkles className="w-6 h-6 text-sky-400" />
              </div>
              <h3 className="font-bold text-base text-white">Welcome to Poiesis</h3>
              <p className="text-xs text-slate-400 leading-relaxed max-w-[290px] mx-auto">
                Your low-latency voice AI companion. Let&apos;s calibrate your audio devices and language model in just a few quick steps.
              </p>
            </div>
          )}

          {/* Step 2: Audio Hardware Calibration */}
          {wizardStep === 2 && (
            <div className="space-y-3">
              <div className="flex items-center space-x-2 text-white text-xs font-semibold">
                <Sliders className="w-4 h-4 text-sky-400" />
                <span>Calibrate Audio Hardware</span>
              </div>
              <p className="text-[11px] text-slate-400">
                Select your preferred physical microphone and speakers for sub-second voice turnaround.
              </p>

              <div className="space-y-2">
                <div className="space-y-1">
                  <label className="text-[10px] uppercase font-mono text-slate-400">Microphone Input</label>
                  <select
                    value={selectedInputDev ?? ""}
                    onChange={(e) => setSelectedInputDev(e.target.value === "" ? null : Number(e.target.value))}
                    className="w-full bg-slate-950 border border-white/10 rounded-lg p-2 text-xs text-white focus:outline-none focus:border-sky-400"
                  >
                    {audioDevices?.input_devices.map((dev) => (
                      <option key={dev.index} value={dev.index}>
                        {dev.name} {dev.is_default ? "(Default)" : ""}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-[10px] uppercase font-mono text-slate-400">Speaker Output</label>
                  <select
                    value={selectedOutputDev ?? ""}
                    onChange={(e) => setSelectedOutputDev(e.target.value === "" ? null : Number(e.target.value))}
                    className="w-full bg-slate-950 border border-white/10 rounded-lg p-2 text-xs text-white focus:outline-none focus:border-sky-400"
                  >
                    {audioDevices?.output_devices.map((dev) => (
                      <option key={dev.index} value={dev.index}>
                        {dev.name} {dev.is_default ? "(Default)" : ""}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="p-2 rounded-lg bg-slate-950/60 border border-white/10 text-[10px] text-slate-400 flex items-center space-x-1.5">
                <CheckCircle2 className="w-3.5 h-3.5 text-sky-400 shrink-0" />
                <span>Your system default microphone and speakers are pre-selected automatically.</span>
              </div>
            </div>
          )}

          {/* Step 3: Neural Stack & LLM Engine Selection */}
          {wizardStep === 3 && (
            <div className="space-y-2.5">
              <div className="flex items-center space-x-2 text-white text-xs font-semibold">
                <Cpu className="w-4 h-4 text-sky-400" />
                <span>LLM Engine & Neural Stack</span>
              </div>
              <p className="text-[11px] text-slate-400">
                Choose your reasoning model backend (100% local or cloud API key):
              </p>

              {/* Local vs API Key Picker */}
              <div className="grid grid-cols-2 gap-2 p-1 bg-slate-950/80 rounded-xl border border-white/10">
                <button
                  type="button"
                  onClick={() => {
                    setLlmMode("local");
                    onSaveLlmConfig("local");
                  }}
                  className={`py-1.5 px-2 rounded-lg text-xs font-medium transition cursor-pointer flex items-center justify-center space-x-1.5 ${
                    llmMode === "local"
                      ? "bg-sky-600 text-white shadow"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  <Cpu className="w-3.5 h-3.5" />
                  <span>Local (Ollama)</span>
                </button>
                <button
                  type="button"
                  onClick={() => setLlmMode("api")}
                  className={`py-1.5 px-2 rounded-lg text-xs font-medium transition cursor-pointer flex items-center justify-center space-x-1.5 ${
                    llmMode === "api"
                      ? "bg-purple-600 text-white shadow"
                      : "text-slate-400 hover:text-white"
                  }`}
                >
                  <Key className="w-3.5 h-3.5" />
                  <span>API Key (Cloud)</span>
                </button>
              </div>

              {llmMode === "local" ? (
                <div className="p-2.5 rounded-xl bg-slate-950/70 border border-white/5 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <div className="flex flex-col">
                      <span className="font-semibold text-white">Local LLM (Ollama)</span>
                      <span className="text-[10px] text-slate-400">
                        {setupStatus?.local_llm_available
                          ? `Model: ${setupStatus.local_llm_model || "qwen2.5:1.5b"}`
                          : !setupStatus
                          ? "Connecting to local backend..."
                          : "Offline — run 'ollama run qwen2.5:1.5b'"}
                      </span>
                    </div>
                    <div
                      className={`flex items-center space-x-1 font-mono text-[10px] ${
                        setupStatus?.local_llm_available
                          ? "text-emerald-400"
                          : !setupStatus
                          ? "text-slate-400"
                          : "text-amber-400"
                      }`}
                    >
                      {setupStatus?.local_llm_available ? (
                        <>
                          <Check className="w-3 h-3" />
                          <span>Ready</span>
                        </>
                      ) : !setupStatus ? (
                        <>
                          <RefreshCw className="w-3 h-3 animate-spin text-sky-400" />
                          <span>Checking...</span>
                        </>
                      ) : (
                        <>
                          <AlertTriangle className="w-3 h-3" />
                          <span>Offline</span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="space-y-1">
                    <label className="text-[9.5px] uppercase font-mono text-slate-400">Model Name</label>
                    <input
                      type="text"
                      value={localLlmModel}
                      onChange={(e) => setLocalLlmModel(e.target.value)}
                      placeholder="qwen2.5:1.5b"
                      className="w-full bg-slate-900 border border-white/10 rounded-lg p-1.5 text-xs text-white focus:outline-none focus:border-sky-400 font-mono"
                    />
                  </div>
                </div>
              ) : (
                <div className="p-2.5 rounded-xl bg-slate-950/70 border border-white/5 space-y-2 text-xs">
                  <div className="grid grid-cols-2 gap-1 p-0.5 bg-slate-900 rounded-lg text-[10px]">
                    <button
                      type="button"
                      onClick={() => setCloudProvider("openrouter")}
                      className={`py-1 rounded font-medium transition cursor-pointer ${
                        cloudProvider === "openrouter" ? "bg-purple-600 text-white shadow" : "text-slate-400"
                      }`}
                    >
                      OpenRouter
                    </button>
                    <button
                      type="button"
                      onClick={() => setCloudProvider("cloudflare")}
                      className={`py-1 rounded font-medium transition cursor-pointer ${
                        cloudProvider === "cloudflare" ? "bg-purple-600 text-white shadow" : "text-slate-400"
                      }`}
                    >
                      Cloudflare AI
                    </button>
                  </div>

                  {cloudProvider === "openrouter" ? (
                    <div className="space-y-1.5">
                      <input
                        type="password"
                        value={openrouterApiKey}
                        onChange={(e) => setOpenrouterApiKey(e.target.value)}
                        placeholder="OpenRouter API Key (sk-or-v1-...)"
                        className="w-full bg-slate-900 border border-white/10 rounded-lg p-1.5 text-[11px] text-white focus:outline-none focus:border-purple-400 font-mono"
                      />
                      <button
                        type="button"
                        onClick={() => onSaveLlmConfig("openrouter")}
                        className="w-full py-1 rounded bg-purple-600 hover:bg-purple-500 text-white font-medium text-[11px] transition cursor-pointer"
                      >
                        Save OpenRouter Key
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      <input
                        type="text"
                        value={cfAccountId}
                        onChange={(e) => setCfAccountId(e.target.value)}
                        placeholder="Cloudflare Account ID"
                        className="w-full bg-slate-900 border border-white/10 rounded-lg p-1.5 text-[11px] text-white focus:outline-none focus:border-purple-400 font-mono"
                      />
                      <input
                        type="password"
                        value={cfApiToken}
                        onChange={(e) => setCfApiToken(e.target.value)}
                        placeholder="Cloudflare API Token"
                        className="w-full bg-slate-900 border border-white/10 rounded-lg p-1.5 text-[11px] text-white focus:outline-none focus:border-purple-400 font-mono"
                      />
                      <button
                        type="button"
                        onClick={() => onSaveLlmConfig("cloudflare")}
                        className="w-full py-1 rounded bg-purple-600 hover:bg-purple-500 text-white font-medium text-[11px] transition cursor-pointer"
                      >
                        Save Cloudflare Key
                      </button>
                    </div>
                  )}
                </div>
              )}

              {/* Verified Models Readiness */}
              <div className="space-y-1.5 pt-1 border-t border-white/5">
                <div className="p-2 rounded-lg bg-slate-950/70 border border-white/5 flex items-center justify-between text-xs">
                  <div className="flex flex-col">
                    <span className="font-semibold text-white">Laya Classifier</span>
                    <span className="text-[10px] text-slate-400">Intent routing & multi-agent dispatch</span>
                  </div>
                  <div className="flex items-center space-x-1 text-emerald-400 font-mono text-[10px]">
                    <Check className="w-3 h-3" />
                    <span>{setupStatus?.models?.laya ? "808 MB Ready" : "Available"}</span>
                  </div>
                </div>

                <div className="p-2 rounded-lg bg-slate-950/70 border border-white/5 flex items-center justify-between text-xs">
                  <div className="flex flex-col">
                    <span className="font-semibold text-white">Moonshine v2 STT</span>
                    <span className="text-[10px] text-slate-400">Streaming speech-to-text</span>
                  </div>
                  <div className="flex items-center space-x-1 text-emerald-400 font-mono text-[10px]">
                    <Check className="w-3 h-3" />
                    <span>{setupStatus?.models?.moonshine ? "345 MB Ready" : "Available"}</span>
                  </div>
                </div>

                <div className="p-2 rounded-lg bg-slate-950/70 border border-white/5 flex items-center justify-between text-xs">
                  <div className="flex flex-col">
                    <span className="font-semibold text-white">Kokoro Neural TTS</span>
                    <span className="text-[10px] text-slate-400">Low-latency human-like speech</span>
                  </div>
                  <div className="flex items-center space-x-1 text-emerald-400 font-mono text-[10px]">
                    <Check className="w-3 h-3" />
                    <span>{setupStatus?.models?.kokoro ? "338 MB Ready" : "Available"}</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Step 4: Hotkeys & Push-to-Talk */}
          {wizardStep === 4 && (
            <div className="space-y-3">
              <div className="flex items-center space-x-2 text-white text-xs font-semibold">
                <Zap className="w-4 h-4 text-amber-400" />
                <span>Controls & Shortcuts</span>
              </div>

              <div className="p-3 rounded-xl bg-slate-950/70 border border-white/5 flex items-center space-x-3">
                <kbd className="px-2.5 py-1.5 rounded-lg bg-slate-800 text-sky-300 font-mono text-xs border border-white/10 shadow">
                  Spacebar
                </kbd>
                <div className="flex flex-col text-xs">
                  <span className="font-medium text-white">Hold to Talk (PTT)</span>
                  <span className="text-[10px] text-slate-400">Hold spacebar anywhere in HUD or widget to speak. Release to send.</span>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate-950/70 border border-white/5 flex items-center space-x-3">
                <div className="p-2 rounded-lg bg-purple-900/40 text-purple-300 border border-purple-500/30">
                  <RefreshCw className="w-4 h-4" />
                </div>
                <div className="flex flex-col text-xs">
                  <span className="font-medium text-white">Click Avatar to Switch</span>
                  <span className="text-[10px] text-slate-400">Instant toggle between Kairo (Executive) and Kooki (Organizer).</span>
                </div>
              </div>
            </div>
          )}

          {/* Step 5: Ready & Launch */}
          {wizardStep === 5 && (
            <div className="space-y-3 text-center py-2">
              <div className="w-12 h-12 rounded-full bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 flex items-center justify-center mx-auto">
                <CheckCircle2 className="w-7 h-7" />
              </div>
              <h3 className="font-bold text-base text-white">You&apos;re All Set!</h3>
              <p className="text-xs text-slate-400 leading-relaxed max-w-[280px] mx-auto">
                Poiesis is configured and ready. You can switch between Full App and Capsule mode anytime.
              </p>
            </div>
          )}
        </div>

        {/* Wizard Navigation Footer */}
        <div className="px-4 py-3 bg-black/40 border-t border-white/10 flex items-center justify-between">
          {wizardStep > 1 ? (
            <button
              type="button"
              onClick={() => setWizardStep((s) => s - 1)}
              className="px-3 py-1.5 rounded-lg text-xs text-slate-400 hover:text-white hover:bg-white/5 transition flex items-center space-x-1 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>Back</span>
            </button>
          ) : (
            <div />
          )}

          {wizardStep < 5 ? (
            <button
              type="button"
              onClick={() => {
                if (wizardStep === 2) {
                  onSaveDevices();
                }
                setWizardStep((s) => s + 1);
              }}
              className="px-4 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white font-medium text-xs shadow transition flex items-center space-x-1 cursor-pointer"
            >
              <span>Next</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onFinishWizard}
              className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs shadow-lg transition flex items-center space-x-1 cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Launch Poiesis</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
