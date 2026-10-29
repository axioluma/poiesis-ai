import { useState } from "react";
import {
  Users,
  Lock,
  CheckCircle2,
  ArrowRightLeft,
  ChevronLeft,
  Bot,
  Layers,
} from "lucide-react";
import { StatusState } from "../../types";
import { AgentAvatar } from "../AgentAvatar";

export interface AgentRosterItem {
  id: "manager" | "organizer" | "researcher" | "coder";
  name: string;
  roleTitle: string;
  backendMode?: "manager" | "organizer";
  status: "operational" | "planned";
  summary: string;
  purpose: string;
  confirmedCapabilities: string[];
  defaultSkinName: string;
  defaultSkinId: string;
  accentColor: string;
  systemCode: string;
}

const ROSTER_AGENTS: AgentRosterItem[] = [
  {
    id: "manager",
    name: "Executive Supervisor",
    roleTitle: "Manager & Primary Coordinator",
    backendMode: "manager",
    status: "operational",
    summary: "Primary conversation leader, high-level task planner, and delegation coordinator.",
    purpose: "Direct dialogue leader responsible for context assembly, user intent understanding, safety policy gating, and high-level specialist orchestration.",
    confirmedCapabilities: [
      "Natural conversational dialogue & streaming audio",
      "Dynamic task routing & intent classification",
      "System policy & confirmation gating",
      "Delegation to Personal Operations Specialist",
      "Hardware telemetry & audio device configuration",
    ],
    defaultSkinName: "Kairo",
    defaultSkinId: "kairo",
    accentColor: "#0ea5e9",
    systemCode: "SYS // 01",
  },
  {
    id: "organizer",
    name: "Personal Operations Specialist",
    roleTitle: "Deterministic Execution Assistant",
    backendMode: "organizer",
    status: "operational",
    summary: "Structured task planner, reminder engine, and schedule execution specialist.",
    purpose: "Specialized deterministic execution agent responsible for managing tasks, tracking agendas, managing reminders, and running structured routines.",
    confirmedCapabilities: [
      "Task creation, priority management, and completion tracking",
      "Calendar schedule queries and agenda management",
      "Time-triggered reminders & background scheduler notifications",
      "Recurring routines & structured workflow execution",
      "Local SQLite persistence & Chroma memory search",
    ],
    defaultSkinName: "Kooki",
    defaultSkinId: "kooki",
    accentColor: "#a855f7",
    systemCode: "SYS // 02",
  },
  {
    id: "researcher",
    name: "Autonomous Researcher",
    roleTitle: "Multi-Source Knowledge Specialist",
    status: "planned",
    summary: "Deep document analysis, web research synthesis, and fact verification.",
    purpose: "Planned autonomous agent dedicated to multi-source web retrieval, documentation synthesis, fact verification, and citation building. Backend integration scheduled for future release.",
    confirmedCapabilities: [
      "Multi-source web search & crawling (Planned)",
      "Deep document parsing & PDF synthesis (Planned)",
      "Citation indexation & source cross-referencing (Planned)",
    ],
    defaultSkinName: "Aetheria",
    defaultSkinId: "aetheria",
    accentColor: "#e5c84b",
    systemCode: "PLN // 03",
  },
  {
    id: "coder",
    name: "Software Engineer Specialist",
    roleTitle: "Codebase & Systems Architect",
    status: "planned",
    summary: "Code generation, AST refactoring, automated testing, and error diagnosis.",
    purpose: "Planned technical execution agent designed for syntax-aware code manipulation, test suite execution, patch generation, and workspace navigation. Backend integration scheduled for future release.",
    confirmedCapabilities: [
      "AST code analysis & in-place refactoring (Planned)",
      "Automated test runner & regression diagnosis (Planned)",
      "Git worktree & branch lifecycle coordination (Planned)",
    ],
    defaultSkinName: "Cipher",
    defaultSkinId: "cipher",
    accentColor: "#63b783",
    systemCode: "PLN // 04",
  },
];

interface AgentRosterViewProps {
  status: StatusState;
  connected: boolean;
  onSelectAgentMode: (mode: "manager" | "organizer") => Promise<void>;
  onReturnHome: () => void;
}

/**
 * AgentRosterView — The Agent Roster Workspace (Phase 4).
 * Explains available vs. planned agents, manages authoritative mode switching,
 * and maintains strict separation between Agent, Skin, and User Profile.
 */
export function AgentRosterView({
  status,
  connected,
  onSelectAgentMode,
  onReturnHome,
}: AgentRosterViewProps) {
  // Currently inspected agent in details panel
  const [inspectedId, setInspectedId] = useState<string>(() => {
    return status.agent === "organizer" ? "organizer" : "manager";
  });
  const [isSwitching, setIsSwitching] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  const activeBackendMode = status.agent === "organizer" ? "organizer" : "manager";
  const inspectedAgent =
    ROSTER_AGENTS.find((a) => a.id === inspectedId) || ROSTER_AGENTS[0];

  const handleCardClick = (agent: AgentRosterItem) => {
    setInspectedId(agent.id);
    setSwitchError(null);
  };

  const handleSwitchMode = async (targetMode: "manager" | "organizer") => {
    if (targetMode === activeBackendMode || isSwitching) return;
    setIsSwitching(true);
    setSwitchError(null);

    try {
      await onSelectAgentMode(targetMode);
    } catch (err: any) {
      setSwitchError(err?.message || "Failed to switch agent mode.");
    } finally {
      setIsSwitching(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden p-bg-graphite font-ui select-none text-p-text">
      {/* ===================================================================== */}
      {/* 1. WORKSPACE HEADER                                                   */}
      {/* ===================================================================== */}
      <header className="h-12 px-4 sm:px-6 flex items-center justify-between border-b border-p-frame p-bg-void/70 shrink-0">
        <div className="flex items-center space-x-3">
          <button
            type="button"
            onClick={onReturnHome}
            title="Return to Core"
            className="flex items-center space-x-1 p-1 rounded text-p-text-muted hover:text-p-text hover:p-bg-steel transition cursor-pointer p-focus-ring"
            aria-label="Return to Home"
          >
            <ChevronLeft className="w-4 h-4" />
            <span className="font-mono text-xs hidden sm:inline">Core</span>
          </button>

          <span className="text-p-frame-muted">|</span>

          <div className="flex items-center space-x-2">
            <Users className="w-4 h-4 text-p-signal" />
            <span className="font-display font-medium text-sm tracking-wide">
              AGENT ROSTER
            </span>
          </div>

          <span className="text-p-frame-muted hidden md:inline">|</span>
          <span className="font-mono text-xs text-p-text-muted hidden md:inline">
            Active:{" "}
            <span className="text-p-signal font-semibold">
              {activeBackendMode === "manager" ? "Executive Supervisor" : "Operations Specialist"}
            </span>
          </span>
        </div>

        <button
          type="button"
          onClick={onReturnHome}
          className="px-3 py-1 rounded font-mono text-xs text-p-text-secondary hover:text-p-text p-bg-steel border border-p-frame hover:border-p-signal/60 transition cursor-pointer p-focus-ring"
        >
          ← Return to Core
        </button>
      </header>

      {/* ===================================================================== */}
      {/* 2. MAIN SPLIT / STACKED CONTENT AREA                                  */}
      {/* ===================================================================== */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden">
        {/* Left / Top Panel: Agent Cards List */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
          <div className="space-y-1">
            <h1 className="font-display text-lg font-semibold text-p-text">
              Specialist Intelligence Ecosystem
            </h1>
            <p className="font-mono text-xs text-p-text-muted max-w-xl">
              Select an operational agent for the work you want Poiesis to focus on. Operational agents have authoritative execution models; planned specialists preview future roadmap capabilities.
            </p>
          </div>

          {/* Cards Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2">
            {ROSTER_AGENTS.map((agent) => {
              const isSelected = activeBackendMode === agent.backendMode;
              const isInspected = inspectedId === agent.id;
              const isOperational = agent.status === "operational";

              return (
                <div
                  key={agent.id}
                  onClick={() => handleCardClick(agent)}
                  className={`p-4 rounded-xl border text-left transition-all duration-200 cursor-pointer flex flex-col justify-between space-y-3 relative p-focus-ring ${
                    isSelected
                      ? "p-bg-steel border-p-signal shadow-md shadow-p-signal/15"
                      : isInspected
                      ? "p-bg-steel border-p-frame-muted ring-1 ring-p-frame"
                      : isOperational
                      ? "p-bg-void/80 border-p-frame hover:border-p-frame hover:p-bg-steel/50"
                      : "p-bg-void/40 border-p-frame-muted/60 opacity-75 hover:opacity-90"
                  }`}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      handleCardClick(agent);
                    }
                  }}
                  aria-pressed={isSelected}
                  aria-label={`${agent.name} (${agent.status})`}
                >
                  {/* Card Header */}
                  <div className="flex items-start justify-between">
                    <div className="space-y-0.5">
                      <span className="font-mono text-[10px] text-p-text-muted tracking-wider block">
                        {agent.systemCode}
                      </span>
                      <h2 className="font-display font-medium text-sm text-p-text leading-tight">
                        {agent.name}
                      </h2>
                      <span className="font-ui text-xs text-p-text-secondary block">
                        {agent.roleTitle}
                      </span>
                    </div>

                    {/* Status Badge */}
                    <div>
                      {isSelected ? (
                        <span className="px-2 py-0.5 rounded font-mono text-[10px] font-semibold bg-p-signal/20 text-p-signal border border-p-signal/40 flex items-center space-x-1">
                          <CheckCircle2 className="w-3 h-3" />
                          <span>SELECTED</span>
                        </span>
                      ) : isOperational ? (
                        <span className="px-2 py-0.5 rounded font-mono text-[10px] text-p-text-secondary bg-p-steel border border-p-frame flex items-center space-x-1">
                          <span>AVAILABLE</span>
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded font-mono text-[10px] text-p-text-muted bg-p-void border border-p-frame-muted flex items-center space-x-1">
                          <Lock className="w-3 h-3 text-p-text-muted" />
                          <span>PLANNED</span>
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Summary */}
                  <p className="font-ui text-xs text-p-text-secondary line-clamp-2 leading-relaxed">
                    {agent.summary}
                  </p>

                  {/* Card Footer */}
                  <div className="pt-2 border-t border-p-frame/60 flex items-center justify-between font-mono text-[11px]">
                    <span className="text-p-text-muted flex items-center space-x-1">
                      <Bot className="w-3 h-3" />
                      <span>Default Skin: {agent.defaultSkinName}</span>
                    </span>

                    {isSelected && (
                      <span className="text-p-signal text-[10px] font-semibold tracking-wider">
                        ● ACTIVE
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right / Bottom Panel: Selected Agent Details Panel */}
        <div className="w-full lg:w-88 xl:w-96 border-t lg:border-t-0 lg:border-l border-p-frame p-bg-void/90 p-5 overflow-y-auto flex flex-col justify-between shrink-0 space-y-5">
          <div className="space-y-4">
            {/* Details Header */}
            <div className="space-y-1.5 pb-3 border-b border-p-frame">
              <div className="flex items-center space-x-2">
                <span className="font-mono text-xs text-p-signal font-semibold tracking-wider">
                  {inspectedAgent.systemCode}
                </span>
                <span className="text-p-frame-muted">|</span>
                <span className="font-mono text-[11px] uppercase tracking-wider text-p-text-secondary">
                  Specialist Dossier
                </span>
              </div>
              <h2 className="font-display text-lg font-semibold text-p-text">
                {inspectedAgent.name}
              </h2>
              <span className="font-mono text-xs text-p-text-secondary block">
                {inspectedAgent.roleTitle}
              </span>
            </div>

            {/* Purpose Overview */}
            <div className="space-y-1.5">
              <span className="font-mono text-[11px] text-p-text-muted uppercase tracking-wider block">
                Primary Purpose
              </span>
              <p className="font-ui text-xs text-p-text leading-relaxed p-bg-steel/40 p-3 rounded-lg border border-p-frame">
                {inspectedAgent.purpose}
              </p>
            </div>

            {/* Confirmed Capabilities */}
            <div className="space-y-2">
              <span className="font-mono text-[11px] text-p-text-muted uppercase tracking-wider flex items-center space-x-1.5">
                <Layers className="w-3.5 h-3.5 text-p-signal" />
                <span>Verified Capabilities</span>
              </span>
              <ul className="space-y-1.5 font-mono text-xs">
                {inspectedAgent.confirmedCapabilities.map((cap, idx) => (
                  <li
                    key={idx}
                    className="flex items-start space-x-2 text-p-text-secondary"
                  >
                    <span className="text-p-signal font-bold">›</span>
                    <span className="leading-snug">{cap}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Skin Presentation Card */}
            <div className="space-y-2 pt-2 border-t border-p-frame">
              <span className="font-mono text-[11px] text-p-text-muted uppercase tracking-wider block">
                Associated Skin Identity
              </span>
              <div className="flex items-center space-x-3 p-3 rounded-lg p-bg-steel border border-p-frame">
                <AgentAvatar
                  skin={inspectedAgent.defaultSkinId}
                  skinName={inspectedAgent.defaultSkinName}
                  voiceState={activeBackendMode === inspectedAgent.backendMode ? status.voice_state : "idle"}
                  isMorphing={false}
                  connected={connected}
                  size="md"
                />
                <div className="flex flex-col min-w-0">
                  <span className="font-semibold text-xs text-p-text truncate">
                    {inspectedAgent.defaultSkinName}
                  </span>
                  <span className="font-mono text-[10px] text-p-text-muted">
                    Companion visual & voice presence
                  </span>
                </div>
              </div>
              <p className="font-mono text-[10px] text-p-text-muted leading-tight">
                * Note: Skin governs personality and audio voice; Agent governs authoritative execution logic.
              </p>
            </div>
          </div>

          {/* Action Footer */}
          <div className="space-y-2 pt-4 border-t border-p-frame">
            {switchError && (
              <div className="p-2 rounded bg-p-error/20 border border-p-error/40 font-mono text-xs text-p-error">
                {switchError}
              </div>
            )}

            {inspectedAgent.status === "operational" ? (
              activeBackendMode === inspectedAgent.backendMode ? (
                <div className="w-full py-2.5 px-4 rounded-md font-mono text-xs font-semibold tracking-wider text-center p-bg-steel border border-p-signal/60 text-p-signal shadow-sm flex items-center justify-center space-x-2">
                  <CheckCircle2 className="w-4 h-4 text-p-signal" />
                  <span>CURRENTLY ACTIVE SPECIALIST</span>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={isSwitching}
                  onClick={() => handleSwitchMode(inspectedAgent.backendMode!)}
                  className="w-full py-2.5 px-4 rounded-md font-mono text-xs font-semibold tracking-wider transition cursor-pointer p-focus-ring bg-p-signal hover:bg-p-signal-bright text-p-signal-ink shadow-md flex items-center justify-center space-x-2 disabled:opacity-50"
                  aria-label={`Switch active agent to ${inspectedAgent.name}`}
                >
                  <ArrowRightLeft className="w-4 h-4" />
                  <span>
                    {isSwitching ? "SWITCHING AGENT..." : `SWITCH TO ${inspectedAgent.name.toUpperCase()}`}
                  </span>
                </button>
              )
            ) : (
              <div className="w-full py-2.5 px-4 rounded-md font-mono text-xs text-center p-bg-steel/50 border border-p-frame-muted text-p-text-muted flex items-center justify-center space-x-2">
                <Lock className="w-4 h-4 text-p-text-muted" />
                <span>PLANNED SPECIALIST (ROADMAP ONLY)</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
