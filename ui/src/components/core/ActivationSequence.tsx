import { useState, useEffect, useRef, useMemo } from "react";
import { createTimeline, cubicBezier } from "animejs";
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
  onRetryConnection?: () => void;
}

interface Point {
  x: number;
  y: number;
}

// =========================================================================
// PROCEDURAL WEB AUDIO SYNTHESIS FOR SCI-FI ACTIVATION & PARTING
// =========================================================================

// 1. Initial opening sound: Pneumatic pressure seal release and electronic latch click
function playOpeningSound(audioCtx: AudioContext) {
  try {
    const now = audioCtx.currentTime;

    // Pneumatic seal decompression hiss (filtered white noise)
    const bufferSize = Math.floor(audioCtx.sampleRate * 0.45);
    const noiseBuffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
    const output = noiseBuffer.getChannelData(0);
    for (let i = 0; i < bufferSize; i++) {
      output[i] = Math.random() * 2 - 1;
    }

    const whiteNoise = audioCtx.createBufferSource();
    whiteNoise.buffer = noiseBuffer;

    const noiseFilter = audioCtx.createBiquadFilter();
    noiseFilter.type = "bandpass";
    noiseFilter.Q.setValueAtTime(3.0, now);
    noiseFilter.frequency.setValueAtTime(1800, now);
    noiseFilter.frequency.exponentialRampToValueAtTime(360, now + 0.42);

    const noiseGain = audioCtx.createGain();
    noiseGain.gain.setValueAtTime(0.01, now);
    noiseGain.gain.linearRampToValueAtTime(0.28, now + 0.04);
    noiseGain.gain.exponentialRampToValueAtTime(0.001, now + 0.44);

    whiteNoise.connect(noiseFilter);
    noiseFilter.connect(noiseGain);
    noiseGain.connect(audioCtx.destination);
    whiteNoise.start(now);
    whiteNoise.stop(now + 0.45);

    // Resonant mechanical pressure valve thud
    const thudOsc = audioCtx.createOscillator();
    const thudGain = audioCtx.createGain();
    thudOsc.type = "sine";
    thudOsc.frequency.setValueAtTime(220, now);
    thudOsc.frequency.exponentialRampToValueAtTime(55, now + 0.15);
    thudGain.gain.setValueAtTime(0.35, now);
    thudGain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
    thudOsc.connect(thudGain);
    thudGain.connect(audioCtx.destination);
    thudOsc.start(now);
    thudOsc.stop(now + 0.16);
  } catch (err) {
    console.debug("Opening audio synthesis error:", err);
  }
}

// 2. Mechanical disc rotation sound: Servo motor gear whir + lock snap clack
function playMechanicalRotationSound(audioCtx: AudioContext) {
  try {
    const now = audioCtx.currentTime;

    // Heavy servo motor rotation whir (frequency ramp with low-pass filter)
    const servoOsc = audioCtx.createOscillator();
    const servoFilter = audioCtx.createBiquadFilter();
    const servoGain = audioCtx.createGain();

    servoOsc.type = "sawtooth";
    servoOsc.frequency.setValueAtTime(180, now);
    servoOsc.frequency.linearRampToValueAtTime(340, now + 0.4);
    servoOsc.frequency.exponentialRampToValueAtTime(220, now + 0.78);

    servoFilter.type = "lowpass";
    servoFilter.frequency.setValueAtTime(650, now);
    servoFilter.frequency.linearRampToValueAtTime(1100, now + 0.4);
    servoFilter.frequency.linearRampToValueAtTime(600, now + 0.78);

    servoGain.gain.setValueAtTime(0.01, now);
    servoGain.gain.linearRampToValueAtTime(0.2, now + 0.08);
    servoGain.gain.setValueAtTime(0.2, now + 0.6);
    servoGain.gain.exponentialRampToValueAtTime(0.001, now + 0.8);

    servoOsc.connect(servoFilter);
    servoFilter.connect(servoGain);
    servoGain.connect(audioCtx.destination);
    servoOsc.start(now);
    servoOsc.stop(now + 0.82);

    // Final mechanical lock snap clack at 0.78s
    const clackTime = now + 0.78;
    const clackOsc = audioCtx.createOscillator();
    const clackGain = audioCtx.createGain();
    clackOsc.type = "square";
    clackOsc.frequency.setValueAtTime(850, clackTime);
    clackOsc.frequency.exponentialRampToValueAtTime(120, clackTime + 0.06);
    clackGain.gain.setValueAtTime(0.25, clackTime);
    clackGain.gain.exponentialRampToValueAtTime(0.001, clackTime + 0.07);
    clackOsc.connect(clackGain);
    clackGain.connect(audioCtx.destination);
    clackOsc.start(clackTime);
    clackOsc.stop(clackTime + 0.08);
  } catch (err) {
    console.debug("Rotation audio synthesis error:", err);
  }
}

// 3. Heavy hydraulic sub-bass drone during slow blast door parting
function playHydraulicPartingSound(audioCtx: AudioContext, durationSec: number = 2.8) {
  try {
    const now = audioCtx.currentTime;

    const droneOsc1 = audioCtx.createOscillator();
    const droneOsc2 = audioCtx.createOscillator();
    const droneFilter = audioCtx.createBiquadFilter();
    const droneGain = audioCtx.createGain();

    droneOsc1.type = "sine";
    droneOsc1.frequency.setValueAtTime(54, now);

    droneOsc2.type = "triangle";
    droneOsc2.frequency.setValueAtTime(57, now); // 3Hz beating

    droneFilter.type = "lowpass";
    droneFilter.frequency.setValueAtTime(140, now);

    droneGain.gain.setValueAtTime(0.01, now);
    droneGain.gain.linearRampToValueAtTime(0.25, now + 0.25);
    // Hold sustained during door slide
    droneGain.gain.setValueAtTime(0.25, now + durationSec - 0.5);
    droneGain.gain.exponentialRampToValueAtTime(0.001, now + durationSec);

    droneOsc1.connect(droneFilter);
    droneOsc2.connect(droneFilter);
    droneFilter.connect(droneGain);
    droneGain.connect(audioCtx.destination);

    droneOsc1.start(now);
    droneOsc2.start(now);
    droneOsc1.stop(now + durationSec + 0.05);
    droneOsc2.stop(now + durationSec + 0.05);
  } catch (err) {
    console.debug("Hydraulic audio synthesis error:", err);
  }
}

export function ActivationSequence({
  connected,
  onActivationComplete,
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
  const audioCtxRef = useRef<AudioContext | null>(null);
  const soundTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  // Teardown audio context and scheduled timers on unmount to prevent leaks
  useEffect(() => {
    return () => {
      soundTimersRef.current.forEach(clearTimeout);
      if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
        audioCtxRef.current.close().catch(() => {});
      }
    };
  }, []);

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

  // Compute the clean mechanical interlocking dividing line geometry and armored outer frame
  const seamGeometry = useMemo(() => {
    const { width: w, height: h } = windowSize;
    const cx = w / 2;
    const cy = h / 2;

    // =========================================================================
    // SCI-FI HUD BLAST FRAME BORDER FROM _ (1).jpeg (Option A: Contained Seam)
    // =========================================================================
    const padX = Math.max(28, w * 0.035);
    const padY = Math.max(24, h * 0.035);
    const xMin = padX;
    const xMax = w - padX;
    const yMin = padY;
    const yMax = h - padY;

    // Top canopy notch and bottom docking latches
    const topNotchW = Math.min(220, (cx - xMin) * 0.6);
    const topDrop = 34;
    const yTopLatch = yMin + topDrop;
    const yBottomLatch = yMax + 14;

    // =========================================================================
    // BALANCED INTERIOR SEAM: Symmetrical Straight Lead-In & Straight Lead-Out
    // =========================================================================
    const interiorPts: Point[] = [];
    const topSpan = (cy - 65) - yTopLatch;
    const botSpan = yBottomLatch - (cy + 65);
    const jog = 50;
    const jogH = 46;

    // 1. Straight vertical lead-in from top latch
    interiorPts.push({ x: cx, y: yTopLatch });
    const topStraightEnd = yTopLatch + Math.max(50, topSpan * 0.22);
    interiorPts.push({ x: cx, y: topStraightEnd });

    // 2. Upper jog module (above Core): jog right, vertical with keyway lug, jog back to center
    interiorPts.push({ x: cx + jog, y: topStraightEnd + jogH });
    const topRunMid = (topStraightEnd + jogH + cy - 65 - jogH) / 2;
    interiorPts.push({ x: cx + jog, y: topRunMid - 20 });
    interiorPts.push({ x: cx + jog + 12, y: topRunMid - 16 });
    interiorPts.push({ x: cx + jog + 12, y: topRunMid + 16 });
    interiorPts.push({ x: cx + jog, y: topRunMid + 20 });
    interiorPts.push({ x: cx + jog, y: cy - 65 - jogH });
    interiorPts.push({ x: cx, y: cy - 65 });

    // 3. Pure cardinal vertical segment through the central AI Core
    interiorPts.push({ x: cx, y: cy + 65 });

    // 4. Lower jog module (below Core): jog left, vertical with keyway lug, jog back to center
    const botStraightStart = yBottomLatch - Math.max(50, botSpan * 0.22);
    interiorPts.push({ x: cx - jog, y: cy + 65 + jogH });
    const botRunMid = (cy + 65 + jogH + botStraightStart - jogH) / 2;
    interiorPts.push({ x: cx - jog, y: botRunMid - 20 });
    interiorPts.push({ x: cx - jog - 12, y: botRunMid - 16 });
    interiorPts.push({ x: cx - jog - 12, y: botRunMid + 16 });
    interiorPts.push({ x: cx - jog, y: botRunMid + 20 });
    interiorPts.push({ x: cx - jog, y: botStraightStart - jogH });
    interiorPts.push({ x: cx, y: botStraightStart });

    // 5. Straight vertical lead-out into bottom latch (identically matching the top)
    interiorPts.push({ x: cx, y: yBottomLatch });

    // Yellow energy seam line: STRICTLY contained between top and bottom latches
    const seamLineD = `M ${interiorPts[0].x.toFixed(2)} ${interiorPts[0].y.toFixed(2)} ` +
      interiorPts.slice(1).map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ");

    // Full physical partition boundary from screen top (y=0) to bottom (y=h)
    // Outside the frame (above yTopLatch and below yBottomLatch), the split is a clean vertical centerline
    const fullSplitPts: Point[] = [
      { x: cx, y: 0 },
      ...interiorPts,
      { x: cx, y: h },
    ];

    // Left door polygon: covers left half and strictly adheres to fullSplitPts
    const leftPathD =
      `M 0 0 L ${cx} 0 ` +
      fullSplitPts.map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ") +
      ` L 0 ${h} Z`;

    // Right door polygon: covers right half and strictly adheres to fullSplitPts
    const rightPathD =
      `M ${w} 0 L ${cx} 0 ` +
      fullSplitPts.map((p) => `L ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ") +
      ` L ${w} ${h} Z`;

    // Left frame outer contour path: Meets seamlessly at (cx, yBottomLatch)
    const leftFrameOuterD = [
      `M ${cx} ${yTopLatch}`,
      `L ${cx - topNotchW * 0.55} ${yTopLatch}`,
      `L ${cx - topNotchW} ${yMin}`,
      `L ${xMin + 38} ${yMin}`,
      `L ${xMin} ${yMin + 38}`,
      `L ${xMin} ${yMax - 250}`,
      `L ${xMin - 16} ${yMax - 234}`,
      `L ${xMin - 16} ${yMax - 110}`,
      `L ${xMin} ${yMax - 94}`,
      `L ${xMin} ${yMax - 42}`,
      `L ${xMin - 12} ${yMax - 20}`,
      `L ${xMin - 12} ${yMax}`,
      `L ${xMin + 42} ${yMax}`,
      `L ${cx - 70} ${yMax}`,
      `L ${cx - 40} ${yBottomLatch}`,
      `L ${cx} ${yBottomLatch}`,
    ].join(" ");

    // Left frame inner parallel hairline path
    const ins = 8;
    const leftFrameInnerD = [
      `M ${cx} ${yTopLatch + ins}`,
      `L ${cx - topNotchW * 0.55} ${yTopLatch + ins}`,
      `L ${cx - topNotchW - ins * 0.5} ${yMin + ins}`,
      `L ${xMin + 38 + ins * 0.5} ${yMin + ins}`,
      `L ${xMin + ins} ${yMin + 38 + ins * 0.5}`,
      `L ${xMin + ins} ${yMax - 250 - ins}`,
      `L ${xMin + ins} ${yMax - 42 - ins}`,
      `L ${xMin + 42 + ins} ${yMax - ins}`,
      `L ${cx - 70 - ins} ${yMax - ins}`,
      `L ${cx - 40} ${yBottomLatch - ins}`,
      `L ${cx} ${yBottomLatch - ins}`,
    ].join(" ");

    // Right frame outer contour path: Symmetrical match meeting at (cx, yBottomLatch)
    const rightFrameOuterD = [
      `M ${cx} ${yTopLatch}`,
      `L ${cx + topNotchW * 0.55} ${yTopLatch}`,
      `L ${cx + topNotchW} ${yMin}`,
      `L ${xMax - 38} ${yMin}`,
      `L ${xMax} ${yMin + 38}`,
      `L ${xMax} ${yMax - 250}`,
      `L ${xMax + 16} ${yMax - 234}`,
      `L ${xMax + 16} ${yMax - 110}`,
      `L ${xMax} ${yMax - 94}`,
      `L ${xMax} ${yMax - 42}`,
      `L ${xMax + 12} ${yMax - 20}`,
      `L ${xMax + 12} ${yMax}`,
      `L ${xMax - 42} ${yMax}`,
      `L ${cx + 70} ${yMax}`,
      `L ${cx + 40} ${yBottomLatch}`,
      `L ${cx} ${yBottomLatch}`,
    ].join(" ");

    // Right frame inner parallel hairline path
    const rightFrameInnerD = [
      `M ${cx} ${yTopLatch + ins}`,
      `L ${cx + topNotchW * 0.55} ${yTopLatch + ins}`,
      `L ${cx + topNotchW + ins * 0.5} ${yMin + ins}`,
      `L ${xMax - 38 - ins * 0.5} ${yMin + ins}`,
      `L ${xMax - ins} ${yMin + 38 + ins * 0.5}`,
      `L ${xMax - ins} ${yMax - 250 - ins}`,
      `L ${xMax - ins} ${yMax - 42 - ins}`,
      `L ${xMax - 42 - ins} ${yMax - ins}`,
      `L ${cx + 70 + ins} ${yMax - ins}`,
      `L ${cx + 40} ${yBottomLatch - ins}`,
      `L ${cx} ${yBottomLatch - ins}`,
    ].join(" ");

    // Thick filled armor polygon blocks from _ (1).jpeg:
    // 1. Top Canopy Left Armor Wedge
    const topLeftWedgeD = [
      `M ${cx - topNotchW - 14} ${yMin}`,
      `L ${cx - topNotchW * 0.55} ${yMin + topDrop}`,
      `L ${cx - topNotchW * 0.45} ${yMin + topDrop}`,
      `L ${cx - topNotchW + 6} ${yMin}`,
      `Z`,
    ].join(" ");

    // 2. Top Canopy Right Armor Wedge
    const topRightWedgeD = [
      `M ${cx + topNotchW + 14} ${yMin}`,
      `L ${cx + topNotchW * 0.55} ${yMin + topDrop}`,
      `L ${cx + topNotchW * 0.45} ${yMin + topDrop}`,
      `L ${cx + topNotchW - 6} ${yMin}`,
      `Z`,
    ].join(" ");

    // 3. Bottom Corner Armor Footing Blocks
    const bottomLeftFootD = [
      `M ${xMin} ${yMax - 38}`,
      `L ${xMin - 12} ${yMax - 20}`,
      `L ${xMin - 12} ${yMax}`,
      `L ${xMin + 36} ${yMax}`,
      `L ${xMin} ${yMax - 14}`,
      `Z`,
    ].join(" ");

    const bottomRightFootD = [
      `M ${xMax} ${yMax - 38}`,
      `L ${xMax + 12} ${yMax - 20}`,
      `L ${xMax + 12} ${yMax}`,
      `L ${xMax - 36} ${yMax}`,
      `L ${xMax} ${yMax - 14}`,
      `Z`,
    ].join(" ");

    // 4. Stepped Lateral Armor Brackets
    const leftBracketD = [
      `M ${xMin} ${yMax - 250}`,
      `L ${xMin - 16} ${yMax - 234}`,
      `L ${xMin - 16} ${yMax - 110}`,
      `L ${xMin} ${yMax - 94}`,
      `Z`,
    ].join(" ");

    const rightBracketD = [
      `M ${xMax} ${yMax - 250}`,
      `L ${xMax + 16} ${yMax - 234}`,
      `L ${xMax + 16} ${yMax - 110}`,
      `L ${xMax} ${yMax - 94}`,
      `Z`,
    ].join(" ");

    // 5. Diagonal Vent / Hazard Louvers from _ (1).jpeg (Thick Slanted Stripes)
    const leftTopVents = [0, 1, 2, 3, 4].map((i) => ({
      x1: cx - topNotchW * 0.5 + i * 20,
      y1: yMin + topDrop + 14,
      x2: cx - topNotchW * 0.5 + i * 20 - 18,
      y2: yMin + topDrop + 34,
    }));

    const rightTopVents = [0, 1, 2, 3, 4].map((i) => ({
      x1: cx + topNotchW * 0.5 - i * 20,
      y1: yMin + topDrop + 14,
      x2: cx + topNotchW * 0.5 - i * 20 + 18,
      y2: yMin + topDrop + 34,
    }));

    // Hazard stripes inside left stepped lateral bracket
    const leftHazardStripes = [0, 1, 2, 3].map((i) => ({
      x1: xMin - 13,
      y1: yMax - 220 + i * 28,
      x2: xMin - 2,
      y2: yMax - 235 + i * 28,
    }));

    // 6. Bottom Rectangular Bracket Armor Pads (Enlarged Robust Armor Boxes)
    const leftBottomPads = [0, 1, 2].map((i) => ({
      x: cx - 210 - i * 58,
      y: yMax - 20,
      w: 48,
      h: 16,
    }));

    const rightBottomPads = [0, 1, 2].map((i) => ({
      x: cx + 162 + i * 58,
      y: yMax - 20,
      w: 48,
      h: 16,
    }));

    // =========================================================================
    // CYBERPUNK HUD MODULE 1: TOP-LEFT STEPPED MODULE (ENLARGED TO FULL SCALE)
    // =========================================================================
    const tlx0 = xMin + 24;
    const tly0 = yMin + 28;
    const tlw = Math.min(540, Math.max(340, (cx - xMin) * 0.68));
    const tlh = 135;

    // Structural Background Armor Plate (Underlying Layer)
    const tlBackPlateD = [
      `M ${tlx0 - 4} ${tly0 + 24}`,
      `L ${tlx0 + 24} ${tly0 - 4}`,
      `L ${tlx0 + tlw * 0.44} ${tly0 - 4}`,
      `L ${tlx0 + tlw * 0.44 + 20} ${tly0 + 16}`,
      `L ${tlx0 + tlw * 0.54} ${tly0 + 16}`,
      `L ${tlx0 + tlw * 0.54 + 24} ${tly0 + 44}`,
      `L ${tlx0 + tlw * 0.70} ${tly0 + 44}`,
      `L ${tlx0 + tlw * 0.70 + 22} ${tly0 + 22}`,
      `L ${tlx0 + tlw - 24} ${tly0 + 22}`,
      `L ${tlx0 + tlw + 8} ${tly0 + 54}`,
      `L ${tlx0 + tlw + 8} ${tly0 + 82}`,
      `L ${tlx0 + tlw - 24} ${tly0 + 114}`,
      `L ${tlx0 + tlw * 0.64} ${tly0 + 114}`,
      `L ${tlx0 + tlw * 0.64 - 24} ${tly0 + tlh + 8}`,
      `L ${tlx0 + 20} ${tly0 + tlh + 8}`,
      `L ${tlx0 - 4} ${tly0 + tlh - 16}`,
      `Z`,
    ].join(" ");

    // Foreground Outer Plate Contour Path
    const topLeftModulePlateD = [
      `M ${tlx0} ${tly0 + 24}`,
      `L ${tlx0 + 24} ${tly0}`,
      `L ${tlx0 + tlw * 0.44} ${tly0}`,
      `L ${tlx0 + tlw * 0.44 + 18} ${tly0 + 18}`,
      `L ${tlx0 + tlw * 0.54} ${tly0 + 18}`,
      `L ${tlx0 + tlw * 0.54 + 22} ${tly0 + 40}`,
      `L ${tlx0 + tlw * 0.68} ${tly0 + 40}`,
      `L ${tlx0 + tlw * 0.68 + 20} ${tly0 + 20}`,
      `L ${tlx0 + tlw - 28} ${tly0 + 20}`,
      `L ${tlx0 + tlw} ${tly0 + 48}`,
      `L ${tlx0 + tlw} ${tly0 + 76}`,
      `L ${tlx0 + tlw - 28} ${tly0 + 104}`,
      `L ${tlx0 + tlw * 0.66} ${tly0 + 104}`,
      `L ${tlx0 + tlw * 0.66 - 22} ${tly0 + tlh}`,
      `L ${tlx0 + 24} ${tly0 + tlh}`,
      `L ${tlx0} ${tly0 + tlh - 24}`,
      `Z`,
    ].join(" ");

    // Wireframe accent line (inner hairline trace)
    const topLeftModuleWireD = [
      `M ${tlx0 + 6} ${tly0 + 26}`,
      `L ${tlx0 + 26} ${tly0 + 6}`,
      `L ${tlx0 + tlw * 0.43} ${tly0 + 6}`,
      `L ${tlx0 + tlw * 0.43 + 18} ${tly0 + 24}`,
      `L ${tlx0 + tlw * 0.53} ${tly0 + 24}`,
      `L ${tlx0 + tlw * 0.53 + 22} ${tly0 + 46}`,
      `L ${tlx0 + tlw * 0.69} ${tly0 + 46}`,
      `L ${tlx0 + tlw * 0.69 + 18} ${tly0 + 26}`,
      `L ${tlx0 + tlw - 30} ${tly0 + 26}`,
      `L ${tlx0 + tlw - 6} ${tly0 + 50}`,
      `L ${tlx0 + tlw - 6} ${tly0 + 74}`,
      `L ${tlx0 + tlw - 30} ${tly0 + 98}`,
      `L ${tlx0 + tlw * 0.65} ${tly0 + 98}`,
      `L ${tlx0 + tlw * 0.65 - 18} ${tly0 + tlh - 6}`,
      `L ${tlx0 + 26} ${tly0 + tlh - 6}`,
      `L ${tlx0 + 6} ${tly0 + tlh - 26}`,
      `Z`,
    ].join(" ");

    // 45° diagonal hatch stripes inside the square decal under the valley notch
    const tlDecalX = tlx0 + tlw * 0.74;
    const tlDecalY = tly0 + 48;
    const tlDecalSize = 24;
    const tlHatchStripes = [0, 1, 2, 3, 4, 5, 6].map((i) => ({
      x1: tlDecalX + i * 3.6,
      y1: tlDecalY + tlDecalSize,
      x2: tlDecalX + tlDecalSize,
      y2: tlDecalY + i * 3.6,
    }));

    // Focus brackets [  ] and standalone decal below top-left module
    const retX = tlx0 + 36;
    const retY = tly0 + tlh + 42;
    const retDecalX = retX + 118;
    const retDecalY = retY + 22;
    const retDecalSize = 22;
    const retHatchStripes = [0, 1, 2, 3, 4, 5].map((i) => ({
      x1: retDecalX + i * 3.6,
      y1: retDecalY + retDecalSize,
      x2: retDecalX + retDecalSize,
      y2: retDecalY + i * 3.6,
    }));

    // Center-left vertical hatched pill (shifted down away from top canopy vents)
    const pillX = cx - 80;
    const pillY = yMin + 110;
    const pillW = 20;
    const pillH = 110;
    const pillHatchStripes = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => ({
      x1: pillX + 2,
      y1: pillY + 16 + i * 11,
      x2: pillX + pillW - 2,
      y2: pillY + 4 + i * 11,
    }));

    // Technical vertical demarcation ruler (balanced in lower-left quadrant, zero text)
    const rulerX = tlx0 + 195;
    const rulerY1 = cy + 40;
    const rulerY2 = yMax - 90;

    // Bottom-left ↗ arrow badge and horizontal 45° hatched track
    const arrowX = tlx0 + 12;
    const arrowY = yMax - 82;
    const arrowSize = 34;
    const gaugeTrackX = arrowX + 44;
    const gaugeTrackY = arrowY + 6;
    const gaugeTrackW = 110;
    const gaugeTrackH = 22;
    const gaugeHatchStripes = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => ({
      x1: gaugeTrackX + i * 10,
      y1: gaugeTrackY + gaugeTrackH,
      x2: gaugeTrackX + i * 10 + 10,
      y2: gaugeTrackY,
    }));

    // Bottom 5 tilted 45° calibration hashes
    const hashX = tlx0 + 220;
    const hashY = yMax - 48;
    const bottomHashes = [0, 1, 2, 3, 4].map((i) => ({
      x1: hashX + i * 16,
      y1: hashY,
      x2: hashX + i * 16 + 8,
      y2: hashY - 8,
    }));

    // =========================================================================
    // CYBERPUNK HUD MODULE 2: RIGHT DOOR (TABS, PLATES, MASSIVE DIAGONAL APPARATUS)
    // =========================================================================
    // 1. Top-Right 3 Modular Chamfered Status Tabs
    const trx0 = xMax - 290;
    const try0 = yMin + 28;
    const tabW = 68;
    const tabH = 34;
    const tabGap = 12;

    const rightTabs = [0, 1, 2].map((idx) => {
      const tx = trx0 + idx * (tabW + tabGap);
      const ty = try0;
      // 45° chamfered bottom-right corner path
      const pathD = [
        `M ${tx} ${ty}`,
        `H ${tx + tabW}`,
        `V ${ty + tabH - 10}`,
        `L ${tx + tabW - 10} ${ty + tabH}`,
        `H ${tx}`,
        `Z`,
      ].join(" ");
      return { tx, ty, pathD, idx };
    });

    // Hatched decal under Tab 1
    const tabDecalX = trx0;
    const tabDecalY = try0 + tabH + 8;
    const tabDecalSize = 16;
    const tabDecalHatch = [0, 1, 2, 3, 4].map((i) => ({
      x1: tabDecalX + i * 3.5,
      y1: tabDecalY + tabDecalSize,
      x2: tabDecalX + tabDecalSize,
      y2: tabDecalY + i * 3.5,
    }));

    // 4 status dots beneath tabs (strictly aligned with tabs)
    const statusDots = [0, 1, 2, 3].map((i) => ({
      x: trx0 + 12 + i * 72,
      y: try0 + 44,
    }));

    // 2. Upper-Right Faceted Background Armor Plate (Zero text)
    const plate2X = xMax - 230;
    const plate2Y = yMin + 96;
    const plate2W = 190;
    const plate2H = 80;
    const plate2D = [
      `M ${plate2X + 36} ${plate2Y}`,
      `H ${plate2X + plate2W - 20}`,
      `L ${plate2X + plate2W} ${plate2Y + 20}`,
      `V ${plate2Y + plate2H - 20}`,
      `L ${plate2X + plate2W - 20} ${plate2Y + plate2H}`,
      `H ${plate2X + 50}`,
      `L ${plate2X} ${plate2Y + 50}`,
      `L ${plate2X + 36} ${plate2Y}`,
      `Z`,
    ].join(" ");

    // Hatched square decal near plate 2
    const plate2DecalX = plate2X - 28;
    const plate2DecalY = plate2Y + 20;
    const plate2DecalSize = 18;
    const plate2Hatch = [0, 1, 2, 3, 4].map((i) => ({
      x1: plate2DecalX + i * 3.5,
      y1: plate2DecalY + plate2DecalSize,
      x2: plate2DecalX + plate2DecalSize,
      y2: plate2DecalY + i * 3.5,
    }));

    // 3. Redesigned Bottom-Right Corner Box Module (Inside HUD Border, Zero Claws/Hooks)
    const brBoxW = 270;
    const brBoxH = 175;
    const brBoxX = xMax - brBoxW - 24;
    const brBoxY = yMax - brBoxH - 36;

    // Clean structural plate contour (45° chamfers on all 4 corners + top tech notch)
    const brBoxPlateD = [
      `M ${brBoxX} ${brBoxY + 28}`,
      `L ${brBoxX + 28} ${brBoxY}`,
      `L ${brBoxX + brBoxW * 0.42} ${brBoxY}`,
      `L ${brBoxX + brBoxW * 0.42 + 14} ${brBoxY + 14}`,
      `L ${brBoxX + brBoxW * 0.62} ${brBoxY + 14}`,
      `L ${brBoxX + brBoxW * 0.62 + 14} ${brBoxY}`,
      `L ${brBoxX + brBoxW - 24} ${brBoxY}`,
      `L ${brBoxX + brBoxW} ${brBoxY + 24}`,
      `L ${brBoxX + brBoxW} ${brBoxY + brBoxH - 28}`,
      `L ${brBoxX + brBoxW - 28} ${brBoxY + brBoxH}`,
      `L ${brBoxX + 24} ${brBoxY + brBoxH}`,
      `L ${brBoxX} ${brBoxY + brBoxH - 24}`,
      `Z`,
    ].join(" ");

    // Inner precision wireframe trace (6px inset)
    const brBoxWireD = [
      `M ${brBoxX + 6} ${brBoxY + 30}`,
      `L ${brBoxX + 30} ${brBoxY + 6}`,
      `L ${brBoxX + brBoxW * 0.42 + 2} ${brBoxY + 6}`,
      `L ${brBoxX + brBoxW * 0.42 + 14} ${brBoxY + 18}`,
      `L ${brBoxX + brBoxW * 0.62} ${brBoxY + 18}`,
      `L ${brBoxX + brBoxW * 0.62 + 12} ${brBoxY + 6}`,
      `L ${brBoxX + brBoxW - 26} ${brBoxY + 6}`,
      `L ${brBoxX + brBoxW - 6} ${brBoxY + 26}`,
      `L ${brBoxX + brBoxW - 6} ${brBoxY + brBoxH - 30}`,
      `L ${brBoxX + brBoxW - 30} ${brBoxY + brBoxH - 6}`,
      `L ${brBoxX + 26} ${brBoxY + brBoxH - 6}`,
      `L ${brBoxX + 6} ${brBoxY + brBoxH - 26}`,
      `Z`,
    ].join(" ");

    // 45° diagonal-hatched square badge inside the box module
    const brBoxDecalX = brBoxX + brBoxW - 56;
    const brBoxDecalY = brBoxY + 32;
    const brBoxDecalSize = 26;
    const brBoxHatchStripes = [0, 1, 2, 3, 4, 5, 6].map((i) => ({
      x1: brBoxDecalX + i * 3.7,
      y1: brBoxDecalY + brBoxDecalSize,
      x2: brBoxDecalX + brBoxDecalSize,
      y2: brBoxDecalY + i * 3.7,
    }));

    // Horizontal 45° gauge / calibration track inside bottom of box module
    const brGaugeX = brBoxX + 26;
    const brGaugeY = brBoxY + brBoxH - 42;
    const brGaugeW = 120;
    const brGaugeH = 22;
    const brGaugeHatchStripes = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => ({
      x1: brGaugeX + i * 11,
      y1: brGaugeY + brGaugeH,
      x2: brGaugeX + i * 11 + 10,
      y2: brGaugeY,
    }));

    return {
      cx,
      yTopLatch,
      yBottomLatch,
      leftPathD,
      rightPathD,
      seamLineD,
      leftFrameOuterD,
      leftFrameInnerD,
      rightFrameOuterD,
      rightFrameInnerD,
      topLeftWedgeD,
      topRightWedgeD,
      bottomLeftFootD,
      bottomRightFootD,
      leftBracketD,
      rightBracketD,
      leftTopVents,
      rightTopVents,
      leftHazardStripes,
      leftBottomPads,
      rightBottomPads,
      // Left Door Comprehensive Geometry
      tlBackPlateD,
      topLeftModulePlateD,
      topLeftModuleWireD,
      tlDecalX,
      tlDecalY,
      tlDecalSize,
      tlHatchStripes,
      tlx0,
      tly0,
      tlw,
      tlh,
      retX,
      retY,
      retDecalX,
      retDecalY,
      retDecalSize,
      retHatchStripes,
      pillX,
      pillY,
      pillW,
      pillH,
      pillHatchStripes,
      rulerX,
      rulerY1,
      rulerY2,
      arrowX,
      arrowY,
      arrowSize,
      gaugeTrackX,
      gaugeTrackY,
      gaugeTrackW,
      gaugeTrackH,
      gaugeHatchStripes,
      bottomHashes,
      // Right Door Comprehensive Geometry
      rightTabs,
      tabDecalX,
      tabDecalY,
      tabDecalSize,
      tabDecalHatch,
      statusDots,
      plate2D,
      plate2DecalX,
      plate2DecalY,
      plate2DecalSize,
      plate2Hatch,
      brBoxPlateD,
      brBoxWireD,
      brBoxDecalX,
      brBoxDecalY,
      brBoxDecalSize,
      brBoxHatchStripes,
      brGaugeX,
      brGaugeY,
      brGaugeW,
      brGaugeH,
      brGaugeHatchStripes,
      brBoxX,
      brBoxY,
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
      setStage(connected ? "ready" : "degraded");
      onActivationComplete();
      return;
    }

    // 1. Initialize procedural Web Audio API context on user gesture
    const AudioContextClass =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;

    if (AudioContextClass) {
      try {
        if (!audioCtxRef.current || audioCtxRef.current.state === "closed") {
          audioCtxRef.current = new AudioContextClass();
        } else if (audioCtxRef.current.state === "suspended") {
          audioCtxRef.current.resume().catch(() => {});
        }
        // PHASE 1: Opening sound plays FIRST immediately on click before circle rotates
        playOpeningSound(audioCtxRef.current);
      } catch (err) {
        console.debug("AudioContext init error:", err);
      }
    }

    const timers: ReturnType<typeof setTimeout>[] = [];

    // PHASE 2: Mechanical rotation servo whir starts at 400ms when circle begins spinning
    timers.push(
      setTimeout(() => {
        if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
          playMechanicalRotationSound(audioCtxRef.current);
        }
      }, 400)
    );

    // PHASE 3: Deep hydraulic sub-bass drone starts at 1300ms as blast doors begin parting
    timers.push(
      setTimeout(() => {
        if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
          playHydraulicPartingSound(audioCtxRef.current, 2.8);
        }
      }, 1300)
    );

    soundTimersRef.current = timers;

    // Heavy hydraulic mechanical easing for slow, deliberate blast door reveal
    const heavyHydraulicEase = cubicBezier(0.72, 0, 0.20, 1);
    const latchEase = cubicBezier(0.25, 1, 0.35, 1);

    const tl = createTimeline({
      onComplete: () => {
        setStage(connected ? "ready" : "degraded");
        onActivationComplete();
        if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
          audioCtxRef.current.close().catch(() => {});
        }
      },
    });

    // 1. Core disc mechanical 360-degree unlatching rotation (800ms, starting after 400ms opening sound)
    if (coreDiscRef.current) {
      tl.add(
        coreDiscRef.current,
        {
          rotate: 360,
          duration: 800,
          ease: latchEase,
        },
        "+=400"
      );
    }

    // 2. Slow, clean parting of dual blast doors (2800ms with 100ms post-latch pause)
    if (leftDoorRef.current) {
      tl.add(
        leftDoorRef.current,
        {
          translateX: ["0%", "-100%"],
          duration: 2800,
          ease: heavyHydraulicEase,
        },
        "+=100"
      );
    }

    if (rightDoorRef.current) {
      tl.add(
        rightDoorRef.current,
        {
          translateX: ["0%", "100%"],
          duration: 2800,
          ease: heavyHydraulicEase,
        },
        "-=2800" // Synchronous parting
      );
    }

    // 3. Center AI Core rides along with the left blast door without fading
    if (coreContainerRef.current) {
      tl.add(
        coreContainerRef.current,
        {
          translateX: ["0%", "-100%"],
          duration: 2800,
          ease: heavyHydraulicEase,
        },
        "-=2800" // Lockstep synchronization with left door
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
      className={`fixed inset-0 z-50 overflow-hidden select-none ${
        isActuating ? "pointer-events-none" : ""
      }`}
    >
      {/* ========================================================================= */}
      {/* 1. LEFT BULKHEAD DOOR PANEL (With Sci-Fi HUD Armor Frame from _ (1).jpeg)   */}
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

          {/* ==================== SCI-FI HUD FRAME (LEFT HALF) ==================== */}
          {/* Outer Main Contour (with 45° chamfers, top notch, stepped bracket) */}
          <path
            d={seamGeometry.leftFrameOuterD}
            fill="none"
            stroke="#1e2736"
            strokeWidth="3"
            strokeLinejoin="miter"
          />

          {/* Inner Parallel Hairline Track */}
          <path
            d={seamGeometry.leftFrameInnerD}
            fill="none"
            stroke="#151c27"
            strokeWidth="1.2"
            strokeLinejoin="miter"
          />

          {/* Thick Solid Armor Wedges & Blocks (Maintained Width from _ (1).jpeg) */}
          {/* 1. Top Canopy Notch Filled Armor Wedge */}
          <path
            d={seamGeometry.topLeftWedgeD}
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 2. Bottom-Left Corner Armor Footing Block */}
          <path
            d={seamGeometry.bottomLeftFootD}
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 3. Stepped Lateral Armor Bracket */}
          <path
            d={seamGeometry.leftBracketD}
            fill="#131924"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 4. Diagonal Vent Louvers below Top Notch (Thick Bold Stripes) */}
          {seamGeometry.leftTopVents.map((v, i) => (
            <line
              key={`ltv-${i}`}
              x1={v.x1}
              y1={v.y1}
              x2={v.x2}
              y2={v.y2}
              stroke="#ffd700"
              strokeWidth="6"
              strokeLinecap="round"
              opacity="1"
            />
          ))}

          {/* 5. Diagonal Hazard Stripes inside Stepped Lateral Bracket */}
          {seamGeometry.leftHazardStripes.map((s, i) => (
            <line
              key={`lhs-${i}`}
              x1={s.x1}
              y1={s.y1}
              x2={s.x2}
              y2={s.y2}
              stroke="#ffd700"
              strokeWidth="3.5"
              strokeLinecap="round"
              opacity="0.85"
            />
          ))}

          {/* 6. Bottom Rectangular Bracket Armor Pads (Enlarged) */}
          {seamGeometry.leftBottomPads.map((p, i) => (
            <g key={`lbp-${i}`}>
              <rect
                x={p.x}
                y={p.y}
                width={p.w}
                height={p.h}
                rx="3"
                fill="#151d2a"
                stroke="#2e3b4e"
                strokeWidth="1.5"
              />
              <rect
                x={p.x + 6}
                y={p.y + 4}
                width={p.w - 12}
                height={p.h - 8}
                rx="1.5"
                fill="#0b0e14"
                stroke="#1c2533"
                strokeWidth="1"
              />
              <circle cx={p.x + p.w / 2} cy={p.y + p.h / 2} r="2" fill="#ffd700" />
            </g>
          ))}

          {/* Docking Latches at Top and Bottom of Seam Conduit */}
          <rect
            x={seamGeometry.cx - 10}
            y={seamGeometry.yTopLatch - 6}
            width="10"
            height="12"
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.2"
          />
          <circle cx={seamGeometry.cx - 5} cy={seamGeometry.yTopLatch} r="1.5" fill="#ffd700" />

          <rect
            x={seamGeometry.cx - 10}
            y={seamGeometry.yBottomLatch - 6}
            width="10"
            height="12"
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.2"
          />
          <circle cx={seamGeometry.cx - 5} cy={seamGeometry.yBottomLatch} r="1.5" fill="#ffd700" />

          {/* =============================================================== */}
          {/* 7. FULL CYBERPUNK HUD MAINFRAME (LEFT DOOR — ENLARGED, NO TEXT) */}
          {/* =============================================================== */}
          <g id="hud-left-cyberpunk-mainframe" className="pointer-events-none select-none">
            {/* A. Massive Top-Left Stepped Module (Background Armor Plate) */}
            <path
              d={seamGeometry.tlBackPlateD}
              fill="#10151f"
              stroke="#1e2736"
              strokeWidth="1.5"
            />

            {/* Top-Left Stepped Module Foreground Plate */}
            <path
              d={seamGeometry.topLeftModulePlateD}
              fill="#0d1117"
              stroke="#2a384c"
              strokeWidth="1.2"
            />

            {/* Precision Gold Wireframe Trace with Deep Valley Notch & Pointed Nose */}
            <path
              d={seamGeometry.topLeftModuleWireD}
              fill="none"
              stroke="#ffd700"
              strokeWidth="1.2"
              strokeOpacity="0.9"
            />

            {/* 45° Hatched Square Badge Decal under Valley Notch */}
            <rect
              x={seamGeometry.tlDecalX}
              y={seamGeometry.tlDecalY}
              width={seamGeometry.tlDecalSize}
              height={seamGeometry.tlDecalSize}
              fill="#141c28"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.85"
            />
            {seamGeometry.tlHatchStripes.map((s, i) => (
              <line
                key={`tlh-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeLinecap="round"
                strokeOpacity="0.9"
              />
            ))}

            {/* Precision Technical Crosshair Coordinates */}
            <g stroke="#ffffff" strokeOpacity="0.4" strokeWidth="0.8">
              <line
                x1={seamGeometry.tlx0 + 36}
                y1={seamGeometry.tly0 + 36}
                x2={seamGeometry.tlx0 + 48}
                y2={seamGeometry.tly0 + 36}
              />
              <line
                x1={seamGeometry.tlx0 + 42}
                y1={seamGeometry.tly0 + 30}
                x2={seamGeometry.tlx0 + 42}
                y2={seamGeometry.tly0 + 42}
              />
              <line
                x1={seamGeometry.tlx0 + 96}
                y1={seamGeometry.tly0 + 36}
                x2={seamGeometry.tlx0 + 108}
                y2={seamGeometry.tly0 + 36}
              />
              <line
                x1={seamGeometry.tlx0 + 102}
                y1={seamGeometry.tly0 + 30}
                x2={seamGeometry.tlx0 + 102}
                y2={seamGeometry.tly0 + 42}
              />
            </g>

            {/* B. Focus Brackets [  ] and Adjacent Hatched Decal */}
            {/* Left Focus Bracket */}
            <path
              d={`M ${seamGeometry.retX + 6} ${seamGeometry.retY} H ${seamGeometry.retX} V ${seamGeometry.retY + 6} M ${seamGeometry.retX} ${seamGeometry.retY + 18} V ${seamGeometry.retY + 24} H ${seamGeometry.retX + 6} M ${seamGeometry.retX + 18} ${seamGeometry.retY} H ${seamGeometry.retX + 24} V ${seamGeometry.retY + 6} M ${seamGeometry.retX + 24} ${seamGeometry.retY + 18} V ${seamGeometry.retY + 24} H ${seamGeometry.retX + 18}`}
              fill="none"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.75"
            />
            {/* Right Focus Bracket */}
            <path
              d={`M ${seamGeometry.retX + 70} ${seamGeometry.retY} H ${seamGeometry.retX + 64} V ${seamGeometry.retY + 6} M ${seamGeometry.retX + 64} ${seamGeometry.retY + 18} V ${seamGeometry.retY + 24} H ${seamGeometry.retX + 70} M ${seamGeometry.retX + 82} ${seamGeometry.retY} H ${seamGeometry.retX + 88} V ${seamGeometry.retY + 6} M ${seamGeometry.retX + 88} ${seamGeometry.retY + 18} V ${seamGeometry.retY + 24} H ${seamGeometry.retX + 82}`}
              fill="none"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.75"
            />
            {/* Standalone Hatched Decal beside brackets */}
            <rect
              x={seamGeometry.retDecalX}
              y={seamGeometry.retDecalY}
              width={seamGeometry.retDecalSize}
              height={seamGeometry.retDecalSize}
              fill="#121824"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.8"
            />
            {seamGeometry.retHatchStripes.map((s, i) => (
              <line
                key={`reth-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeLinecap="round"
                strokeOpacity="0.85"
              />
            ))}

            {/* C. Center-Left Vertical Hatched Pill */}
            <rect
              x={seamGeometry.pillX}
              y={seamGeometry.pillY}
              width={seamGeometry.pillW}
              height={seamGeometry.pillH}
              rx="10"
              fill="#10151f"
              stroke="#283547"
              strokeWidth="1.2"
            />
            {seamGeometry.pillHatchStripes.map((s, i) => (
              <line
                key={`pillh-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeOpacity="0.65"
              />
            ))}

            {/* D. Segmented Technical Vertical Demarcation Ruler (Zero text) */}
            <line
              x1={seamGeometry.rulerX - 5}
              y1={seamGeometry.rulerY1}
              x2={seamGeometry.rulerX + 5}
              y2={seamGeometry.rulerY1}
              stroke="#ffd700"
              strokeWidth="1.2"
            />
            <line
              x1={seamGeometry.rulerX}
              y1={seamGeometry.rulerY1}
              x2={seamGeometry.rulerX}
              y2={seamGeometry.rulerY1 + 130}
              stroke="#ffd700"
              strokeWidth="1.2"
              strokeOpacity="0.85"
            />
            <line
              x1={seamGeometry.rulerX}
              y1={seamGeometry.rulerY1 + 146}
              x2={seamGeometry.rulerX}
              y2={seamGeometry.rulerY2}
              stroke="#ffd700"
              strokeWidth="1.2"
              strokeOpacity="0.85"
            />
            <line
              x1={seamGeometry.rulerX - 5}
              y1={seamGeometry.rulerY2}
              x2={seamGeometry.rulerX + 5}
              y2={seamGeometry.rulerY2}
              stroke="#ffd700"
              strokeWidth="1.2"
            />

            {/* E. Bottom-Left Arrow Badge (↗) & Hatched Horizontal Gauge */}
            <rect
              x={seamGeometry.arrowX}
              y={seamGeometry.arrowY}
              width={seamGeometry.arrowSize}
              height={seamGeometry.arrowSize}
              fill="#121824"
              stroke="#ffd700"
              strokeWidth="1.2"
            />
            {/* Bold 45° ↗ Arrow */}
            <line
              x1={seamGeometry.arrowX + 9}
              y1={seamGeometry.arrowY + 25}
              x2={seamGeometry.arrowX + 25}
              y2={seamGeometry.arrowY + 9}
              stroke="#ffd700"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
            <polyline
              points={`${seamGeometry.arrowX + 15},${seamGeometry.arrowY + 9} ${seamGeometry.arrowX + 25},${seamGeometry.arrowY + 9} ${seamGeometry.arrowX + 25},${seamGeometry.arrowY + 19}`}
              fill="none"
              stroke="#ffd700"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {/* Horizontal Hatched Gauge Track */}
            <rect
              x={seamGeometry.gaugeTrackX}
              y={seamGeometry.gaugeTrackY}
              width={seamGeometry.gaugeTrackW}
              height={seamGeometry.gaugeTrackH}
              fill="#10151f"
              stroke="#283547"
              strokeWidth="1"
            />
            {seamGeometry.gaugeHatchStripes.map((s, i) => (
              <line
                key={`gaugeh-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeOpacity="0.75"
              />
            ))}

            {/* F. Bottom 5 Tilted Calibration Hashes */}
            {seamGeometry.bottomHashes.map((h, i) => (
              <line
                key={`bhash-${i}`}
                x1={h.x1}
                y1={h.y1}
                x2={h.x2}
                y2={h.y2}
                stroke="#ffd700"
                strokeWidth="3.5"
                strokeLinecap="round"
                strokeOpacity="0.9"
              />
            ))}
          </g>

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
      {/* 2. RIGHT BULKHEAD DOOR PANEL (With Sci-Fi HUD Armor Frame from _ (1).jpeg)  */}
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

          {/* ==================== SCI-FI HUD FRAME (RIGHT HALF) ==================== */}
          {/* Outer Main Contour (with 45° chamfers, top notch, stepped bracket) */}
          <path
            d={seamGeometry.rightFrameOuterD}
            fill="none"
            stroke="#1e2736"
            strokeWidth="3"
            strokeLinejoin="miter"
          />

          {/* Inner Parallel Hairline Track */}
          <path
            d={seamGeometry.rightFrameInnerD}
            fill="none"
            stroke="#151c27"
            strokeWidth="1.2"
            strokeLinejoin="miter"
          />

          {/* Thick Solid Armor Wedges & Blocks (Maintained Width from _ (1).jpeg) */}
          {/* 1. Top Canopy Notch Filled Armor Wedge */}
          <path
            d={seamGeometry.topRightWedgeD}
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 2. Bottom-Right Corner Armor Footing Block */}
          <path
            d={seamGeometry.bottomRightFootD}
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 3. Stepped Lateral Armor Bracket */}
          <path
            d={seamGeometry.rightBracketD}
            fill="#131924"
            stroke="#283547"
            strokeWidth="1.5"
          />

          {/* 4. Diagonal Vent Louvers below Top Notch (Thick Bold Stripes) */}
          {seamGeometry.rightTopVents.map((v, i) => (
            <line
              key={`rtv-${i}`}
              x1={v.x1}
              y1={v.y1}
              x2={v.x2}
              y2={v.y2}
              stroke="#ffd700"
              strokeWidth="6"
              strokeLinecap="round"
              opacity="1"
            />
          ))}

          {/* 5. Bottom Rectangular Bracket Armor Pads (Enlarged) */}
          {seamGeometry.rightBottomPads.map((p, i) => (
            <g key={`rbp-${i}`}>
              <rect
                x={p.x}
                y={p.y}
                width={p.w}
                height={p.h}
                rx="3"
                fill="#151d2a"
                stroke="#2e3b4e"
                strokeWidth="1.5"
              />
              <rect
                x={p.x + 6}
                y={p.y + 4}
                width={p.w - 12}
                height={p.h - 8}
                rx="1.5"
                fill="#0b0e14"
                stroke="#1c2533"
                strokeWidth="1"
              />
              <circle cx={p.x + p.w / 2} cy={p.y + p.h / 2} r="2" fill="#ffd700" />
            </g>
          ))}

          {/* Docking Latches at Top and Bottom of Seam Conduit */}
          <rect
            x={seamGeometry.cx}
            y={seamGeometry.yTopLatch - 6}
            width="10"
            height="12"
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.2"
          />
          <circle cx={seamGeometry.cx + 5} cy={seamGeometry.yTopLatch} r="1.5" fill="#ffd700" />

          <rect
            x={seamGeometry.cx}
            y={seamGeometry.yBottomLatch - 6}
            width="10"
            height="12"
            fill="#151d2a"
            stroke="#283547"
            strokeWidth="1.2"
          />
          <circle cx={seamGeometry.cx + 5} cy={seamGeometry.yBottomLatch} r="1.5" fill="#ffd700" />

          {/* =============================================================== */}
          {/* 6. FULL CYBERPUNK HUD MAINFRAME (RIGHT DOOR — ENLARGED, NO TEXT)*/}
          {/* =============================================================== */}
          <g id="hud-right-cyberpunk-mainframe" className="pointer-events-none select-none">
            {/* A. Top-Right 3 Modular Chamfered Status Tabs */}
            {seamGeometry.rightTabs.map((tab) => (
              <path
                key={`rtab-${tab.idx}`}
                d={tab.pathD}
                fill="#10151f"
                stroke="#2a384c"
                strokeWidth="1.2"
              />
            ))}

            {/* Tab 1 Hatched Decal */}
            <rect
              x={seamGeometry.tabDecalX}
              y={seamGeometry.tabDecalY}
              width={seamGeometry.tabDecalSize}
              height={seamGeometry.tabDecalSize}
              fill="#121824"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.8"
            />
            {seamGeometry.tabDecalHatch.map((s, i) => (
              <line
                key={`tab1h-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeOpacity="0.85"
              />
            ))}

            {/* Tab 2 Top Hashes */}
            {[0, 1, 2].map((i) => (
              <line
                key={`tab2h-${i}`}
                x1={seamGeometry.rightTabs[1].tx + 16 + i * 8}
                y1={seamGeometry.rightTabs[1].ty + 8}
                x2={seamGeometry.rightTabs[1].tx + 22 + i * 8}
                y2={seamGeometry.rightTabs[1].ty + 2}
                stroke="#ffd700"
                strokeWidth="2"
                strokeLinecap="round"
              />
            ))}

            {/* Tab 3 Top Solid Accent Bar */}
            <line
              x1={seamGeometry.rightTabs[2].tx + 10}
              y1={seamGeometry.rightTabs[2].ty + 4}
              x2={seamGeometry.rightTabs[2].tx + 58}
              y2={seamGeometry.rightTabs[2].ty + 4}
              stroke="#ffd700"
              strokeWidth="3.5"
              strokeLinecap="round"
            />

            {/* 4 Status Dots */}
            {seamGeometry.statusDots.map((dot, i) => (
              <rect
                key={`sdot-${i}`}
                x={dot.x}
                y={dot.y}
                width="4"
                height="4"
                fill="#ffd700"
                opacity="0.9"
              />
            ))}

            {/* B. Upper-Right Faceted Background Armor Plate (Zero text) */}
            <path
              d={seamGeometry.plate2D}
              fill="#10151f"
              stroke="#243245"
              strokeWidth="1.2"
            />
            {/* Decal beside plate 2 */}
            <rect
              x={seamGeometry.plate2DecalX}
              y={seamGeometry.plate2DecalY}
              width={seamGeometry.plate2DecalSize}
              height={seamGeometry.plate2DecalSize}
              fill="#121824"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.8"
            />
            {seamGeometry.plate2Hatch.map((s, i) => (
              <line
                key={`p2h-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeOpacity="0.85"
              />
            ))}

            {/* C. Redesigned Clean Bottom-Right Corner Box Module (Inside Border) */}
            <path
              d={seamGeometry.brBoxPlateD}
              fill="#0d1117"
              stroke="#222d3d"
              strokeWidth="1.5"
            />
            <path
              d={seamGeometry.brBoxWireD}
              fill="none"
              stroke="#ffd700"
              strokeWidth="1.2"
              strokeOpacity="0.85"
            />

            {/* 45° Hatched Square Badge Decal */}
            <rect
              x={seamGeometry.brBoxDecalX}
              y={seamGeometry.brBoxDecalY}
              width={seamGeometry.brBoxDecalSize}
              height={seamGeometry.brBoxDecalSize}
              fill="#141c28"
              stroke="#ffd700"
              strokeWidth="1"
              strokeOpacity="0.85"
            />
            {seamGeometry.brBoxHatchStripes.map((s, i) => (
              <line
                key={`brboxh-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeLinecap="round"
                strokeOpacity="0.9"
              />
            ))}

            {/* Precision Technical Crosshair Coordinates */}
            <g stroke="#ffffff" strokeOpacity="0.4" strokeWidth="0.8">
              <line
                x1={seamGeometry.brBoxX + 38}
                y1={seamGeometry.brBoxY + 38}
                x2={seamGeometry.brBoxX + 50}
                y2={seamGeometry.brBoxY + 38}
              />
              <line
                x1={seamGeometry.brBoxX + 44}
                y1={seamGeometry.brBoxY + 32}
                x2={seamGeometry.brBoxX + 44}
                y2={seamGeometry.brBoxY + 44}
              />
              <line
                x1={seamGeometry.brBoxX + 70}
                y1={seamGeometry.brBoxY + 38}
                x2={seamGeometry.brBoxX + 82}
                y2={seamGeometry.brBoxY + 38}
              />
              <line
                x1={seamGeometry.brBoxX + 76}
                y1={seamGeometry.brBoxY + 32}
                x2={seamGeometry.brBoxX + 76}
                y2={seamGeometry.brBoxY + 44}
              />
            </g>

            {/* Horizontal Hatched Gauge / Calibration Track */}
            <rect
              x={seamGeometry.brGaugeX}
              y={seamGeometry.brGaugeY}
              width={seamGeometry.brGaugeW}
              height={seamGeometry.brGaugeH}
              fill="#10151f"
              stroke="#283547"
              strokeWidth="1"
            />
            {seamGeometry.brGaugeHatchStripes.map((s, i) => (
              <line
                key={`brgaugeh-${i}`}
                x1={s.x1}
                y1={s.y1}
                x2={s.x2}
                y2={s.y2}
                stroke="#ffd700"
                strokeWidth="1.2"
                strokeOpacity="0.75"
              />
            ))}
          </g>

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
      {/* 3. CENTER AI CORE (Compact, Crisp, Center Iris Glow)                       */}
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
          {/* Mechanical Circular Core Housing - Compact, Clean, Glowing Iris */}
          <div
            ref={coreDiscRef}
            className="w-28 h-28 sm:w-32 sm:h-32 flex items-center justify-center will-change-transform"
          >
            <svg
              viewBox="0 0 160 160"
              className="w-full h-full"
            >
              <defs>
                <filter id="core-iris-glow" x="-50%" y="-50%" width="200%" height="200%">
                  <feGaussianBlur in="SourceGraphic" stdDeviation="3.5" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>

              {/* Grounded Solid Void Backing Hub */}
              <circle
                cx="80"
                cy="80"
                r="74"
                fill="#0b0d11"
                stroke="#1f242d"
                strokeWidth="2"
              />

              {/* 4 Outer Perimeter Keyway Tabs (Ensure 360-degree rotation is immediately obvious) */}
              <g fill="#161d27" stroke="#3b485d" strokeWidth="1">
                {[0, 90, 180, 270].map((deg) => (
                  <rect
                    key={`tab-${deg}`}
                    x="76"
                    y="3"
                    width="8"
                    height="5"
                    rx="1"
                    transform={`rotate(${deg} 80 80)`}
                  />
                ))}
              </g>

              {/* Outer Dashed Segmented Calibration Ring */}
              <circle
                cx="80"
                cy="80"
                r="70"
                fill="none"
                stroke="#2a3342"
                strokeWidth="1"
                strokeDasharray="4 6"
              />

              {/* 24 Radial Dial Hashes around the Perimeter */}
              <g>
                {[
                  0, 15, 30, 45, 60, 75, 90, 105, 120, 135, 150, 165,
                  180, 195, 210, 225, 240, 255, 270, 285, 300, 315, 330, 345,
                ].map((deg) => {
                  const isMajor = deg % 90 === 0;
                  return (
                    <line
                      key={`tick-${deg}`}
                      x1="80"
                      y1="6"
                      x2="80"
                      y2={isMajor ? "16" : "11"}
                      stroke={isMajor ? "#ffd700" : "#455368"}
                      strokeWidth={isMajor ? "2" : "1.2"}
                      strokeLinecap="round"
                      transform={`rotate(${deg} 80 80)`}
                    />
                  );
                })}
              </g>

              {/* Intermediate Chassis Housing Ring */}
              <circle
                cx="80"
                cy="80"
                r="62"
                fill="none"
                stroke="#283241"
                strokeWidth="1.5"
              />

              {/* Hexagonal mechanical aperture */}
              <polygon
                points="80,44 111,62 111,98 80,116 49,98 49,62"
                fill="#12151b"
                stroke="#374151"
                strokeWidth="1.5"
              />

              {/* Glowing Center Core Iris */}
              <circle
                cx="80"
                cy="80"
                r="18"
                fill="#ffd700"
                filter="url(#core-iris-glow)"
                className="animate-pulse"
              />

              {/* Core center focal dot */}
              <circle cx="80" cy="80" r="4.5" fill="#0b0d11" />
            </svg>
          </div>
        </button>
      </div>
    </div>
  );
}



