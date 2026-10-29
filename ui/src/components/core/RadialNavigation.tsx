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
  icon: React.ReactNode;
  shortcut: string;
  // Polar offsets in CSS translate (px)
  offsetClosed: { x: number; y: number };
  offsetOpen: { x: number; y: number };
  positionLabel: string;
}

const DESTINATIONS: DestinationNodeConfig[] = [
  {
    id: "chat",
    label: "CHAT",
    icon: <MessageSquare className="w-4 h-4" />,
    shortcut: "↑",
    offsetClosed: { x: 0, y: -40 },
    offsetOpen: { x: 0, y: -136 },
    positionLabel: "Top",
  },
  {
    id: "agents",
    label: "AGENTS",
    icon: <Users className="w-4 h-4" />,
    shortcut: "→",
    offsetClosed: { x: 40, y: 0 },
    offsetOpen: { x: 138, y: 0 },
    positionLabel: "Right",
  },
  {
    id: "memory",
    label: "MEMORY",
    icon: <Brain className="w-4 h-4" />,
    shortcut: "↓",
    offsetClosed: { x: 0, y: 40 },
    offsetOpen: { x: 0, y: 136 },
    positionLabel: "Bottom",
  },
  {
    id: "calendar",
    label: "CALENDAR",
    icon: <CalendarDays className="w-4 h-4" />,
    shortcut: "←",
    offsetClosed: { x: -40, y: 0 },
    offsetOpen: { x: -138, y: 0 },
    positionLabel: "Left",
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
      {/* 1. SVG ORBITAL GUIDE TRACKS & CONNECTOR SPOKES                         */}
      {/* ===================================================================== */}
      <svg
        className={`absolute inset-0 w-full h-full pointer-events-none -m-16 overflow-visible transition-opacity duration-300 ${
          open ? "opacity-100" : "opacity-0"
        }`}
        viewBox="-160 -160 320 320"
        aria-hidden="true"
      >
        {/* Orbital Track (dashed concentric ring) */}
        <circle
          cx="0"
          cy="0"
          r="137"
          fill="none"
          stroke="var(--p-frame)"
          strokeWidth="1"
          strokeDasharray="4 6"
          className="transition-all duration-500"
        />

        {/* Directional Spokes linking Core to Nodes */}
        <line x1="0" y1="-80" x2="0" y2="-120" stroke="var(--p-frame)" strokeWidth="1" />
        <line x1="80" y1="0" x2="120" y2="0" stroke="var(--p-frame)" strokeWidth="1" />
        <line x1="0" y1="80" x2="0" y2="120" stroke="var(--p-frame)" strokeWidth="1" />
        <line x1="-80" y1="0" x2="-120" y2="0" stroke="var(--p-frame)" strokeWidth="1" />

        {/* Diagonal calibration tick marks */}
        <circle cx="97" cy="-97" r="1.5" fill="var(--p-frame-muted)" />
        <circle cx="97" cy="97" r="1.5" fill="var(--p-frame-muted)" />
        <circle cx="-97" cy="97" r="1.5" fill="var(--p-frame-muted)" />
        <circle cx="-97" cy="-97" r="1.5" fill="var(--p-frame-muted)" />
      </svg>

      {/* ===================================================================== */}
      {/* 2. CENTRAL AI CORE COMPOSITION (PASSED AS CHILDREN)                    */}
      {/* ===================================================================== */}
      <div className="relative z-10">{children}</div>

      {/* ===================================================================== */}
      {/* 3. ORBITAL DESTINATION NODES                                           */}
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
              className={`group flex items-center space-x-2 px-3 py-1.5 rounded-lg p-bg-steel border transition-all duration-200 cursor-pointer p-focus-ring shadow-lg ${
                isCurrentActive
                  ? "border-p-signal text-p-signal shadow-p-signal/20"
                  : "border-p-frame text-p-text hover:border-p-signal hover:text-p-signal"
              }`}
              aria-label={`Navigate to ${dest.label}`}
            >
              {/* Destination Icon */}
              <span
                className={`transition-colors duration-200 ${
                  isCurrentActive ? "text-p-signal" : "text-p-text-muted group-hover:text-p-signal"
                }`}
              >
                {dest.icon}
              </span>

              {/* Destination Title & Shortcut */}
              <div className="flex flex-col items-start leading-none">
                <span className="font-mono text-xs font-semibold tracking-wider">
                  {dest.label}
                </span>
                <span className="font-mono text-[9px] text-p-text-muted group-hover:text-p-signal/70 pt-0.5">
                  SYS // 0{index + 1}
                </span>
              </div>
            </button>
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
