import React, { useState } from "react";
import {
  Sliders,
  Cpu,
  Mic,
  Volume2,
  Check,
  RefreshCw,
  Sparkles,
  Key,
  ShieldCheck,
  ChevronLeft,
  Layers,
} from "lucide-react";
import {
  AudioDevicesResponse,
  ModelsStatusResponse,
  StatusState,
} from "../../types";

interface SettingsViewProps {
  status: StatusState;
  audioDevices: AudioDevicesResponse | null;
  selectedInputDev: number | null;
  selectedOutputDev: number | null;
  setSelectedInputDev: (val: number | null) => void;
  setSelectedOutputDev: (val: number | null) => void;
  onSaveDevices: (e?: React.FormEvent) => Promise<void>;
  deviceSaveMsg: string | null;
  modelsData: ModelsStatusResponse | null;
  isLoadingModels: boolean;
  isLoadingDevices: boolean;
  onRefreshHardware: () => void;
  onOpenWizard: () => void;
  onReturnHome?: () => void;
  // LLM Config
  llmMode: "local" | "api";
  setLlmMode: (m: "local" | "api") => void;
  cloudProvider: "openrouter" | "cloudflare";
  setCloudProvider: (p: "openrouter" | "cloudflare") => void;
  localLlmModel: string;
  setLocalLlmModel: (m: string) => void;
  cfAccountId: string;
  setCfAccountId: (s: string) => void;
  cfApiToken: string;
  setCfApiToken: (s: string) => void;
  openrouterApiKey: string;
  setOpenrouterApiKey: (s: string) => void;
  openrouterModel: string;
  setOpenrouterModel: (s: string) => void;
  customOpenrouterModel: string;
  setCustomOpenrouterModel: (s: string) => void;
  isSavingLlm: boolean;
  llmSaveMsg: string | null;
  onSaveLlmConfig: (p: "local" | "cloudflare" | "openrouter") => Promise<void>;
  OPENROUTER_PRESETS: { id: string; label: string }[];
  // Privacy Mode Handlers
  onUpdatePrivacyMode: (mode: string) => Promise<void>;
  isSavingPrivacy?: boolean;
  privacySaveMsg?: string | null;
}

export function SettingsView({
  status,
  audioDevices,
  selectedInputDev,
  selectedOutputDev,
  setSelectedInputDev,
  setSelectedOutputDev,
  onSaveDevices,
  deviceSaveMsg,
  modelsData,
  isLoadingModels,
  isLoadingDevices,
  onRefreshHardware,
  onOpenWizard,
  onReturnHome,
  llmMode,
  setLlmMode,
  cloudProvider,
  setCloudProvider,
  localLlmModel,
  setLocalLlmModel,
  cfAccountId,
  setCfAccountId,
  cfApiToken,
  setCfApiToken,
  openrouterApiKey,
  setOpenrouterApiKey,
  openrouterModel,
  setOpenrouterModel,
  customOpenrouterModel,
  setCustomOpenrouterModel,
  isSavingLlm,
  llmSaveMsg,
  onSaveLlmConfig,
  OPENROUTER_PRESETS,
  onUpdatePrivacyMode,
  isSavingPrivacy = false,
  privacySaveMsg = null,
}: SettingsViewProps) {
  const [activeTab, setActiveTab] = useState<"hardware" | "llm" | "privacy" | "models">("hardware");

  return (
    <div className="flex-1 flex flex-col h-full bg-p-void overflow-hidden text-p-text select-none font-sans">
      {/* ========================================================================= */}
      {/* 1. TOP HEADER                                                             */}
      {/* ========================================================================= */}
      <header className="px-5 py-3 border-b border-p-border-dark flex items-center justify-between shrink-0 bg-p-void/80 backdrop-blur-sm">
        <div className="flex items-center space-x-3 min-w-0">
          {onReturnHome && (
            <button
              type="button"
              onClick={onReturnHome}
              aria-label="Return to Core"
              className="p-1.5 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-signal transition cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}
          <div className="min-w-0">
            <div className="flex items-center space-x-2">
              <h1 className="font-heading text-sm md:text-base font-bold text-p-text-bright tracking-wider uppercase">
                Settings & System Hub
              </h1>
              <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-signal/10 border border-p-signal/30 text-p-signal font-semibold">
                SYS // PREFERENCES
              </span>
            </div>
            <p className="text-[11px] text-p-text-dim truncate">
              Configure audio hardware, intelligence engine, privacy governance, and neural models.
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-2 shrink-0">
          <button
            type="button"
            onClick={onOpenWizard}
            className="px-2.5 py-1.5 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-xs text-p-text-dim hover:text-p-text-bright transition cursor-pointer flex items-center space-x-1.5 font-mono"
            title="Launch onboarding setup wizard"
          >
            <Sparkles className="w-3.5 h-3.5 text-p-signal" />
            <span className="hidden sm:inline">Setup Wizard</span>
          </button>
        </div>
      </header>

      {/* ========================================================================= */}
      {/* 2. NAVIGATION SECTION TABS                                                */}
      {/* ========================================================================= */}
      <div className="px-5 py-2.5 border-b border-p-border-dark bg-p-void/40 flex items-center space-x-2 shrink-0 overflow-x-auto">
        {(
          [
            { id: "hardware", label: "Hardware & Audio", icon: <Sliders className="w-3.5 h-3.5" /> },
            { id: "llm", label: "Intelligence Engine", icon: <Cpu className="w-3.5 h-3.5" /> },
            { id: "privacy", label: "Privacy Governance", icon: <ShieldCheck className="w-3.5 h-3.5" /> },
            { id: "models", label: "Models Inventory", icon: <Layers className="w-3.5 h-3.5" /> },
          ] as const
        ).map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-mono transition cursor-pointer shrink-0 ${
                isActive
                  ? "bg-p-signal text-p-void font-bold shadow-[0_0_10px_rgba(255,215,0,0.2)]"
                  : "bg-p-graphite border border-p-border-dark text-p-text-dim hover:text-p-text-bright hover:border-p-border"
              }`}
            >
              {tab.icon}
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* ========================================================================= */}
      {/* 3. SETTINGS CONTENT PANEL                                                 */}
      {/* ========================================================================= */}
      <main className="flex-1 overflow-y-auto p-4 md:p-6 space-y-6 max-w-4xl focus:outline-none">
        {/* ===================================================================== */}
        {/* TAB 1: HARDWARE & AUDIO                                               */}
        {/* ===================================================================== */}
        {activeTab === "hardware" && (
          <section className="space-y-6" aria-label="Audio Hardware Settings">
            <div className="p-4 rounded-xl bg-p-graphite/30 border border-p-border-dark space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider">
                    Audio Hardware Routing
                  </h3>
                  <p className="text-xs text-p-text-dim mt-0.5">
                    Physical soundcard devices used by Silero VAD, Moonshine STT, and Kokoro TTS.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={onRefreshHardware}
                  disabled={isLoadingDevices}
                  title="Rescan audio devices"
                  className="p-1.5 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-text-bright transition cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isLoadingDevices ? "animate-spin text-p-signal" : ""}`} />
                </button>
              </div>

              {/* Input Device */}
              <div className="space-y-1.5">
                <label htmlFor="audio-input-device" className="flex items-center space-x-2 text-xs font-mono text-p-text-dim">
                  <Mic className="w-3.5 h-3.5 text-p-signal" />
                  <span>Microphone (Input Device)</span>
                </label>
                <select
                  id="audio-input-device"
                  value={selectedInputDev ?? ""}
                  onChange={(e) => setSelectedInputDev(e.target.value === "" ? null : Number(e.target.value))}
                  className="w-full bg-p-void border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-sans focus:outline-none"
                >
                  <option value="">Default System Input</option>
                  {audioDevices?.input_devices.map((dev) => (
                    <option key={`in-${dev.index}`} value={dev.index}>
                      {dev.name} {dev.is_default ? "(System Default)" : ""}
                    </option>
                  ))}
                </select>
              </div>

              {/* Output Device */}
              <div className="space-y-1.5">
                <label htmlFor="audio-output-device" className="flex items-center space-x-2 text-xs font-mono text-p-text-dim">
                  <Volume2 className="w-3.5 h-3.5 text-p-signal" />
                  <span>Speakers (Output Device)</span>
                </label>
                <select
                  id="audio-output-device"
                  value={selectedOutputDev ?? ""}
                  onChange={(e) => setSelectedOutputDev(e.target.value === "" ? null : Number(e.target.value))}
                  className="w-full bg-p-void border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-sans focus:outline-none"
                >
                  <option value="">Default System Output</option>
                  {audioDevices?.output_devices.map((dev) => (
                    <option key={`out-${dev.index}`} value={dev.index}>
                      {dev.name} {dev.is_default ? "(System Default)" : ""}
                    </option>
                  ))}
                </select>
              </div>

              {/* Save Button */}
              <div className="pt-2 flex items-center space-x-3">
                <button
                  type="button"
                  onClick={() => onSaveDevices()}
                  className="px-4 py-2 rounded-xl bg-p-signal text-p-void font-bold text-xs uppercase tracking-wider font-mono shadow-[0_0_12px_rgba(255,215,0,0.15)] hover:brightness-110 transition cursor-pointer flex items-center space-x-1.5"
                >
                  <Check className="w-3.5 h-3.5 stroke-[3]" />
                  <span>Save Audio Routing</span>
                </button>
                {deviceSaveMsg && (
                  <span className="text-xs text-emerald-400 font-mono animate-in fade-in">
                    {deviceSaveMsg}
                  </span>
                )}
              </div>
            </div>
          </section>
        )}

        {/* ===================================================================== */}
        {/* TAB 2: INTELLIGENCE ENGINE (LLM)                                      */}
        {/* ===================================================================== */}
        {activeTab === "llm" && (
          <section className="space-y-6" aria-label="Intelligence Engine Settings">
            <div className="p-4 rounded-xl bg-p-graphite/30 border border-p-border-dark space-y-5">
              <div>
                <h3 className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider">
                  Reasoning & Intelligence Engine
                </h3>
                <p className="text-xs text-p-text-dim mt-0.5">
                  Configure local offline model serving or cloud providers for complex agent reasoning.
                </p>
              </div>

              {/* Mode Toggle */}
              <div className="grid grid-cols-2 gap-3 font-mono text-xs">
                <button
                  type="button"
                  onClick={() => setLlmMode("local")}
                  className={`p-3 rounded-xl border text-left transition cursor-pointer ${
                    llmMode === "local"
                      ? "bg-p-graphite border-p-signal text-p-text-bright shadow-[0_0_12px_rgba(255,215,0,0.08)]"
                      : "bg-p-void border-p-border-dark text-p-text-dim hover:border-p-border"
                  }`}
                >
                  <div className="font-bold uppercase text-p-signal">Local Engine</div>
                  <div className="text-[11px] text-p-text-dim font-sans mt-1">
                    Zero external requests. Runs via local Ollama / vLLM.
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => setLlmMode("api")}
                  className={`p-3 rounded-xl border text-left transition cursor-pointer ${
                    llmMode === "api"
                      ? "bg-p-graphite border-p-signal text-p-text-bright shadow-[0_0_12px_rgba(255,215,0,0.08)]"
                      : "bg-p-void border-p-border-dark text-p-text-dim hover:border-p-border"
                  }`}
                >
                  <div className="font-bold uppercase text-p-signal">Cloud Provider</div>
                  <div className="text-[11px] text-p-text-dim font-sans mt-1">
                    High-parameter models via OpenRouter or Cloudflare.
                  </div>
                </button>
              </div>

              {/* Local Engine Settings */}
              {llmMode === "local" ? (
                <div className="space-y-3 p-3.5 rounded-lg bg-p-void border border-p-border-dark">
                  <label htmlFor="local-llm-model" className="block text-xs font-mono text-p-text-dim">
                    Local Model Identifier
                  </label>
                  <input
                    id="local-llm-model"
                    type="text"
                    value={localLlmModel}
                    onChange={(e) => setLocalLlmModel(e.target.value)}
                    placeholder="e.g. qwen2.5:1.5b"
                    className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-mono focus:outline-none"
                  />
                  <p className="text-[11px] text-p-text-muted">
                    Communicates with local Ollama service on http://127.0.0.1:11434.
                  </p>
                </div>
              ) : (
                /* Cloud Provider Settings */
                <div className="space-y-4 p-3.5 rounded-lg bg-p-void border border-p-border-dark">
                  {/* Provider Radio */}
                  <div className="flex items-center space-x-4 text-xs font-mono">
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="radio"
                        checked={cloudProvider === "openrouter"}
                        onChange={() => setCloudProvider("openrouter")}
                        className="text-p-signal focus:ring-0"
                      />
                      <span>OpenRouter</span>
                    </label>
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="radio"
                        checked={cloudProvider === "cloudflare"}
                        onChange={() => setCloudProvider("cloudflare")}
                        className="text-p-signal focus:ring-0"
                      />
                      <span>Cloudflare Workers AI</span>
                    </label>
                  </div>

                  {cloudProvider === "openrouter" ? (
                    <div className="space-y-3">
                      <div>
                        <label htmlFor="openrouter-api-key" className="block text-xs font-mono text-p-text-dim mb-1">
                          OpenRouter API Key (Encrypted Locally)
                        </label>
                        <div className="relative flex items-center">
                          <Key className="w-3.5 h-3.5 text-p-text-muted absolute left-3" />
                          <input
                            id="openrouter-api-key"
                            type="password"
                            value={openrouterApiKey}
                            onChange={(e) => setOpenrouterApiKey(e.target.value)}
                            placeholder="sk-or-v1-..."
                            className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl pl-9 pr-3 py-2 text-xs text-p-text-bright font-mono focus:outline-none"
                          />
                        </div>
                        <p className="text-[10px] text-p-text-muted mt-1 font-mono">
                          Saved in encrypted SQLite user_config. Never logged or exposed.
                        </p>
                      </div>

                      <div>
                        <label htmlFor="openrouter-model-preset" className="block text-xs font-mono text-p-text-dim mb-1">
                          Model Preset
                        </label>
                        <select
                          id="openrouter-model-preset"
                          value={openrouterModel}
                          onChange={(e) => setOpenrouterModel(e.target.value)}
                          className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-sans focus:outline-none"
                        >
                          {OPENROUTER_PRESETS.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.label} ({m.id})
                            </option>
                          ))}
                          <option value="custom">Custom Model...</option>
                        </select>
                      </div>

                      {openrouterModel === "custom" && (
                        <div>
                          <label htmlFor="custom-openrouter-model" className="block text-xs font-mono text-p-text-dim mb-1">
                            Custom Model Identifier
                          </label>
                          <input
                            id="custom-openrouter-model"
                            type="text"
                            value={customOpenrouterModel}
                            onChange={(e) => setCustomOpenrouterModel(e.target.value)}
                            placeholder="e.g. meta-llama/llama-3.1-8b-instruct"
                            className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-mono focus:outline-none"
                          />
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <div>
                        <label htmlFor="cf-account-id" className="block text-xs font-mono text-p-text-dim mb-1">
                          Cloudflare Account ID
                        </label>
                        <input
                          id="cf-account-id"
                          type="text"
                          value={cfAccountId}
                          onChange={(e) => setCfAccountId(e.target.value)}
                          className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-mono focus:outline-none"
                        />
                      </div>
                      <div>
                        <label htmlFor="cf-api-token" className="block text-xs font-mono text-p-text-dim mb-1">
                          Cloudflare API Token
                        </label>
                        <input
                          id="cf-api-token"
                          type="password"
                          value={cfApiToken}
                          onChange={(e) => setCfApiToken(e.target.value)}
                          className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/60 rounded-xl px-3 py-2 text-xs text-p-text-bright font-mono focus:outline-none"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Save LLM Button */}
              <div className="pt-2 flex items-center space-x-3">
                <button
                  type="button"
                  onClick={() =>
                    onSaveLlmConfig(llmMode === "local" ? "local" : cloudProvider)
                  }
                  disabled={isSavingLlm}
                  className="px-4 py-2 rounded-xl bg-p-signal text-p-void font-bold text-xs uppercase tracking-wider font-mono shadow-[0_0_12px_rgba(255,215,0,0.15)] hover:brightness-110 transition cursor-pointer flex items-center space-x-1.5 disabled:opacity-50"
                >
                  {isSavingLlm ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Saving Engine...</span>
                    </>
                  ) : (
                    <>
                      <Check className="w-3.5 h-3.5 stroke-[3]" />
                      <span>Apply Engine Config</span>
                    </>
                  )}
                </button>
                {llmSaveMsg && (
                  <span className="text-xs text-emerald-400 font-mono animate-in fade-in">
                    {llmSaveMsg}
                  </span>
                )}
              </div>
            </div>
          </section>
        )}

        {/* ===================================================================== */}
        {/* TAB 3: PRIVACY & DATA GOVERNANCE                                      */}
        {/* ===================================================================== */}
        {activeTab === "privacy" && (
          <section className="space-y-6" aria-label="Privacy Governance Settings">
            <div className="p-4 rounded-xl bg-p-graphite/30 border border-p-border-dark space-y-5">
              <div>
                <h3 className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider">
                  Privacy & Data Governance Modes
                </h3>
                <p className="text-xs text-p-text-dim mt-0.5">
                  Control credential scrubbing, telemetry bounds, and local-first execution policies.
                </p>
              </div>

              {/* Mode Options */}
              <div className="space-y-3">
                {(
                  [
                    {
                      id: "privacy",
                      title: "Strict Privacy Mode",
                      desc: "Zero data leaves this device. All STT, VAD, TTS, and LLM reasoning are executed strictly on local offline weights.",
                      badge: "AIR-GAPPED",
                    },
                    {
                      id: "balanced",
                      title: "Balanced Mode (Recommended)",
                      desc: "Local-first execution with intelligent privacy sanitization and credential scrubbing when invoking external tools.",
                      badge: "LOCAL-FIRST",
                    },
                    {
                      id: "intelligence",
                      title: "Intelligence Mode",
                      desc: "Routes complex analytical prompts to high-capacity cloud models with explicit user approval.",
                      badge: "MAX CAPACITY",
                    },
                  ] as const
                ).map((mode) => {
                  const isSelected = status.privacy_mode === mode.id;
                  return (
                    <button
                      key={mode.id}
                      type="button"
                      onClick={() => onUpdatePrivacyMode(mode.id)}
                      disabled={isSavingPrivacy}
                      className={`w-full p-4 rounded-xl border text-left transition cursor-pointer flex items-start justify-between space-x-3 ${
                        isSelected
                          ? "bg-p-graphite border-p-signal shadow-[0_0_12px_rgba(255,215,0,0.08)]"
                          : "bg-p-void border-p-border-dark hover:border-p-border hover:bg-p-graphite/40"
                      }`}
                    >
                      <div className="space-y-1">
                        <div className="flex items-center space-x-2">
                          <span className="font-heading font-bold text-xs text-p-text-bright uppercase tracking-wider">
                            {mode.title}
                          </span>
                          <span className="font-mono text-[9px] uppercase px-1.5 py-0.2 rounded bg-p-void border border-p-border-dark text-p-signal font-semibold">
                            {mode.badge}
                          </span>
                        </div>
                        <p className="text-xs text-p-text-dim leading-relaxed font-sans">
                          {mode.desc}
                        </p>
                      </div>

                      <div className="shrink-0 mt-0.5">
                        <div
                          className={`w-4 h-4 rounded-full border flex items-center justify-center ${
                            isSelected
                              ? "border-p-signal bg-p-signal text-p-void"
                              : "border-p-border-dark bg-p-void"
                          }`}
                        >
                          {isSelected && <div className="w-1.5 h-1.5 rounded-full bg-p-void" />}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>

              {privacySaveMsg && (
                <div className="p-3 rounded-lg bg-emerald-950/20 border border-emerald-500/20 text-xs text-emerald-400 font-mono">
                  {privacySaveMsg}
                </div>
              )}
            </div>
          </section>
        )}

        {/* ===================================================================== */}
        {/* TAB 4: MODELS STATUS INVENTORY (READ-ONLY)                           */}
        {/* ===================================================================== */}
        {activeTab === "models" && (
          <section className="space-y-6" aria-label="Installed Models Inventory">
            <div className="p-4 rounded-xl bg-p-graphite/30 border border-p-border-dark space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider">
                    Neural Models & Inference Stack
                  </h3>
                  <p className="text-xs text-p-text-dim mt-0.5">
                    Hardware-accelerated neural weights installed on this local workstation.
                  </p>
                </div>
                {isLoadingModels && (
                  <RefreshCw className="w-3.5 h-3.5 text-p-signal animate-spin" />
                )}
              </div>

              {/* Models List */}
              <div className="space-y-2">
                {modelsData?.models.map((mod) => (
                  <div
                    key={mod.name}
                    className="p-3 rounded-xl bg-p-void border border-p-border-dark flex items-center justify-between font-mono text-xs"
                  >
                    <div className="flex items-center space-x-3">
                      <div
                        className={`w-2 h-2 rounded-full ${
                          mod.is_active
                            ? "bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.6)]"
                            : "bg-p-signal/80 shadow-[0_0_6px_rgba(255,215,0,0.4)]"
                        }`}
                      />
                      <div>
                        <div className="text-p-text-bright font-bold">{mod.name}</div>
                        <div className="text-[10px] text-p-text-muted mt-0.5">
                          {mod.provider} {mod.size_mb ? `• ${mod.size_mb} MB` : ""} • {mod.category}
                        </div>
                      </div>
                    </div>
                    <span className="px-2 py-0.5 rounded bg-p-graphite border border-p-border-dark uppercase text-[10px] text-p-signal font-semibold">
                      {mod.is_active ? "ACTIVE" : mod.is_installed ? "INSTALLED" : "STANDBY"}
                    </span>
                  </div>
                ))}
              </div>

              {/* Version & Build */}
              <div className="pt-3 border-t border-p-border-dark flex items-center justify-between text-[11px] font-mono text-p-text-muted">
                <span>Poiesis Engine: v1.1.0-alpha</span>
                <span>Tauri Desktop Host: Active</span>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
