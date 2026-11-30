import { useState, useEffect } from "react";
import { useSystemTelemetry } from "../../hooks/useSystemTelemetry";

interface SystemStatusHUDProps {
  className?: string;
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B/s";
  const k = 1024;
  const sizes = ["B/s", "KB/s", "MB/s", "GB/s"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
}

export function SystemStatusHUD({ className = "" }: SystemStatusHUDProps) {
  const { telemetry } = useSystemTelemetry(4500);

  // Real-time digital clock state
  const [currentTime, setCurrentTime] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const timeString = currentTime.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });

  const dateString = currentTime
    .toLocaleDateString([], {
      weekday: "short",
      day: "2-digit",
      month: "short",
      year: "numeric",
    })
    .toUpperCase();

  // Fallbacks if data is still loading
  const cpuPercent = telemetry?.cpu.percent ?? 0;
  const cpuFreq = telemetry?.cpu.freq_mhz ? `${(telemetry.cpu.freq_mhz / 1000).toFixed(2)} GHz` : "—";
  const cpuCores = telemetry?.cpu.cores ?? 0;

  const ramPercent = telemetry?.memory.percent ?? 0;
  const ramUsed = telemetry?.memory.used_gb ? `${telemetry.memory.used_gb.toFixed(1)} GB` : "—";
  const ramTotal = telemetry?.memory.total_gb ? `${telemetry.memory.total_gb.toFixed(1)} GB` : "—";

  const gpuName = telemetry?.gpu.available
    ? telemetry.gpu.name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", "")
    : "OFFLINE";
  const gpuUtil = telemetry?.gpu.util_percent ?? 0;
  const vramPercent = telemetry?.gpu.vram_percent ?? 0;
  const vramUsed = telemetry?.gpu.vram_used_mb ? `${(telemetry.gpu.vram_used_mb / 1024).toFixed(1)} GB` : "0 GB";
  const vramTotal = telemetry?.gpu.vram_total_mb ? `${(telemetry.gpu.vram_total_mb / 1024).toFixed(1)} GB` : "0 GB";
  const gpuTemp = telemetry?.gpu.temp_c ? `${Math.round(telemetry.gpu.temp_c)}°C` : null;

  const netRx = telemetry?.network ? formatBytes(telemetry.network.rx_bytes_per_sec) : "0 KB/s";
  const netTx = telemetry?.network ? formatBytes(telemetry.network.tx_bytes_per_sec) : "0 KB/s";

  return (
    <aside
      aria-label="System Hardware Status HUD"
      className={`relative z-20 select-none ${className}`}
    >
      {/* Outer Cyberpunk Card 01 Silhouette Container (No Back Glow) */}
      <div className="relative w-[304px] sm:w-[314px] h-[432px]">
        {/* SVG Vector Background Frame: Card 01 (Asymmetrical Stepped Wing) */}
        <svg
          viewBox="0 0 314 432"
          className="absolute inset-0 w-full h-full pointer-events-none overflow-visible"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="card01BgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#0b0e14" stopOpacity="0.96" />
              <stop offset="100%" stopColor="#05070a" stopOpacity="0.98" />
            </linearGradient>
            <linearGradient id="card01BorderGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ffd700" />
              <stop offset="50%" stopColor="#ffea75" />
              <stop offset="100%" stopColor="#d4af37" />
            </linearGradient>
          </defs>

          {/* 1. Main Outer Hull: Proportional Card 01 Geometry from Reference Image */}
          <path
            d="M 44 16
               H 284
               L 298 30
               V 160
               L 308 170
               V 396
               L 288 416
               H 34
               L 14 396
               V 330
               L 28 316
               V 32
               L 44 16
               Z"
            fill="url(#card01BgGrad)"
            stroke="url(#card01BorderGrad)"
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          {/* 2. Top-Right Corner Tech Accent */}
          <line x1="272" y1="16" x2="284" y2="16" stroke="#ffd700" strokeWidth="3" />
          <circle cx="298" cy="30" r="1.5" fill="#ffd700" />

          {/* 3. Bottom Solid Gold Accent Module & Seamless Trace Line */}
          <polygon
            points="14,330 14,396 34,416 288,416 288,360 44,360"
            fill="url(#card01BorderGrad)"
          />
          <path
            d="M 14 330 L 44 360 H 288 V 416"
            stroke="#121316"
            strokeWidth="1.6"
            fill="none"
          />
        </svg>

        {/* Interior Telemetry Content (Centered alignment & padding inside usable Card 01 area) */}
        <div className="absolute left-[34px] right-[16px] top-[22px] bottom-[76px] flex flex-col justify-between px-2.5 py-1 z-10 overflow-hidden">
          {/* Header (Centered, No Tag, No Dot) */}
          <div className="flex items-center justify-center border-b border-white/10 pb-1.5 shrink-0 text-center">
            <span className="font-display text-xs font-normal tracking-[0.2em] text-[#e5e7e0]">
              SYS.TELEMETRY
            </span>
          </div>

          {/* Cyberpunk Live Digital Clock Section (Centered) */}
          <div className="bg-black/50 p-2 rounded border border-[#ffd700]/20 flex flex-col items-center justify-center text-center shrink-0">
            <span className="font-mono text-lg font-black tracking-widest text-[#ffd700]">
              {timeString}
            </span>
            <div className="flex items-center justify-center space-x-2 pt-0.5">
              <span className="font-mono text-[8.5px] tracking-wider text-[#a6aba2]">
                {dateString}
              </span>
              <span className="text-[#ffd700]/60 text-[8px]">·</span>
              <span className="text-emerald-400 font-mono text-[8px] tracking-wider">
                CHRONO // OK
              </span>
            </div>
          </div>

          {/* 1. CPU Section */}
          <div className="space-y-1 shrink-0">
            <div className="flex items-center justify-between font-mono text-[10.5px]">
              <span className="flex items-center space-x-1.5 text-p-text-secondary">
                <span className="font-bold tracking-wider text-[#ffd700]">CPU</span>
                <span className="text-[8.5px] text-p-text-muted">({cpuCores}C · {cpuFreq})</span>
              </span>
              <span className="font-bold text-[#e5e7e0]">{cpuPercent.toFixed(1)}%</span>
            </div>
            {/* Segmented Cyberpunk Bar */}
            <div className="h-1.5 w-full bg-white/5 rounded-sm overflow-hidden flex space-x-0.5 p-[1px]">
              <div
                className="h-full bg-gradient-to-r from-[#ffd700] to-[#f59e0b] transition-all duration-500 ease-out rounded-sm"
                style={{ width: `${Math.min(cpuPercent, 100)}%` }}
              />
            </div>
          </div>

          {/* 2. GPU Section */}
          <div className="space-y-1 shrink-0">
            <div className="flex items-center justify-between font-mono text-[10.5px]">
              <span className="flex items-center space-x-1.5 text-p-text-secondary">
                <span className="font-bold tracking-wider truncate max-w-[125px] text-[#ffd700]" title={gpuName}>
                  {gpuName}
                </span>
                {gpuTemp && (
                  <span className="text-[8.5px] text-[#ffd700]/80 font-bold">[{gpuTemp}]</span>
                )}
              </span>
              <span className="font-bold text-[#ffd700]">{gpuUtil.toFixed(0)}%</span>
            </div>

            {/* VRAM readout */}
            <div className="flex items-center justify-between font-mono text-[8.5px] text-p-text-muted pt-0.5">
              <span>VRAM</span>
              <span>
                {vramUsed} / {vramTotal}
              </span>
            </div>
            <div className="h-1.5 w-full bg-white/5 rounded-sm overflow-hidden flex p-[1px]">
              <div
                className="h-full bg-gradient-to-r from-[#ffd700] to-[#f59e0b] transition-all duration-500 ease-out rounded-sm"
                style={{ width: `${Math.min(vramPercent, 100)}%` }}
              />
            </div>
          </div>

          {/* 3. Memory (RAM) Section */}
          <div className="space-y-1 shrink-0">
            <div className="flex items-center justify-between font-mono text-[10.5px]">
              <span className="font-bold tracking-wider text-[#ffd700]">MEMORY</span>
              <span className="font-bold text-[#e5e7e0]">
                {ramUsed} / {ramTotal} <span className="text-p-text-muted text-[9px]">({ramPercent.toFixed(0)}%)</span>
              </span>
            </div>
            <div className="h-1.5 w-full bg-white/5 rounded-sm overflow-hidden flex p-[1px]">
              <div
                className={`h-full transition-all duration-500 ease-out rounded-sm ${
                  ramPercent > 85
                    ? "bg-rose-500"
                    : ramPercent > 70
                    ? "bg-amber-400"
                    : "bg-emerald-400"
                }`}
                style={{ width: `${Math.min(ramPercent, 100)}%` }}
              />
            </div>
          </div>

          {/* 4. Network Section */}
          <div className="pt-1 border-t border-white/10 space-y-0.5 font-mono text-[9.5px] shrink-0">
            <div className="flex items-center justify-between text-p-text-secondary">
              <span className="font-bold tracking-wider text-[#ffd700]">NET I/O</span>
              <span className="text-[8.5px] text-[#ffd700]/80 font-bold">ETH/WLAN</span>
            </div>
            <div className="grid grid-cols-2 gap-1.5 pt-0.5">
              <div className="flex items-center space-x-1 bg-white/5 px-1.5 py-0.5 rounded border border-white/5">
                <span className="text-emerald-400 font-bold">↓</span>
                <span className="text-p-text truncate">{netRx}</span>
              </div>
              <div className="flex items-center space-x-1 bg-white/5 px-1.5 py-0.5 rounded border border-white/5">
                <span className="text-[#ffd700] font-bold">↑</span>
                <span className="text-p-text truncate">{netTx}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}
