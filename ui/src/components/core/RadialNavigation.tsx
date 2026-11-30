import React, { useEffect, useRef } from "react";
import { MessageSquare, Users, Brain, CalendarDays } from "lucide-react";
import { RadialDestination } from "../../types";

interface RadialNavigationProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (destination: RadialDestination) => void;
  activeDestination?: RadialDestination | null;
  coreButtonRef?: React.RefObject<HTMLButtonElement | null>;
  children: React.ReactNode;
}

interface DestinationNodeConfig {
  id: RadialDestination;
  label: string;
  code: string;
  tag: string;
  icon: React.ReactNode;
  shortcut: string;
  // Diagonal offsets in CSS translate (px)
  offsetClosed: { x: number; y: number };
  offsetOpen: { x: number; y: number };
  positionLabel: string;
}

const DESTINATIONS: DestinationNodeConfig[] = [
  {
    id: "chat",
    label: "CHAT",
    code: "NW // 01",
    tag: "COMM.LINK",
    icon: <MessageSquare className="w-5 h-5" />,
    shortcut: "↑",
    offsetClosed: { x: -60, y: -60 },
    offsetOpen: { x: -285, y: -260 },
    positionLabel: "NW",
  },
  {
    id: "agents",
    label: "AGENTS",
    code: "NE // 02",
    tag: "SUB.ROUTINE",
    icon: <Users className="w-5 h-5" />,
    shortcut: "→",
    offsetClosed: { x: 60, y: -60 },
    offsetOpen: { x: 285, y: -260 },
    positionLabel: "NE",
  },
  {
    id: "memory",
    label: "MEMORY",
    code: "SE // 03",
    tag: "NEURAL.STORE",
    icon: <Brain className="w-5 h-5" />,
    shortcut: "↓",
    offsetClosed: { x: 60, y: 60 },
    offsetOpen: { x: 285, y: 260 },
    positionLabel: "SE",
  },
  {
    id: "calendar",
    label: "CALENDAR",
    code: "SW // 04",
    tag: "CHRONO.GRID",
    icon: <CalendarDays className="w-5 h-5" />,
    shortcut: "←",
    offsetClosed: { x: -60, y: 60 },
    offsetOpen: { x: -285, y: 260 },
    positionLabel: "SW",
  },
];

/**
 * RadialNavigation — Orbital navigation ring centered around AICore.
 * Provides true radial orbital geometry with four primary destinations:
 * Chat (Top), Agents (Right), Memory (Bottom), and Calendar (Left).
 */
export function RadialNavigation({
  open,
  onClose,
  onNavigate,
  activeDestination,
  coreButtonRef,
  children,
}: RadialNavigationProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const nodeButtonsRef = useRef<(HTMLButtonElement | null)[]>([]);

  // Keyboard navigation & accessibility handlers
  useEffect(() => {
    if (!open) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      // 1. Escape closes the menu and restores focus to Core
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        coreButtonRef?.current?.focus();
        return;
      }

      // 2. Direct Arrow Key Navigation
      if (e.key === "ArrowUp") {
        e.preventDefault();
        onNavigate("chat");
        return;
      }
      if (e.key === "ArrowRight") {
        e.preventDefault();
        onNavigate("agents");
        return;
      }
      if (e.key === "ArrowDown") {
        e.preventDefault();
        onNavigate("memory");
        return;
      }
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        onNavigate("calendar");
        return;
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose, onNavigate, coreButtonRef]);

  // Click outside detection to close menu
  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        onClose();
      }
    };

    // Use mousedown to capture before blur
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open, onClose]);

  // Focus the first node when opened via keyboard
  useEffect(() => {
    if (open && nodeButtonsRef.current[0]) {
      // Small timeout to allow transition initialization
      const timer = setTimeout(() => {
        nodeButtonsRef.current[0]?.focus();
      }, 60);
      return () => clearTimeout(timer);
    }
  }, [open]);

  return (
    <div
      ref={containerRef}
      className="relative flex items-center justify-center select-none"
      id="radial-menu"
      role="region"
      aria-label="Orbital Navigation Menu"
    >
      {/* ===================================================================== */}
      {/* 1. CENTRAL AI CORE COMPOSITION (PASSED AS CHILDREN)                    */}
      {/* ===================================================================== */}
      <div className="relative z-10">{children}</div>

      {/* ===================================================================== */}
      {/* 2. ORBITAL DESTINATION NODES (Cyberpunk HUD, Diagonal Placement)       */}
      {/* ===================================================================== */}
      {DESTINATIONS.map((dest, index) => {
        const offset = open ? dest.offsetOpen : dest.offsetClosed;
        const isCurrentActive = activeDestination === dest.id;

        return (
          <div
            key={dest.id}
            className={`absolute z-20 transition-all duration-300 ease-out ${
              open
                ? "opacity-100 scale-100 pointer-events-auto"
                : "opacity-0 scale-75 pointer-events-none"
            }`}
            style={{
              transform: `translate3d(${offset.x}px, ${offset.y}px, 0)`,
              transitionDelay: open ? `${index * 35}ms` : "0ms",
            }}
          >
            {/* Cyberpunk Outer Chamfer Frame with Neon Gradient Border */}
            <div
              style={{
                clipPath:
                  "polygon(14px 0, 100% 0, 100% calc(100% - 14px), calc(100% - 14px) 100%, 0 100%, 0 14px)",
              }}
              className={`p-[1.5px] min-w-[220px] transition-all duration-300 ${
                isCurrentActive
                  ? "bg-gradient-to-r from-[#00f0ff] via-[#ffd700] to-[#00f0ff] shadow-[0_0_25px_rgba(0,240,255,0.45)]"
                  : "bg-gradient-to-r from-[#00f0ff]/40 via-[var(--p-frame)] to-[#00f0ff]/20 hover:from-[#00f0ff] hover:to-[#ffd700] hover:shadow-[0_0_22px_rgba(0,240,255,0.35)]"
              }`}
            >
              <button
                ref={(el) => {
                  nodeButtonsRef.current[index] = el;
                }}
                type="button"
                tabIndex={open ? 0 : -1}
                onClick={() => {
                  onNavigate(dest.id);
                  onClose();
                }}
                title={`${dest.label} Workspace (${dest.shortcut})`}
                style={{
                  clipPath:
                    "polygon(13px 0, 100% 0, 100% calc(100% - 13px), calc(100% - 13px) 100%, 0 100%, 0 13px)",
                }}
                className="w-full group flex items-center justify-between space-x-3.5 px-4 py-3 bg-[#0a0d13]/95 backdrop-blur-md transition-all duration-200 cursor-pointer p-focus-ring select-none text-left"
                aria-label={`Navigate to ${dest.label}`}
              >
                {/* Chamfered Icon Badge */}
                <div
                  style={{
                    clipPath:
                      "polygon(6px 0, 100% 0, 100% calc(100% - 6px), calc(100% - 6px) 100%, 0 100%, 0 6px)",
                  }}
                  className={`p-2.5 transition-colors duration-200 ${
                    isCurrentActive
                      ? "bg-[#00f0ff]/20 text-[#00f0ff] ring-1 ring-[#00f0ff]"
                      : "bg-white/5 text-[#a6aba2] group-hover:bg-[#00f0ff]/15 group-hover:text-[#00f0ff] group-hover:ring-1 group-hover:ring-[#00f0ff]/60"
                  }`}
                >
                  {dest.icon}
                </div>

                {/* Destination Title & Cyberpunk Telemetry */}
                <div className="flex flex-col items-start leading-tight flex-1">
                  <div className="flex items-center space-x-2">
                    <span className="font-display text-base font-normal tracking-[0.2em] text-[#e5e7e0] group-hover:text-[#00f0ff] transition-colors">
                      {dest.label}
                    </span>
                    <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#00f0ff] animate-pulse" />
                  </div>
                  <div className="flex items-center space-x-1.5 pt-1 font-mono text-[9px] tracking-wider text-[#7c847a] group-hover:text-[#00f0ff]/80 transition-colors">
                    <span>[{dest.code}]</span>
                    <span>•</span>
                    <span className="text-[8px] text-[#ffd700]/90 uppercase font-bold">
                      {dest.tag}
                    </span>
                  </div>
                </div>

                {/* Keyboard shortcut bracket badge */}
                <div className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[#a6aba2] group-hover:border-[#00f0ff]/50 group-hover:text-[#00f0ff] transition-colors">
                  {dest.shortcut}
                </div>
              </button>
            </div>
          </div>
        );
      })}

      {/* Backdrop overlay when open (clicking outside closes menu) */}
      {open && (
        <div
          className="fixed inset-0 z-0 bg-transparent cursor-default"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
    </div>
  );
}
