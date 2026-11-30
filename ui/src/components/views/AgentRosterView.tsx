import { StatusState } from "../../types";
import { AgentSpecCard } from "./AgentSpecCard";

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
    accentColor: "#ccff00",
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
    accentColor: "#c084fc",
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
    accentColor: "#ffd700",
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
    accentColor: "#34d399",
    systemCode: "PLN // 04",
  },
];

interface AgentRosterViewProps {
  status?: StatusState;
  connected?: boolean;
  onSelectAgentMode?: (mode: "manager" | "organizer") => Promise<void>;
  onReturnHome: () => void;
}

/**
 * AgentRosterView — The Agent Roster Workspace.
 * Displays specialist intelligence agents in an unboxed, glow-free horizontal gallery.
 * Centered directly beneath the POIESIS notch inside the HUD border, with hidden-scrollbar horizontal scrolling.
 */
export function AgentRosterView({ onReturnHome }: AgentRosterViewProps) {
  return (
    <div className="relative flex-1 flex flex-col h-full w-full overflow-hidden bg-transparent font-ui select-none text-p-text">
      {/* Return to Core Action Button (Positioned cleanly in corner inside border) */}
      <div className="absolute top-0 right-4 sm:right-6 lg:right-8 z-20">
        <button
          type="button"
          onClick={onReturnHome}
          className="px-3 py-1 rounded font-mono text-xs text-p-text-secondary hover:text-p-text p-bg-steel border border-p-frame hover:border-cyan-400/60 transition cursor-pointer p-focus-ring flex items-center space-x-1.5"
        >
          <span>←</span>
          <span>Return to Core</span>
        </button>
      </div>

      {/* Centered Agent Roster Header: Positioned Directly Below Poiesis Notch Inside HUD Border */}
      <div className="shrink-0 flex flex-col items-center justify-center text-center pt-1 pb-3 px-4">
        <div className="flex items-center space-x-2">
          <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
          <span className="font-mono text-[11px] font-semibold tracking-[0.25em] text-cyan-400 uppercase">
            AGENT ROSTER
          </span>
          <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
        </div>
        <h1 className="font-display text-lg sm:text-xl lg:text-2xl font-bold tracking-wider text-[#e8ecf4] uppercase mt-1">
          Specialist Intelligence Ecosystem
        </h1>
      </div>

      {/* Main Horizontal Gallery: Smooth Inner Scrolling Without Scrollbar */}
      <div className="flex-1 w-full overflow-x-auto overflow-y-hidden no-scrollbar px-4 sm:px-6 lg:px-8 pb-4 flex items-center justify-start lg:justify-center">
        <div className="flex flex-nowrap gap-5 lg:gap-6 xl:gap-8 items-center min-w-max mx-auto py-1">
          {ROSTER_AGENTS.map((agent) => (
            <div
              key={agent.id}
              className="w-[280px] sm:w-[310px] lg:w-[330px] xl:w-[350px] shrink-0"
            >
              <AgentSpecCard agent={agent} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
