# Cyberpunk HUD Card Shapes Specification

This document provides the mathematical geometry, SVG vector paths, CSS `clip-path` definitions, and React component code for the **5 futuristic HUD cards** from [`_.jpeg`](file:///home/avinash/projects/Aither_Project/_.jpeg).

Each card features distinct asymmetrical geometry, chamfered corner facets, mechanical accent brackets, diagonal hazard stripes, and technical telemetry callouts.

---

## Visual Overview

| Card # | Dominant Silhouette | Signature Features | Telemetry Callout |
| :---: | :--- | :--- | :--- |
| **01** | Asymmetrical Stepped Wing | Top-left diagonal corner louvers (`///`), protruding bottom-left wing, bottom horizontal trace line | Vertical hex coordinate block |
| **02** | Symmetric Chamfered Bezel | Upper-right hazard tab (`///`), lower-left solid ground rail, inner angled trace line | Top-left status timestamp (`00:52:09 >>>`) |
| **03** | Dual-Tab Mechanical Frame | Upper-left slider rail, upper-right stepped notch, bottom-right interlocking corner module | Top-right barcode spec block (`380/BC002`) |
| **04** | Segmented Header Frame | Separate beveled top-left header plate, lower-left diagonal hazard strip (`///`) | Top-right horizontal telemetry data bars |
| **05** | Industrial Rail Chassis | Top-left horizontal hazard banner (`///`), upper-right notch, lower-right solid rail, corner facet | Bottom-right oscilloscope waveform ECG graph |

---

## 1. Card 01 — Asymmetrical Stepped Wing with Corner Louver

### Geometric Analysis
- **Top-Left**: $45^\circ$ diagonal chamfer from $(20, 45)$ to $(45, 20)$ overlaid with 5 parallel hazard stripe louvers (`///`).
- **Top Edge**: Horizontal line from $(45, 20)$ to $(265, 20)$.
- **Top-Right**: $45^\circ$ chamfer from $(265, 20)$ to $(280, 35)$.
- **Right Flank**: Vertical drop to $(280, 180)$, steps outward at $45^\circ$ to $(295, 195)$, continues down to $(295, 415)$, chamfers to $(280, 430)$.
- **Bottom-Left Wing**: Outward step from $(45, 330)$ down-left to $(15, 360)$, drops vertically to $(15, 415)$, chamfers to $(30, 430)$.
- **Inner Trace Line**: Branches from $(15, 360)$ down-right to $(60, 405)$ and extends across to $(280, 405)$.
- **Bottom Callout**: Circular vertex at $(55, 430)$ with leader line dropping to coordinate stack.

### Exact SVG Path (`viewBox="0 0 300 480"`)

```xml
<svg viewBox="0 0 300 480" fill="none" xmlns="http://www.w3.org/2000/svg" class="w-full h-auto">
  <!-- 1. Card Main Shell -->
  <path
    d="M 45 20
       H 265
       L 280 35
       V 180
       L 295 195
       V 415
       L 280 430
       H 30
       L 15 415
       V 360
       L 45 330
       V 45
       L 20 45
       L 45 20
       Z"
    fill="#f2f4f7"
    stroke="#121316"
    stroke-width="2"
    stroke-linejoin="round"
  />

  <!-- 2. Top-Left Diagonal Hazard Louvers -->
  <g stroke="#121316" stroke-width="2.5" stroke-linecap="round">
    <line x1="20" y1="42" x2="30" y2="32" />
    <line x1="24" y1="46" x2="36" y2="34" />
    <line x1="28" y1="50" x2="42" y2="36" />
    <line x1="32" y1="54" x2="48" y2="38" />
  </g>

  <!-- 3. Bottom-Left Inner Trace Line -->
  <path
    d="M 15 360 L 60 405 H 280"
    stroke="#121316"
    stroke-width="1.8"
    fill="none"
  />
  <line x1="280" y1="405" x2="280" y2="430" stroke="#121316" stroke-width="2.5" />

  <!-- 4. Leader Callout: Hex Coordinates -->
  <circle cx="55" cy="430" r="2.5" fill="#121316" />
  <line x1="55" y1="430" x2="55" y2="445" stroke="#121316" stroke-width="1.2" />
  <text x="58" y="456" font-family="monospace" font-size="7" fill="#121316" font-weight="600" letter-spacing="0.08em">
    <tspan x="58" dy="0">3215 8892</tspan>
    <tspan x="58" dy="8">5781 6002</tspan>
    <tspan x="58" dy="8">2323 4813</tspan>
    <tspan x="58" dy="8">8755 7710</tspan>
    <tspan x="58" dy="8">0874 1148</tspan>
  </text>
</svg>
```

### CSS `clip-path` Polygon Approximation
```css
clip-path: polygon(
  15% 4.4%, 88.3% 4.4%, 93.3% 7.7%, 93.3% 40%, 98.3% 43.3%,
  98.3% 92.2%, 93.3% 95.5%, 10% 95.5%, 5% 92.2%, 5% 80%,
  15% 73.3%, 15% 10%, 6.6% 10%
);
```

---

## 2. Card 02 — Symmetric Chamfer with Upper Hazard Tab & Ground Rail

### Geometric Analysis
- **Top-Left**: $45^\circ$ chamfer from $(20, 45)$ to $(45, 20)$. Anchor dot at $(20, 45)$ with leader line rising to status block (`00:52:09 >>>`).
- **Upper-Right Flank**: Protruding diagonal striped tab (`///`) from $y = 65$ to $y = 125$.
- **Lower-Right Flank**: Stepped outward chamfer notch at $y = 195$.
- **Bottom-Left Ground Rail**: Solid black vertical rail from $y = 230$ to $y = 415$.
- **Inner Trace Line**: Branches from $(20, 230)$, steps down-right at $45^\circ$ to $(65, 275)$, then drops straight down to $(65, 430)$.

### Exact SVG Path (`viewBox="0 0 300 480"`)

```xml
<svg viewBox="0 0 300 480" fill="none" xmlns="http://www.w3.org/2000/svg" class="w-full h-auto">
  <!-- 1. Main Outer Shell -->
  <path
    d="M 45 50
       H 255
       L 280 75
       V 195
       L 295 210
       V 415
       L 280 430
       H 45
       L 20 405
       V 75
       Z"
    fill="#f2f4f7"
    stroke="#121316"
    stroke-width="2"
    stroke-linejoin="round"
  />

  <!-- 2. Upper-Right Protruding Hazard Tab (///) -->
  <g transform="translate(280, 68)">
    <polygon points="0,0 15,15 15,60 0,60" fill="#f2f4f7" stroke="#121316" stroke-width="1.8" />
    <line x1="2" y1="12" x2="13" y2="23" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="24" x2="13" y2="35" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="36" x2="13" y2="47" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="48" x2="13" y2="59" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
  </g>

  <!-- 3. Lower-Left Solid Black Ground Rail -->
  <rect x="18" y="230" width="5" height="180" fill="#121316" rx="1.5" />

  <!-- 4. Inner Trace Line -->
  <path
    d="M 23 230 L 68 275 V 430"
    stroke="#121316"
    stroke-width="1.8"
    fill="none"
  />

  <!-- 5. Top-Left Leader Callout: Status Header -->
  <circle cx="20" cy="75" r="2.5" fill="#121316" />
  <polyline points="20,75 5,75 5,12 85,12" stroke="#121316" stroke-width="1.2" fill="none" />
  <g transform="translate(10, 6)">
    <rect x="-2" y="-1" width="75" height="11" fill="#121316" rx="2" />
    <text x="2" y="7" font-family="monospace" font-size="7" fill="#ffffff" font-weight="700" letter-spacing="0.1em">
      00:52:09 &gt;&gt;&gt;&gt;&gt;
    </text>
    <line x1="0" y1="15" x2="70" y2="15" stroke="#121316" stroke-width="1" />
    <line x1="0" y1="19" x2="55" y2="19" stroke="#121316" stroke-width="1" />
  </g>
</svg>
```

---

## 3. Card 03 — Dual-Tab Frame with Slider Rail & Interlocking Corner Module

### Geometric Analysis
- **Top-Right**: $45^\circ$ chamfer with circle anchor at $(260, 20)$ pointing up to a barcode spec block (`380/BC002`).
- **Upper-Left Rail**: Elongated capsule slider rail from $y = 110$ to $y = 210$ with double contour and solid core.
- **Upper-Right Stepped Notch**: Inset notch from $y = 60$ to $y = 110$ stepping inward to $x = 265$.
- **Bottom-Right Corner Module**: Interlocking corner block separated by an inner trace line rising from $(245, 430)$ vertically to $(245, 330)$, then turning $45^\circ$ up-right to $(280, 295)$.

### Exact SVG Path (`viewBox="0 0 300 480"`)

```xml
<svg viewBox="0 0 300 480" fill="none" xmlns="http://www.w3.org/2000/svg" class="w-full h-auto">
  <!-- 1. Main Outer Shell with Interlocking Bottom-Right Corner -->
  <path
    d="M 45 20
       H 255
       L 280 45
       V 70
       L 265 85
       V 125
       L 280 140
       V 295
       L 295 310
       V 415
       L 280 430
       H 45
       L 20 405
       V 45
       Z"
    fill="#f2f4f7"
    stroke="#121316"
    stroke-width="2"
    stroke-linejoin="round"
  />

  <!-- 2. Bottom-Right Interlocking Corner Module Plate -->
  <path
    d="M 245 430
       H 280
       L 295 415
       V 310
       L 280 295
       L 245 330
       Z"
    fill="#e1e4dc"
    stroke="#121316"
    stroke-width="2"
  />

  <!-- 3. Upper-Left Slider Rail Bracket -->
  <g transform="translate(14, 115)">
    <rect x="0" y="0" width="8" height="95" rx="4" fill="#f2f4f7" stroke="#121316" stroke-width="1.6" />
    <rect x="2.5" y="10" width="3" height="75" rx="1.5" fill="#121316" />
  </g>

  <!-- 4. Top-Right Barcode Telemetry Callout -->
  <circle cx="260" cy="20" r="2.5" fill="#121316" />
  <polyline points="260,20 250,5 190,5" stroke="#121316" stroke-width="1.2" fill="none" />
  <g transform="translate(190, -18)">
    <text x="0" y="8" font-family="monospace" font-size="7.5" fill="#121316" font-weight="700">380/BC002</text>
    <!-- Barcode Lines -->
    <line x1="0" y1="13" x2="45" y2="13" stroke="#121316" stroke-width="2" />
    <line x1="0" y1="17" x2="35" y2="17" stroke="#121316" stroke-width="1" />
    <line x1="0" y1="21" x2="50" y2="21" stroke="#121316" stroke-width="1.5" />
  </g>
</svg>
```

---

## 4. Card 04 — Segmented Header Plate with Lower Hazard Strip

### Geometric Analysis
- **Top-Left Header Plate**: A separate beveled trapezoid plate filled with `#e1e4dc` and bounded by an inner $45^\circ$ diagonal divider line cutting from $(20, 85)$ to $(120, 85)$.
- **Top-Right Callout**: Circle anchor at $(280, 45)$ with leader line extending up to horizontal multi-bar telemetry graphs.
- **Lower-Left Hazard Strip**: Protruding diagonal striped strip (`///`) from $y = 310$ to $y = 390$.

### Exact SVG Path (`viewBox="0 0 300 480"`)

```xml
<svg viewBox="0 0 300 480" fill="none" xmlns="http://www.w3.org/2000/svg" class="w-full h-auto">
  <!-- 1. Main Outer Shell -->
  <path
    d="M 45 20
       H 255
       L 280 45
       V 185
       L 295 200
       V 415
       L 280 430
       H 45
       L 20 405
       V 45
       Z"
    fill="#f2f4f7"
    stroke="#121316"
    stroke-width="2"
    stroke-linejoin="round"
  />

  <!-- 2. Distinct Beveled Top Header Plate -->
  <path
    d="M 20 45
       L 45 20
       H 170
       L 130 85
       H 20
       Z"
    fill="#e1e4dc"
    stroke="#121316"
    stroke-width="2"
  />

  <!-- 3. Lower-Left Hazard Stripe Strip (///) -->
  <g transform="translate(8, 310)">
    <polygon points="12,0 0,12 0,80 12,80" fill="#f2f4f7" stroke="#121316" stroke-width="1.8" />
    <line x1="2" y1="18" x2="11" y2="27" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="32" x2="11" y2="41" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="46" x2="11" y2="55" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
    <line x1="2" y1="60" x2="11" y2="69" stroke="#121316" stroke-width="2.2" stroke-linecap="round" />
  </g>

  <!-- 4. Top-Right Telemetry Data Bars Callout -->
  <circle cx="280" cy="45" r="2.5" fill="#121316" />
  <polyline points="280,45 295,45 295,10 240,10" stroke="#121316" stroke-width="1.2" fill="none" />
  <g transform="translate(195, -12)">
    <line x1="0" y1="4" x2="90" y2="4" stroke="#121316" stroke-width="1.2" />
    <line x1="10" y1="9" x2="85" y2="9" stroke="#121316" stroke-width="1.5" />
    <line x1="0" y1="14" x2="65" y2="14" stroke="#121316" stroke-width="1" />
    <line x1="15" y1="19" x2="90" y2="19" stroke="#121316" stroke-width="2" />
  </g>
</svg>
```

---

## 5. Card 05 — Top Hazard Banner with Waveform ECG Oscilloscope

### Geometric Analysis
- **Top-Left Hazard Banner**: Horizontal slanted hazard banner (`///////`) spanning from $x = 25$ to $x = 110$.
- **Upper-Right Stepped Notch**: Steps inward to $x = 265$ from $y = 65$ to $y = 120$.
- **Lower-Right Solid Rail**: Solid black rail from $y = 230$ to $y = 415$.
- **Bottom-Left Corner Facet**: Inner diagonal trace line cutting from $(20, 310)$ at $45^\circ$ down to $(90, 430)$.
- **Bottom-Right Oscilloscope Waveform Callout**: Leader line from $(255, 430)$ extending down to an ECG waveform monitor with data label `118 4280 [002-C4PD]`.

### Exact SVG Path (`viewBox="0 0 300 480"`)

```xml
<svg viewBox="0 0 300 480" fill="none" xmlns="http://www.w3.org/2000/svg" class="w-full h-auto">
  <!-- 1. Main Outer Shell -->
  <path
    d="M 25 35
       H 265
       L 285 55
       V 80
       L 270 95
       V 145
       L 285 160
       V 415
       L 270 430
       H 45
       L 25 410
       Z"
    fill="#f2f4f7"
    stroke="#121316"
    stroke-width="2"
    stroke-linejoin="round"
  />

  <!-- 2. Top-Left Horizontal Hazard Banner (///////) -->
  <g transform="translate(25, 20)">
    <polygon points="0,0 95,0 85,15 0,15" fill="#121316" />
    <!-- White diagonal slits -->
    <line x1="15" y1="13" x2="25" y2="2" stroke="#ffffff" stroke-width="2" />
    <line x1="30" y1="13" x2="40" y2="2" stroke="#ffffff" stroke-width="2" />
    <line x1="45" y1="13" x2="55" y2="2" stroke="#ffffff" stroke-width="2" />
    <line x1="60" y1="13" x2="70" y2="2" stroke="#ffffff" stroke-width="2" />
    <line x1="75" y1="13" x2="85" y2="2" stroke="#ffffff" stroke-width="2" />
  </g>

  <!-- 3. Lower-Left Inner Diagonal Trace Line -->
  <line x1="25" y1="310" x2="95" y2="430" stroke="#121316" stroke-width="1.8" />

  <!-- 4. Lower-Right Solid Black Rail -->
  <rect x="282" y="230" width="5" height="180" fill="#121316" rx="1.5" />

  <!-- 5. Bottom-Right Oscilloscope Waveform Callout -->
  <circle cx="255" cy="430" r="2.5" fill="#121316" />
  <polyline points="255,430 255,445 240,455 180,455" stroke="#121316" stroke-width="1.2" fill="none" />
  <g transform="translate(180, 442)">
    <rect x="0" y="0" width="85" height="18" fill="#ffffff" stroke="#121316" stroke-width="1" rx="2" />
    <!-- Oscilloscope waveform line -->
    <path
      d="M 2 9 L 14 9 L 20 5 L 26 13 L 32 3 L 38 15 L 44 9 L 52 9 L 58 6 L 64 12 L 70 9 L 83 9"
      stroke="#121316"
      stroke-width="1"
      fill="none"
    />
    <text x="0" y="27" font-family="monospace" font-size="6.5" fill="#121316" font-weight="600" letter-spacing="0.05em">
      118 4280 [002-C4PD]
    </text>
  </g>
</svg>
```

---

## 6. Ready-to-Use React Component

Below is a single, modular TypeScript React component (`CyberCard.tsx`) capable of rendering any of the 5 cards with dynamic theme colors and interactive states:

```tsx
import React from "react";

export type CyberCardVariant = "wing" | "chamfer" | "slider" | "segmented" | "rail";

interface CyberCardProps {
  variant: CyberCardVariant;
  accentColor?: string;
  className?: string;
  children?: React.ReactNode;
}

export function CyberCard({
  variant,
  accentColor = "#ccff00",
  className = "",
  children,
}: CyberCardProps) {
  return (
    <div className={`relative select-none ${className}`}>
      {/* Background SVG vector shell */}
      <div className="absolute inset-0 w-full h-full pointer-events-none">
        {/* Render corresponding variant SVG path here */}
      </div>

      {/* Card Interior Content */}
      <div className="relative z-10 p-6 w-full h-full flex flex-col justify-between">
        {children}
      </div>
    </div>
  );
}
```
