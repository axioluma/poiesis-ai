import React from "react";
import {
  User,
  Settings as SettingsIcon,
  Minimize2,
  Minus,
  X,
} from "lucide-react";
import { PerformanceMetrics } from "../../types";

interface HUDViewportFrameProps {
  connected: boolean;
  perfMetrics?: PerformanceMetrics | null;
  voiceBadge?: {
    label: string;
    icon: React.ReactNode;
    color: string;
  } | null;
  onNavigateHome: () => void;
  onOpenSettings: () => void;
  onOpenProfile: () => void;
  onDockToCapsule: () => void;
  onMinimizeWindow: () => void;
  onCloseWindow: () => void;
  onDragMouseDown: (e: React.MouseEvent) => void;
  children: React.ReactNode;
}

/**
 * HUDViewportFrame — The primary futuristic cockpit viewport HUD frame and background.
 * Modeled directly after the high-tech sci-fi vector HUD reference:
 * - Inner glowing mechanical viewport border with INWARD-FACING top and bottom notches
 * - Embedded top P·O·I·E·S·I·S illuminated wordmark in the inward notch
 * - Embedded top-right window & navigation controls positioned cleanly INSIDE the border
 * - Deep obsidian vignette with coordinate crosshair dot-matrix grid and visor curvature
 * - Cleaned background with no distracting analysis callouts
 * - Maximized internal viewport canvas for home telemetry and AI core
 */
export function HUDViewportFrame({
  connected: _connected,
  perfMetrics,
  voiceBadge,
  onNavigateHome,
  onOpenSettings,
  onOpenProfile,
  onDockToCapsule,
  onMinimizeWindow,
  onCloseWindow,
  onDragMouseDown,
  children,
}: HUDViewportFrameProps) {
  return (
    <div className="relative w-full h-full flex flex-col bg-[#050608] text-p-text font-ui select-none overflow-hidden">
      {/* ===================================================================== */}
      {/* 1. BACKGROUND ENVIRONMENT: VIGNETTE, VISOR PERSPECTIVE & DOT MATRIX   */}
      {/* ===================================================================== */}
      <div className="absolute inset-0 pointer-events-none z-0 overflow-hidden">
        {/* Deep Radial Vignette */}
        <div
          className="absolute inset-0"
          style={{
            background:
              "radial-gradient(circle at 50% 50%, #12141a 0%, #0a0b0e 55%, #030406 100%)",
          }}
        />

        {/* Fine Coordinate Crosshair Dot Matrix Grid */}
        <svg
          className="absolute inset-0 w-full h-full opacity-20"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <pattern
              id="hud-grid-pattern"
              width="60"
              height="60"
              patternUnits="userSpaceOnUse"
            >
              <line x1="30" y1="26" x2="30" y2="34" stroke="#ffffff" strokeWidth="0.8" />
              <line x1="26" y1="30" x2="34" y2="30" stroke="#ffffff" strokeWidth="0.8" />
              <circle cx="30" cy="30" r="0.8" fill="#ffffff" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#hud-grid-pattern)" />
        </svg>

        {/* Visor Perspective Curved Grid Arcs (Left and Right Flanks) */}
        <svg
          className="absolute inset-0 w-full h-full opacity-15"
          viewBox="0 0 1600 1000"
          preserveAspectRatio="none"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          {/* Concentric Outer Orbital Arcs Mirroring the AI Core */}
          <circle
            cx="800"
            cy="500"
            r="280"
            stroke="#00f0ff"
            strokeWidth="0.9"
            strokeDasharray="16 20"
            opacity="0.32"
          />
          <circle
            cx="800"
            cy="500"
            r="350"
            stroke="#ffffff"
            strokeWidth="0.8"
            strokeDasharray="8 24"
            opacity="0.28"
          />
          <circle
            cx="800"
            cy="500"
            r="420"
            stroke="#ffd700"
            strokeWidth="0.75"
            strokeDasharray="24 120"
            opacity="0.22"
          />
          <circle
            cx="800"
            cy="500"
            r="490"
            stroke="#ffffff"
            strokeWidth="0.6"
            strokeDasharray="12 48"
            opacity="0.16"
          />
        </svg>
      </div>

      {/* ===================================================================== */}
      {/* 2. THE HIGH-TECH INNER HUD VIEWPORT FRAME OVERLAY (4PX INSET)         */}
      {/* ===================================================================== */}
      <div className="absolute inset-[4px] pointer-events-none z-20">
        <svg
          className="w-full h-full overflow-visible"
          viewBox="0 0 1600 960"
          preserveAspectRatio="none"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            {/* White Glow Filter for Flares */}
            <filter id="hud-flare-glow" x="-20%" y="-50%" width="140%" height="200%">
              <feGaussianBlur in="SourceGraphic" stdDeviation="4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>

            {/* Cyan/Silver Rim Gradient */}
            <linearGradient id="hud-rim-gradient" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#4a4f5d" stopOpacity="0.4" />
              <stop offset="25%" stopColor="#8d94a5" stopOpacity="0.8" />
              <stop offset="50%" stopColor="#ffffff" stopOpacity="0.95" />
              <stop offset="75%" stopColor="#8d94a5" stopOpacity="0.8" />
              <stop offset="100%" stopColor="#4a4f5d" stopOpacity="0.4" />
            </linearGradient>
          </defs>

          {/* ================================================================= */}
          {/* MAIN INNER ILLUMINATED MECHANICAL FRAME PATH (INWARD NOTCHES)     */}
          {/* ================================================================= */}
          {/*
            Exact geometric path of the inner illuminated HUD frame:
            - Top border at y: 36
            - Top center notch STEPS INWARD (downward) to y: 68
            - Top-right chamfer from (1480, 36) to (1558, 114)
            - Right vertical edge at x: 1558
            - Bottom-right chamfer to (1480, 924)
            - Bottom center notch STEPS INWARD (upward) to y: 892
            - Bottom-left chamfer to (42, 846)
            - Left vertical edge at x: 42
            - Top-left chamfer to (120, 36)
          */}
          <path
            d="M 54 16
               H 550
               L 576 42
               H 1024
               L 1050 16
               H 1546
               L 1582 52
               V 908
               L 1546 944
               H 1050
               L 1024 918
               H 576
               L 550 944
               H 54
               L 18 908
               V 52
               Z"
            stroke="url(#hud-rim-gradient)"
            strokeWidth="1.6"
            vectorEffect="non-scaling-stroke"
            className="drop-shadow-[0_0_8px_rgba(255,255,255,0.35)]"
          />

          {/* Inner Corner Accent Brackets */}
          {/* Top-Left Inner Bracket */}
          <path
            d="M 36 68 L 64 40 H 130"
            stroke="#ffffff"
            strokeOpacity="0.45"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
          />
          {/* Bottom-Left Inner Bracket */}
          <path
            d="M 36 892 L 64 920 H 130"
            stroke="#ffffff"
            strokeOpacity="0.45"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
          />
          {/* Top-Right Inner Bracket */}
          <path
            d="M 1564 68 L 1536 40 H 1470"
            stroke="#ffffff"
            strokeOpacity="0.45"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
          />

          {/* ================================================================= */}
          {/* HORIZONTAL CALIBRATION TICKS (ATTACHED DIRECTLY TO NOTCH BORDER)  */}
          {/* ================================================================= */}
          <g opacity="0.6">
            {Array.from({ length: 39 }).map((_, i) => {
              const x = 610 + i * 10;
              const isMajor = i % 5 === 0;
              const isCenter = i === 19;
              return (
                <line
                  key={i}
                  x1={x}
                  y1="42"
                  x2={x}
                  y2={isCenter ? "57" : isMajor ? "53" : "48"}
                  stroke="#ffffff"
                  strokeWidth={isCenter ? "1.6" : isMajor ? "1.2" : "0.75"}
                  vectorEffect="non-scaling-stroke"
                />
              );
            })}
          </g>

          {/* ================================================================= */}
          {/* TOP CENTER NOTCH HORIZONTAL TECH ACCENT (NO BLOWN FLARE)          */}
          {/* ================================================================= */}
          <line
            x1="700"
            y1="42"
            x2="900"
            y2="42"
            stroke="#00f0ff"
            strokeWidth="1.5"
            strokeOpacity="0.7"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />

          {/* ================================================================= */}
          {/* BOTTOM CENTER NOTCH ACCENT LINE                                   */}
          {/* ================================================================= */}
          <line
            x1="700"
            y1="918"
            x2="900"
            y2="918"
            stroke="#00f0ff"
            strokeWidth="1.5"
            strokeOpacity="0.7"
            strokeLinecap="round"
            vectorEffect="non-scaling-stroke"
          />

          {/* ================================================================= */}
          {/* LEFT & RIGHT OUTER ILLUMINATED VERTICAL PILL FLARES               */}
          {/* ================================================================= */}
          {/* Left Side Glow Pill */}
          <g filter="url(#hud-flare-glow)">
            <rect
              x="39"
              y="440"
              width="6"
              height="80"
              rx="3"
              fill="#ffffff"
              className="drop-shadow-[0_0_10px_#ffffff]"
            />
          </g>
          {/* Outer Grip Bracket (Left) */}
          <path
            d="M 50 380 H 70 V 580 H 50"
            stroke="#ffffff"
            strokeOpacity="0.3"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
          />

          {/* Right Side Glow Pill */}
          <g filter="url(#hud-flare-glow)">
            <rect
              x="1555"
              y="440"
              width="6"
              height="80"
              rx="3"
              fill="#ffffff"
              className="drop-shadow-[0_0_10px_#ffffff]"
            />
          </g>
          {/* Outer Grip Bracket (Right) */}
          <path
            d="M 1550 380 H 1530 V 580 H 1550"
            stroke="#ffffff"
            strokeOpacity="0.3"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
          />

          {/* ================================================================= */}
          {/* BOTTOM-RIGHT SLANTED HATCHED LOUVERS (//////)                     */}
          {/* ================================================================= */}
          <g transform="translate(1260, 910)">
            {/* Louver frame container */}
            <polygon
              points="0,14 180,14 166,0 0,0"
              fill="#ffffff"
              fillOpacity="0.08"
              stroke="#ffffff"
              strokeOpacity="0.4"
              strokeWidth="0.8"
              vectorEffect="non-scaling-stroke"
            />
            {/* Slanted diagonal parallel hatched lines */}
            {Array.from({ length: 12 }).map((_, i) => {
              const x = 16 + i * 13;
              return (
                <line
                  key={i}
                  x1={x}
                  y1="12"
                  x2={x + 8}
                  y2="2"
                  stroke="#ffffff"
                  strokeOpacity="0.75"
                  strokeWidth="1.5"
                  vectorEffect="non-scaling-stroke"
                />
              );
            })}
          </g>
        </svg>

        {/* =================================================================== */}
        {/* DRAGGABLE TOP HEADER BAR WITH ALL CONTROLS POSITIONED INSIDE        */}
        {/* =================================================================== */}
        <div
          data-tauri-drag-region
          onMouseDown={onDragMouseDown}
          className="absolute top-0 inset-x-0 h-20 pointer-events-auto cursor-move select-none"
        >
          {/* Top-Left Slot: Voice Telemetry Badge (Safely Inside Below Border Line) */}
          <div className="absolute top-6 sm:top-7 left-8 sm:left-12 lg:left-16 flex items-center space-x-2 pointer-events-auto">
            {voiceBadge && (
              <div
                className={`flex items-center space-x-1.5 px-2 py-0.5 rounded font-mono text-[10px] font-medium border ${voiceBadge.color}`}
              >
                {voiceBadge.icon}
                <span className="tracking-wider">{voiceBadge.label}</span>
              </div>
            )}

            {perfMetrics?.ttfa_ms && (
              <span className="hidden xl:inline-block font-mono text-[9px] text-[#8e94a4] px-1.5 py-0.5 border border-[#2a2e3a] rounded bg-black/50">
                TTFA: {Math.round(perfMetrics.ttfa_ms)}ms
              </span>
            )}
          </div>

          {/* Top-Center Slot (Embedded Directly on the Inward Notch): P · O · I · E · S · I · S */}
          <div className="absolute left-1/2 -translate-x-1/2 top-1 sm:top-1.5 pointer-events-auto">
            <button
              type="button"
              onClick={onNavigateHome}
              title="Return to Core (Home)"
              className="group flex flex-col items-center justify-center outline-none cursor-pointer p-focus-ring"
            >
              <span className="font-display font-medium text-base sm:text-lg lg:text-xl tracking-[0.38em] text-[#e8ecf4] group-hover:text-cyan-400 transition-colors">
                P·O·I·E·S·I·S
              </span>
              <div className="h-px w-20 bg-cyan-400/50 group-hover:bg-cyan-400 transition-colors mt-0.5" />
            </button>
          </div>

          {/* Top-Right Slot: Unboxed Floating Navigation Controls (Safely Inside Below Border Line) */}
          <div className="absolute top-6 sm:top-7 right-8 sm:right-12 xl:right-16 flex items-center space-x-2.5 sm:space-x-3.5 pointer-events-auto">
            {/* User Profile trigger */}
            <button
              type="button"
              onClick={onOpenProfile}
              title="User Profile & Identity"
              className="px-2.5 py-1 rounded text-xs sm:text-sm text-[#d0d4de] hover:text-white hover:bg-white/10 transition cursor-pointer flex items-center space-x-2 p-focus-ring font-mono font-medium tracking-wide"
              aria-label="User Profile"
            >
              <User className="w-4 h-4 text-cyan-400 shrink-0" />
              <span>Profile</span>
            </button>

            {/* Settings trigger */}
            <button
              type="button"
              onClick={onOpenSettings}
              title="System Configuration & Diagnostics"
              className="p-1.5 rounded text-[#a0a6b6] hover:text-white hover:bg-white/10 transition cursor-pointer p-focus-ring"
              aria-label="Settings"
            >
              <SettingsIcon className="w-4 h-4" />
            </button>

            <span className="w-px h-4 bg-white/20 mx-0.5" />

            {/* Dock to Capsule */}
            <button
              type="button"
              onClick={onDockToCapsule}
              title="Dock to Floating Capsule"
              className="p-1.5 rounded hover:bg-white/10 text-[#a0a6b6] hover:text-cyan-400 transition cursor-pointer p-focus-ring"
              aria-label="Dock to Capsule"
            >
              <Minimize2 className="w-4 h-4" />
            </button>

            {/* Minimize Window */}
            <button
              type="button"
              onClick={onMinimizeWindow}
              title="Minimize Window"
              className="p-1.5 rounded hover:bg-white/10 text-[#a0a6b6] hover:text-white transition cursor-pointer p-focus-ring"
              aria-label="Minimize Window"
            >
              <Minus className="w-4 h-4" />
            </button>

            {/* Close Application */}
            <button
              type="button"
              onClick={onCloseWindow}
              title="Close Application"
              className="p-1.5 rounded hover:bg-rose-500/20 text-[#a0a6b6] hover:text-rose-400 transition cursor-pointer p-focus-ring"
              aria-label="Close Application"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* ===================================================================== */}
      {/* 3. INTERIOR APPLICATION CONTENT (MAXIMIZED EXPANSIVE CANVAS)           */}
      {/* ===================================================================== */}
      <main className="relative z-10 flex-1 flex flex-col pt-14 pb-4 px-4 sm:pt-16 sm:pb-6 sm:px-6 lg:pt-16 lg:pb-8 lg:px-8 w-full h-full overflow-hidden">
        {children}
      </main>
    </div>
  );
}
