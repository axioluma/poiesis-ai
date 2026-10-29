import { useState, useEffect, useRef, useMemo } from "react";
import { createTimeline, cubicBezier } from "animejs";
import { AlertTriangle, RefreshCw, ChevronRight } from "lucide-react";
import { StatusState } from "../../types";

export type ActivationStage =
  | "dormant"
  | "opening"
  | "resolving"
  | "ready"
  | "degraded"
  | "error";

interface ActivationSequenceProps {
  status: StatusState;
  connected: boolean;
  onActivationComplete: () => void;
  onRetryConnection: () => void;
}

interface Point {
  x: number;
  y: number;
}

export function ActivationSequence({
  connected,
  onActivationComplete,
  onRetryConnection,
}: ActivationSequenceProps) {
  const [stage, setStage] = useState<ActivationStage>("dormant");
  const [isActuating, setIsActuating] = useState(false);
  const [windowSize, setWindowSize] = useState({
    width: typeof window !== "undefined" ? window.innerWidth : 1920,
    height: typeof window !== "undefined" ? window.innerHeight : 1080,
  });

  const leftDoorRef = useRef<HTMLDivElement>(null);
  const rightDoorRef = useRef<HTMLDivElement>(null);
  const coreContainerRef = useRef<HTMLDivElement>(null);
  const coreDiscRef = useRef<HTMLDivElement>(null);

  // Update window size on resize for pixel-perfect seam alignment
  useEffect(() => {
    const handleResize = () => {
      setWindowSize({
        width: window.innerWidth,
        height: window.innerHeight,
      });
    };
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, []);

  // Compute the clean mechanical interlocking dividing line geometry
  const seamGeometry = useMemo(() => {
    const { width: w, height: h } = windowSize;
    const cx = w / 2;
    const cy = h / 2;
    const jog = 54;
    const jogH = 54;
    const vertH = 130;
    const cycleH = (vertH + jogH) * 4; // Complete symmetric cycle

    const rawPts: Point[] = [];

    // Span cycles vertically across the viewport centered at cy
    for (let k = -3; k <= 3; k++) {
      const base = cy + k * cycleH - vertH / 2;

      // 1. Center segment at cx (Perfect cardinal vertical alignment through the Core)
      rawPts.push({ x: cx, y: base });
      // Interlocking keyway lugs on cycles away from the central core hub (k !== 0)
      if (k !== 0) {
        rawPts.push({ x: cx, y: base + 40 });
        rawPts.push({ x: cx - 12, y: base + 44 });
        rawPts.push({ x: cx - 12, y: base + 86 });
        rawPts.push({ x: cx, y: base + 90 });
      }
      rawPts.push({ x: cx, y: base + vertH });

      // Chamfer 1: down-right to (cx + jog)
      const c1_y = base + vertH;
      rawPts.push({ x: cx + jog, y: c1_y + jogH });

      // 2. Right segment at (cx + jog)
      const s2_y = c1_y + jogH;
      rawPts.push({ x: cx + jog, y: s2_y });
      rawPts.push({ x: cx + jog, y: s2_y + 40 });
      rawPts.push({ x: cx + jog + 12, y: s2_y + 44 });
      rawPts.push({ x: cx + jog + 12, y: s2_y + 86 });
      rawPts.push({ x: cx + jog, y: s2_y + 90 });
      rawPts.push({ x: cx + jog, y: s2_y + vertH });

      // Chamfer 2: down-left to cx
      const c2_y = s2_y + vertH;
      rawPts.push({ x: cx, y: c2_y + jogH });

      // 3. Center segment at cx
      const s3_y = c2_y + jogH;
      rawPts.push({ x: cx, y: s3_y });
      rawPts.push({ x: cx, y: s3_y + 40 });
      rawPts.push({ x: cx + 12, y: s3_y + 44 });
      rawPts.push({ x: cx + 12, y: s3_y + 86 });
      rawPts.push({ x: cx, y: s3_y + 90 });
      rawPts.push({ x: cx, y: s3_y + vertH });

      // Chamfer 3: down-left to (cx - jog)
      const c3_y = s3_y + vertH;
      rawPts.push({ x: cx - jog, y: c3_y + jogH });

      // 4. Left segment at (cx - jog)
      const s4_y = c3_y + jogH;
      rawPts.push({ x: cx - jog, y: s4_y });
      rawPts.push({ x: cx - jog, y: s4_y + 40 });
      rawPts.push({ x: cx - jog - 12, y: s4_y + 44 });
      rawPts.push({ x: cx - jog - 12, y: s4_y + 86 });
      rawPts.push({ x: cx - jog, y: s4_y + 90 });
      rawPts.push({ x: cx - jog, y: s4_y + vertH });

      // Chamfer 4: down-right to cx
      const c4_y = s4_y + vertH;
      rawPts.push({ x: cx, y: c4_y + jogH });
    }

    rawPts.sort((a, b) => a.y - b.y);

    // Precise viewport clipping from y = 0 to y = h
    const clippedPts: Point[] = [];
    for (let i = 0; i < rawPts.length - 1; i++) {
      const p1 = rawPts[i];
      const p2 = rawPts[i + 1];

      if (p1.y < 0 && p2.y >= 0) {
        const x0 = p1.x + ((0 - p1.y) * (p2.x - p1.x)) / (p2.y - p1.y);
        clippedPts.push({ x: x0, y: 0 });
      }
      if (p1.y >= 0 && p1.y <= h) {
        clippedPts.push(p1);
      }
      if (p1.y <= h && p2.y > h) {
        const xh = p1.x + ((h - p1.y) * (p2.x - p1.x)) / (p2.y - p1.y);
        clippedPts.push({ x: xh, y: h });
        break;
      }
    }

    if (clippedPts.length === 0) {
      clippedPts.push({ x: cx, y: 0 }, { x: cx, y: h });
    }

    const seamLineD = `M ${clippedPts[0].x.toFixed(2)} ${clippedPts[0].y.toFixed(2)} ` +
      clippedPts.slice(1).map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ");

    // Left door polygon: (0, 0) -> (seam[0].x, 0) -> along seam -> (0, h) -> close
    const leftPathD =
      `M 0 0 L ${clippedPts[0].x.toFixed(2)} 0 ` +
      clippedPts.slice(1).map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ") +
      ` L 0 ${h} Z`;

    // Right door polygon: (w, 0) -> (seam[0].x, 0) -> along seam -> (w, h) -> close
    const rightPathD =
      `M ${w} 0 L ${clippedPts[0].x.toFixed(2)} 0 ` +
      clippedPts.slice(1).map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ") +
      ` L ${w} ${h} Z`;

    return {
      leftPathD,
      rightPathD,
      seamLineD,
    };
  }, [windowSize]);

  // Handle core click trigger with slow cinematic mechanical parting motion
  const handleCircleClick = () => {
    if (isActuating) return;

    if (stage === "ready" || stage === "degraded") {
      onActivationComplete();
      return;
    }

    setIsActuating(true);
    setStage("opening");

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReducedMotion) {
      if (connected) {
        onActivationComplete();
      } else {
        setStage("degraded");
        setIsActuating(false);
      }
      return;
    }

    // Heavy hydraulic mechanical easing for slow, deliberate blast door reveal
    const heavyHydraulicEase = cubicBezier(0.72, 0, 0.20, 1);
    const latchEase = cubicBezier(0.22, 1, 0.36, 1);

    const tl = createTimeline({
      onComplete: () => {
        if (connected) {
          setStage("ready");
          onActivationComplete();
        } else {
          setStage("degraded");
          setIsActuating(false);
        }
      },
    });

    // 1. Core disc mechanical 90-degree unlatching rotation (500ms)
    if (coreDiscRef.current) {
      tl.add(coreDiscRef.current, {
        rotate: 90,
        duration: 500,
        ease: latchEase,
      });
    }

    // 2. Slow, clean parting of dual blast doors (2200ms)
    if (leftDoorRef.current) {
      tl.add(
        leftDoorRef.current,
        {
          translateX: ["0%", "-100%"],
          duration: 2200,
          ease: heavyHydraulicEase,
        },
        "+=50"
      );
    }

    if (rightDoorRef.current) {
      tl.add(
        rightDoorRef.current,
        {
          translateX: ["0%", "100%"],
          duration: 2200,
          ease: heavyHydraulicEase,
        },
        "-=2200" // Synchronous parting
      );
    }

    // 3. Core dissolves gracefully as the home workspace is revealed
    if (coreContainerRef.current) {
      tl.add(
        coreContainerRef.current,
        {
          opacity: [1, 0],
          scale: [1, 0.78],
          duration: 1400,
          ease: "outQuad",
        },
        "-=1800"
      );
    }
  };

  // Keyboard accessibility
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        handleCircleClick();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  });

  return (
    <div
      role="region"
      aria-label="Application Activation Blast Doors"
      className="fixed inset-0 z-50 overflow-hidden select-none"
    >
      {/* ========================================================================= */}
      {/* 1. LEFT BULKHEAD DOOR PANEL (Clean Matte Finish, Zero Clutter)             */}
      {/* ========================================================================= */}
      <div
        ref={leftDoorRef}
        className="fixed inset-0 z-10 pointer-events-none will-change-transform"
      >
        <svg
          width={windowSize.width}
          height={windowSize.height}
          viewBox={`0 0 ${windowSize.width} ${windowSize.height}`}
          className="w-full h-full block"
        >
          {/* Solid Left Shutter Surface */}
          <path d={seamGeometry.leftPathD} fill="#0b0d11" />

          {/* Clean Precision Seam Cut Line: Defined channel + crisp gold seam */}
          <path
            d={seamGeometry.seamLineD}
            fill="none"
            stroke="#161b24"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d={seamGeometry.seamLineD}
            fill="none"
            stroke="#ffd700"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>

      {/* ========================================================================= */}
      {/* 2. RIGHT BULKHEAD DOOR PANEL (Clean Matte Finish, Zero Clutter)            */}
      {/* ========================================================================= */}
      <div
        ref={rightDoorRef}
        className="fixed inset-0 z-10 pointer-events-none will-change-transform"
      >
        <svg
          width={windowSize.width}
          height={windowSize.height}
          viewBox={`0 0 ${windowSize.width} ${windowSize.height}`}
          className="w-full h-full block"
        >
          {/* Solid Right Shutter Surface */}
          <path d={seamGeometry.rightPathD} fill="#0b0d11" />

          {/* Clean Precision Seam Cut Line: Defined channel + crisp gold seam */}
          <path
            d={seamGeometry.seamLineD}
            fill="none"
            stroke="#161b24"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d={seamGeometry.seamLineD}
            fill="none"
            stroke="#ffd700"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>

      {/* ========================================================================= */}
      {/* 3. CENTER AI CORE (Clean Precision, Compact, Zero Glow)                    */}
      {/* ========================================================================= */}
      <div
        ref={coreContainerRef}
        className="fixed inset-0 z-30 flex items-center justify-center pointer-events-none will-change-transform"
      >
        <button
          type="button"
          onClick={handleCircleClick}
          disabled={isActuating && stage !== "degraded" && stage !== "ready"}
          aria-label="Activate Poiesis Core"
          className="relative pointer-events-auto rounded-full flex items-center justify-center cursor-pointer focus:outline-none focus:ring-2 focus:ring-p-signal/60 transition-none"
        >
          {/* Mechanical Circular Core Housing - Compact, Clean, Crisp */}
          <div
            ref={coreDiscRef}
            className="w-28 h-28 sm:w-32 sm:h-32 flex items-center justify-center will-change-transform"
          >
            <svg
              viewBox="0 0 160 160"
              className="w-full h-full"
            >
              {/* Grounded Solid Void Backing Hub */}
              <circle
                cx="80"
                cy="80"
                r="74"
                fill="#0b0d11"
                stroke="#1f242d"
                strokeWidth="2"
              />

              {/* Outer clean chassis ring */}
              <circle
                cx="80"
                cy="80"
                r="64"
                fill="none"
                stroke="#2a3342"
                strokeWidth="1.5"
              />

              {/* Hexagonal mechanical aperture */}
              <polygon
                points="80,44 111,62 111,98 80,116 49,98 49,62"
                fill="#12151b"
                stroke="#374151"
                strokeWidth="1.5"
              />

              {/* Crisp Flat Matte Iris (Zero Glow, Pure Solid Signal Gold) */}
              <circle
                cx="80"
                cy="80"
                r="18"
                fill="#ffd700"
                fillOpacity="0.95"
              />

              {/* Core center focal dot */}
              <circle cx="80" cy="80" r="4.5" fill="#0b0d11" />
            </svg>
          </div>
        </button>

        {/* Offline / Degraded Fallback Controls only if backend cannot be reached */}
        {stage === "degraded" && (
          <div className="absolute -bottom-20 pointer-events-auto flex items-center space-x-3 animate-in fade-in">
            <button
              type="button"
              onClick={onRetryConnection}
              className="p-2.5 rounded-xl bg-p-graphite border border-p-border hover:border-p-signal text-p-signal transition cursor-pointer"
              title="Retry Connection"
              aria-label="Retry connection"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={onActivationComplete}
              className="px-4 py-2 rounded-xl bg-p-signal text-p-void font-bold text-xs uppercase tracking-wider flex items-center space-x-1 hover:brightness-110 transition cursor-pointer"
              aria-label="Continue Offline"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}



