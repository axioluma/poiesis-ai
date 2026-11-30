import React from "react";
import { AgentRosterItem } from "./AgentRosterView";

interface AgentSpecCardProps {
  agent: AgentRosterItem;
}

export function AgentSpecCard({ agent }: AgentSpecCardProps) {
  // Map agent ID to custom specimen metadata
  const metaMap: Record<
    string,
    {
      numCode: string;
      indexStr: string;
      topMicro: [string, string, string];
      notchMicro: [string, string, string];
      motto: [string, string, string];
      breadcrumbs: string;
    }
  > = {
    manager: {
      numCode: "01",
      indexStr: "Kairo / 001",
      topMicro: ["COGNITIVE", "EXECUTIVE", "DIRECTIVE"],
      notchMicro: ["VOICE", "BUILDS", "WORLDS"],
      motto: ["ONE", "VOICE.", "ENOUGH."],
      breadcrumbs: "CORE  /  COGNITION  /  VOICE",
    },
    organizer: {
      numCode: "02",
      indexStr: "Kooki / 002",
      topMicro: ["OPERATIONS", "ROUTINE", "SCHEDULE"],
      notchMicro: ["TIME", "EXECUTES", "ORDER"],
      motto: ["EXACT", "TASK.", "ENOUGH."],
      breadcrumbs: "TASK  /  SCHEDULE  /  ROUTINE",
    },
    researcher: {
      numCode: "03",
      indexStr: "Aetheria / 003",
      topMicro: ["SYNTHESIS", "DOCUMENT", "CITATIONS"],
      notchMicro: ["TRUTH", "BUILDS", "FACTS"],
      motto: ["DEEP", "PROOF.", "ENOUGH."],
      breadcrumbs: "SEARCH  /  SYNTH  /  FACTS",
    },
    coder: {
      numCode: "04",
      indexStr: "Cipher / 004",
      topMicro: ["CODEBASE", "SYNTAX", "REFACTOR"],
      notchMicro: ["LOGIC", "BUILDS", "SYSTEMS"],
      motto: ["PURE", "SYNTAX.", "ENOUGH."],
      breadcrumbs: "SYNTAX  /  REFACTOR  /  GIT",
    },
  };

  const meta = metaMap[agent.id] || metaMap.manager;
  const accent = agent.accentColor || "#ccff00";
  const isOperational = agent.status === "operational";

  return (
    <div
      className="relative select-none outline-none w-full mx-auto"
      aria-label={`${agent.name} specimen card`}
    >
      {/* SVG Canvas Housing (No glow, flat crisp outline) */}
      <svg
        viewBox="0 0 400 590"
        className="w-full h-auto overflow-visible block"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          {/* Card Outer Silhouette Clip-Path */}
          <clipPath id={`card-clip-${agent.id}`}>
            <path
              d="M92 20
                 H348
                 L372 44
                 V100
                 L364 108
                 V170
                 H372
                 V350
                 L348 374
                 H372
                 L372 470
                 A24 24 0 0 1 348 494
                 H310
                 L296 508
                 H220
                 L206 494
                 H64
                 A20 20 0 0 1 44 474
                 V326
                 H54
                 V240
                 H44
                 V140
                 L54 130
                 V80
                 L92 20
                 Z"
            />
          </clipPath>

          {/* Bottom Interlocking Concrete Plate Clip-Path */}
          <clipPath id={`concrete-clip-${agent.id}`}>
            <path
              d="M44 366
                 H264
                 L298 400
                 V470
                 A24 24 0 0 1 274 494
                 H64
                 A20 20 0 0 1 44 474
                 Z"
            />
          </clipPath>

          {/* Bottom Right Accent Polygon Module Clip-Path */}
          <clipPath id={`accent-clip-${agent.id}`}>
            <path
              d="M268 366
                 H372
                 V470
                 A24 24 0 0 1 348 494
                 H298
                 L268 464
                 V366
                 Z"
            />
          </clipPath>

          {/* Linear gradient for subtle paper-grain depth in dark chamber */}
          <linearGradient
            id={`dark-gradient-${agent.id}`}
            x1="200"
            y1="20"
            x2="200"
            y2="370"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#16171a" />
            <stop offset="50%" stopColor="#0f1012" />
            <stop offset="100%" stopColor="#0a0b0d" />
          </linearGradient>
        </defs>

        {/* ================================================================= */}
        {/* 1. TOP-LEFT PROTRUDING ACCENT EAR TAB                             */}
        {/* ================================================================= */}
        <path
          d="M50 78
             L76 22
             H94
             L74 78
             Z"
          fill={accent}
          className="transition-colors duration-300"
        />

        {/* Tab Ear Cap Line */}
        <line
          x1="52"
          y1="76"
          x2="52"
          y2="132"
          stroke={accent}
          strokeWidth="3.5"
          strokeLinecap="round"
        />

        {/* ================================================================= */}
        {/* 2. CARD BASE CHAMBERS (CLIPPED)                                   */}
        {/* ================================================================= */}
        <g clipPath={`url(#card-clip-${agent.id})`}>
          {/* A. Top Dark Emblem Chamber Background */}
          <rect
            x="40"
            y="15"
            width="335"
            height="360"
            fill={`url(#dark-gradient-${agent.id})`}
          />

          {/* Subtle Fine Grid Texture Lines */}
          <line x1="44" y1="120" x2="372" y2="120" stroke="#ffffff" strokeOpacity="0.04" strokeWidth="1" />
          <line x1="44" y1="240" x2="372" y2="240" stroke="#ffffff" strokeOpacity="0.04" strokeWidth="1" />
          <line x1="200" y1="20" x2="200" y2="366" stroke="#ffffff" strokeOpacity="0.04" strokeWidth="1" />

          {/* Inner Hairline Mechanical Routing Frame (Left Side) */}
          <path
            d="M74 116
               V216
               L60 230
               V334
               L74 348
               V366"
            stroke="#ffffff"
            strokeOpacity="0.22"
            strokeWidth="1"
            fill="none"
          />

          {/* Inner Hairline Mechanical Routing Frame (Right Side) */}
          <path
            d="M372 136
               H326
               L306 156
               V320
               L348 362
               H372"
            stroke="#ffffff"
            strokeOpacity="0.22"
            strokeWidth="1"
            fill="none"
          />

          {/* =============================================================== */}
          {/* 3. CALIBRATION TICK RULER (RIGHT MARGIN)                        */}
          {/* =============================================================== */}
          <g opacity="0.45">
            {Array.from({ length: 32 }).map((_, i) => {
              const y = 206 + i * 3.4;
              const isMajor = i % 5 === 0;
              return (
                <line
                  key={i}
                  x1={isMajor ? 334 : 338}
                  y1={y}
                  x2={344}
                  y2={y}
                  stroke="#ffffff"
                  strokeWidth={isMajor ? "1.2" : "0.75"}
                />
              );
            })}
          </g>

          {/* =============================================================== */}
          {/* 4. CENTRAL REACTIVE AI ASSISTANT ORB (UNBOXED, EXPANDED FIELD)  */}
          {/* =============================================================== */}
          <foreignObject x="50" y="30" width="300" height="320">
            <div className="w-full h-full flex items-center justify-center pointer-events-none select-none overflow-visible">
              <div
                className="va-orb-container va-state--idle"
                style={
                  {
                    "--va-size": "8rem",
                    "--va-idle": accent,
                    "--tone": accent,
                  } as React.CSSProperties
                }
              >
                <div className="va-orb">
                  <div className="va-core" />
                  <div className="va-glow" />
                  <div className="va-glow-secondary" />
                  <div className="va-rings" />
                  <div className="va-rings va-rings--b" />
                  <div className="va-wave va-wave--1" />
                  <div className="va-wave va-wave--2" />
                  <div className="va-wave va-wave--3" />
                  <div className="va-mesh" />
                  <div className="va-particles" />
                </div>
              </div>
            </div>
          </foreignObject>

          {/* =============================================================== */}
          {/* 5. TOP-LEFT TECHNICAL MICRO-TYPOGRAPHY                          */}
          {/* =============================================================== */}
          <text
            x="88"
            y="64"
            fill="#8e929a"
            fontSize="9"
            fontFamily="monospace"
            letterSpacing="0.16em"
          >
            {meta.topMicro[0]}
          </text>
          <text
            x="88"
            y="76"
            fill="#8e929a"
            fontSize="9"
            fontFamily="monospace"
            letterSpacing="0.16em"
          >
            {meta.topMicro[1]}
          </text>
          <text
            x="88"
            y="88"
            fill="#8e929a"
            fontSize="9"
            fontFamily="monospace"
            letterSpacing="0.16em"
          >
            {meta.topMicro[2]}
          </text>
          {/* Accent Line below Top-Left text */}
          <line
            x1="88"
            y1="94"
            x2="108"
            y2="94"
            stroke={accent}
            strokeWidth="1.8"
            strokeLinecap="round"
          />

          {/* =============================================================== */}
          {/* 6. TOP-CENTER TARGET CROSSHAIR RETICLE                          */}
          {/* =============================================================== */}
          <g transform="translate(200, 68)" opacity="0.65">
            <circle cx="0" cy="0" r="9" stroke="#ffffff" strokeWidth="0.8" fill="none" />
            <line x1="-15" y1="0" x2="15" y2="0" stroke="#ffffff" strokeWidth="0.8" />
            <line x1="0" y1="-15" x2="0" y2="15" stroke="#ffffff" strokeWidth="0.8" />
            <circle cx="0" cy="0" r="1.5" fill="#ffffff" />
            <line x1="0" y1="12" x2="0" y2="24" stroke="#ffffff" strokeWidth="0.6" strokeDasharray="2 2" />
          </g>

          {/* =============================================================== */}
          {/* 7. TOP-RIGHT YEAR & WIREFRAME GLOBE                             */}
          {/* =============================================================== */}
          <text
            x="332"
            y="64"
            textAnchor="end"
            fill="#8e929a"
            fontSize="10"
            fontFamily="monospace"
            letterSpacing="0.1em"
            fontWeight="600"
          >
            2026
          </text>

          {/* Technical Wireframe Globe */}
          <g transform="translate(322, 78)" opacity="0.5">
            <circle cx="0" cy="0" r="9.5" stroke="#ffffff" strokeWidth="0.8" fill="none" />
            <ellipse cx="0" cy="0" rx="9.5" ry="4" stroke="#ffffff" strokeWidth="0.6" fill="none" />
            <ellipse cx="0" cy="0" rx="4" ry="9.5" stroke="#ffffff" strokeWidth="0.6" fill="none" />
            <line x1="-9.5" y1="0" x2="9.5" y2="0" stroke="#ffffff" strokeWidth="0.6" />
          </g>

          {/* =============================================================== */}
          {/* 8. BOTTOM-RIGHT OF TOP ZONE: "TYPE BUILDS WORLDS" NOTCH BLOCK    */}
          {/* =============================================================== */}
          <text
            x="320"
            y="324"
            fill="#8e929a"
            fontSize="8.5"
            fontFamily="monospace"
            letterSpacing="0.14em"
          >
            {meta.notchMicro[0]}
          </text>
          <text
            x="320"
            y="336"
            fill="#8e929a"
            fontSize="8.5"
            fontFamily="monospace"
            letterSpacing="0.14em"
          >
            {meta.notchMicro[1]}
          </text>
          <text
            x="320"
            y="348"
            fill="#8e929a"
            fontSize="8.5"
            fontFamily="monospace"
            letterSpacing="0.14em"
          >
            {meta.notchMicro[2]}
          </text>
          <line
            x1="320"
            y1="354"
            x2="338"
            y2="354"
            stroke={accent}
            strokeWidth="1.8"
            strokeLinecap="round"
          />

          {/* =============================================================== */}
          {/* 9. LEFT INSET CAPSULE BADGE: "AGENT // 01 —"                    */}
          {/* =============================================================== */}
          <g transform="translate(48, 290)">
            <rect
              x="-2"
              y="-42"
              width="14"
              height="64"
              rx="7"
              fill="#181a1e"
              stroke="#ffffff"
              strokeOpacity="0.2"
              strokeWidth="0.8"
            />
            <text
              transform="rotate(-90)"
              x="10"
              y="7.5"
              fill="#c0c4ce"
              fontSize="7.5"
              fontFamily="monospace"
              letterSpacing="0.18em"
              fontWeight="600"
            >
              {agent.id === "manager"
                ? "SUPERVISOR —"
                : agent.id === "organizer"
                ? "OPERATIONS —"
                : agent.id === "researcher"
                ? "RESEARCH —"
                : "CIPHER —"}
            </text>
          </g>

          {/* =============================================================== */}
          {/* 10. HORIZONTAL SEAM DIVIDER                                     */}
          {/* =============================================================== */}
          <line x1="44" y1="366" x2="372" y2="366" stroke="#000000" strokeWidth="2.5" />

          {/* =============================================================== */}
          {/* 11. BOTTOM CONCRETE SPECIFICATION BLOCK                          */}
          {/* =============================================================== */}
          <g clipPath={`url(#concrete-clip-${agent.id})`}>
            {/* Matte concrete/off-white background plate */}
            <rect x="40" y="366" width="270" height="150" fill="#e1e4dc" />

            {/* Pill Tag [ 01 ] */}
            <rect x="56" y="380" width="30" height="15" rx="7.5" fill="#121316" />
            <text
              x="71"
              y="391"
              textAnchor="middle"
              fill="#ffffff"
              fontSize="8.5"
              fontFamily="monospace"
              fontWeight="800"
            >
              {meta.numCode}
            </text>

            {/* Metadata Breadcrumbs */}
            <text
              x="94"
              y="391"
              fill="#52555e"
              fontSize="8.5"
              fontFamily="monospace"
              letterSpacing="0.12em"
              fontWeight="700"
            >
              {meta.breadcrumbs}
            </text>

            {/* High-Impact Main Title: Glyph / 001 */}
            <text
              x="56"
              y="418"
              fill="#0e1013"
              fontSize="22"
              fontFamily="monospace"
              fontWeight="900"
              letterSpacing="-0.02em"
            >
              {meta.indexStr}
            </text>

            {/* Agent Full Role Name replacing small capabilities text */}
            <text
              x="56"
              y="442"
              fill="#0e1013"
              fontSize="12.5"
              fontFamily="sans-serif"
              fontWeight="900"
              letterSpacing="0.02em"
            >
              {agent.name.toUpperCase()}
            </text>

            {/* Secondary Specialist Title */}
            <text
              x="56"
              y="458"
              fill="#4f535d"
              fontSize="8.5"
              fontFamily="monospace"
              fontWeight="700"
              letterSpacing="0.04em"
            >
              {agent.roleTitle.toUpperCase()}
            </text>

            {/* Footer Row: Left Meta Code & Vertical Separator */}
            <text
              x="56"
              y="484"
              fill="#6b6f79"
              fontSize="7.5"
              fontFamily="monospace"
              letterSpacing="0.08em"
              fontWeight="700"
            >
              {agent.systemCode} // {isOperational ? "OPERATIONAL" : "ROADMAP"}
            </text>

            {/* Vertical Separator */}
            <line x1="174" y1="474" x2="174" y2="487" stroke="#9ba0aa" strokeWidth="0.8" />

            {/* Stylized Studio Wordmark: POIESIS */}
            <text
              x="182"
              y="484"
              fill="#0e1013"
              fontSize="9"
              fontFamily="sans-serif"
              fontWeight="900"
              letterSpacing="0.08em"
            >
              POIESIS
            </text>
          </g>

          {/* =============================================================== */}
          {/* 12. BOTTOM-RIGHT ACCENT COLOR MODULE                            */}
          {/* =============================================================== */}
          <g clipPath={`url(#accent-clip-${agent.id})`}>
            {/* Vivid Accent Fill Block */}
            <rect x="250" y="366" width="130" height="150" fill={accent} />

            {/* Large Bold Numeric Code in Bottom-Right Accent Block */}
            <text
              x="322"
              y="420"
              textAnchor="middle"
              fill="#0e1013"
              fontSize="34"
              fontFamily="monospace"
              fontWeight="900"
              letterSpacing="-0.04em"
            >
              {meta.numCode}
            </text>

            {/* 3-Line Punchy Mantra in Bold Black */}
            <text
              x="276"
              y="450"
              fill="#0e1013"
              fontSize="9.5"
              fontFamily="monospace"
              fontWeight="900"
              letterSpacing="0.1em"
            >
              {meta.motto[0]}
            </text>
            <text
              x="276"
              y="460"
              fill="#0e1013"
              fontSize="9.5"
              fontFamily="monospace"
              fontWeight="900"
              letterSpacing="0.1em"
            >
              {meta.motto[1]}
            </text>
            <text
              x="276"
              y="470"
              fill="#0e1013"
              fontSize="9.5"
              fontFamily="monospace"
              fontWeight="900"
              letterSpacing="0.1em"
            >
              {meta.motto[2]}
            </text>
            <line
              x1="276"
              y1="476"
              x2="294"
              y2="476"
              stroke="#0e1013"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </g>

          {/* Diagonal Joint Seam Line between Concrete Plate & Accent Module */}
          <line
            x1="264"
            y1="366"
            x2="298"
            y2="400"
            stroke="#0e1013"
            strokeWidth="1.8"
          />
        </g>

        {/* ================================================================= */}
        {/* 13. OUTER CRISP BORDER FRAME (CONTOUR-MATCHED GLOW, NO OUTER BOX) */}
        {/* ================================================================= */}
        <path
          d="M92 20
             H348
             L372 44
             V100
             L364 108
             V170
             H372
             V350
             L348 374
             H372
             L372 470
             A24 24 0 0 1 348 494
             H310
             L296 508
             H220
             L206 494
             H64
             A20 20 0 0 1 44 474
             V326
             H54
             V240
             H44
             V140
             L54 130
             V80
             L92 20
             Z"
          fill="none"
          stroke="#383b44"
          strokeWidth="1.2"
        />
      </svg>
    </div>
  );
}
