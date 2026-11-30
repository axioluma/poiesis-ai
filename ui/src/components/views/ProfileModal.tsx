import { useEffect } from "react";
import {
  HardDrive,
  Database,
  ShieldCheck,
  CheckCircle2,
  ChevronLeft,
  Eye,
  Lock,
  Fingerprint,
  Activity,
  Cpu,
} from "lucide-react";

interface ProfileModalProps {
  isOpen?: boolean;
  onClose: () => void;
  connected: boolean;
  privacyMode: string;
}

export function ProfileModal({
  isOpen = true,
  onClose,
  connected,
  privacyMode,
}: ProfileModalProps) {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  if (!isOpen) return null;

  return (
    <div className="flex-1 flex flex-col h-full w-full overflow-y-auto bg-[#0b0d12] text-slate-200 select-none p-3 sm:p-5 lg:p-6 font-ui relative">
      {/* Background Precision Crosshairs */}
      <span className="absolute top-3 left-3 font-mono text-[10px] text-slate-600 select-none pointer-events-none">+</span>
      <span className="absolute top-3 right-3 font-mono text-[10px] text-slate-600 select-none pointer-events-none">+</span>
      <span className="absolute bottom-3 left-3 font-mono text-[10px] text-slate-600 select-none pointer-events-none">+</span>
      <span className="absolute bottom-3 right-3 font-mono text-[10px] text-slate-600 select-none pointer-events-none">+</span>

      {/* ========================================================================= */}
      {/* 1. VIEW HEADER (HUD Breadcrumb & Return Action)                           */}
      {/* ========================================================================= */}
      <header className="flex items-center justify-between pb-4 mb-4 sm:mb-6 border-b border-slate-800/80 shrink-0">
        <div className="flex items-center space-x-3">
          <button
            type="button"
            onClick={onClose}
            title="Return to Mainframe"
            className="p-1.5 rounded bg-slate-900 border border-slate-700/70 hover:border-slate-500 text-slate-400 hover:text-slate-100 transition cursor-pointer p-focus-ring"
            aria-label="Return to Mainframe"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center space-x-2">
              <span className="font-mono text-[10px] font-bold tracking-widest text-[#e62846] uppercase">
                // SYS // PERSONNEL_SECURITY_DOSSIER
              </span>
              <span className="text-slate-700">·</span>
              <span className="font-mono text-[10px] text-slate-400">AUTH: ROOT_SOVEREIGN</span>
            </div>
            <h1 className="font-mono font-bold text-sm sm:text-base tracking-wider uppercase text-slate-100">
              Operator Credentials & Hardware Enclave
            </h1>
          </div>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="flex items-center space-x-2 px-3 py-1.5 rounded bg-slate-900 border border-slate-700/80 hover:border-[#e62846]/60 text-slate-300 hover:text-white transition cursor-pointer font-mono text-xs"
        >
          <span>[RETURN TO MAINFRAME]</span>
        </button>
      </header>

      {/* ========================================================================= */}
      {/* 2. MAIN 3-COLUMN WORKBENCH (AGITO CORP INDUSTRIAL IDENTITY)               */}
      {/* ========================================================================= */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 w-full max-w-7xl mx-auto my-auto items-start pb-6">
        
        {/* ===================================================================== */}
        {/* COLUMN 1: LEFT STACKED ASYMMETRIC CREDENTIAL CARDS                    */}
        {/* ===================================================================== */}
        <div className="lg:col-span-4 flex flex-col space-y-5">
          
          {/* Card 1: Dark Slate Primary Operator Credential */}
          <div className="relative rounded-xl bg-[#141720] border border-slate-700/70 overflow-hidden shadow-lg p-5">
            {/* Top-Left Folder Tab Graphic */}
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                {/* AGITO Geometric Logo Chevron */}
                <svg className="w-5 h-5 text-[#e62846]" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 2L2 22h5l5-10 5 10h5L12 2z" />
                </svg>
                <div className="font-mono font-bold text-xs tracking-wider text-white">
                  AGITO <span className="text-slate-500 text-[10px]">CORP</span>
                </div>
              </div>
              <span className="font-mono text-[9px] text-slate-500">SEC_ID // 01</span>
            </div>

            {/* Operative Name & Role Pill */}
            <div className="mt-4">
              <span className="font-mono text-[9px] tracking-widest text-slate-400 uppercase block">
                PRIMARY OPERATIVE CALLSIGN
              </span>
              <h2 className="font-mono font-bold text-base text-white tracking-wider mt-0.5">
                LOCAL OPERATOR
              </h2>
              <div className="inline-flex items-center px-2 py-0.5 rounded bg-[#e62846]/15 border border-[#e62846]/40 text-[#e62846] text-[10px] font-mono font-semibold tracking-wider uppercase mt-1.5">
                DISPATCHER // SOVEREIGN
              </div>
            </div>

            {/* Cryptographic 2D Matrix Blocks & Faint Isometric Watermark */}
            <div className="mt-6 pt-4 border-t border-slate-800/80 flex items-center justify-between">
              {/* Dual 2D Matrix QR-style Data Blocks */}
              <div className="flex space-x-2">
                <div className="w-10 h-10 bg-slate-900 border border-slate-700/80 p-1 grid grid-cols-4 gap-0.5">
                  {[1,0,1,1,0,1,0,1,1,1,0,0,1,0,1,1].map((b, i) => (
                    <span key={i} className={`rounded-[1px] ${b ? "bg-white" : "bg-slate-900"}`} />
                  ))}
                </div>
                <div className="w-10 h-10 bg-slate-900 border border-slate-700/80 p-1 grid grid-cols-4 gap-0.5">
                  {[0,1,1,0,1,1,0,1,0,0,1,1,1,1,0,1].map((b, i) => (
                    <span key={i} className={`rounded-[1px] ${b ? "bg-[#e62846]" : "bg-slate-900"}`} />
                  ))}
                </div>
              </div>

              {/* Laser-Etched Watermark Graphic */}
              <svg className="w-24 h-12 opacity-25" viewBox="0 0 100 50" fill="none" stroke="#64748b" strokeWidth="1.2">
                <path d="M10,40 L30,20 L50,40 L70,20 L90,40" />
                <path d="M30,20 L50,0 L70,20" />
                <circle cx="50" cy="20" r="4" fill="#64748b" />
              </svg>
            </div>

            {/* Card Registration Micro-Print */}
            <div className="flex items-center justify-between text-[8px] font-mono text-slate-500 mt-3 pt-2 border-t border-slate-800/40">
              <span>▼ REG_ALIGN_01</span>
              <span>TV_004746_0016</span>
              <span>▲ ROOT</span>
            </div>
          </div>

          {/* Card 2: High-Contrast Crimson Security Governance Card */}
          <div className="relative rounded-xl bg-[#c22038] border border-[#ff4763]/40 overflow-hidden shadow-lg p-5 text-white">
            <div className="flex items-center justify-between pb-3 border-b border-white/20">
              <div className="flex items-center space-x-2">
                <svg className="w-5 h-5 text-white" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 2L2 22h5l5-10 5 10h5L12 2z" />
                </svg>
                <div className="font-mono font-bold text-xs tracking-wider text-white">
                  AGITO <span className="text-white/60 text-[10px]">GOVERNANCE</span>
                </div>
              </div>
              <span className="font-mono text-[9px] text-white/70">SEC_ID // 02</span>
            </div>

            <div className="mt-4">
              <span className="font-mono text-[9px] tracking-widest text-white/70 uppercase block">
                SECURITY ENCLAVE CLEARANCE
              </span>
              <h2 className="font-mono font-bold text-base text-white tracking-wider mt-0.5">
                ZERO CLOUD SYNC
              </h2>
              <div className="inline-flex items-center px-2 py-0.5 rounded bg-black/30 border border-white/30 text-white text-[10px] font-mono font-semibold tracking-wider uppercase mt-1.5">
                ADMINISTRATOR // ENCLAVE
              </div>
            </div>

            {/* Cryptographic Data Strip */}
            <div className="mt-6 pt-4 border-t border-white/20 flex items-center justify-between">
              <div className="font-mono text-[9px] text-white/80 space-y-0.5">
                <div>• LOCALHOST_ONLY: TRUE</div>
                <div>• AUDIO_INGRESS: SILERO_VAD</div>
                <div>• EGRESS_LOCK: ENGAGED</div>
              </div>

              <div className="w-12 h-10 bg-black/40 border border-white/30 p-1 grid grid-cols-4 gap-0.5">
                {[1,1,0,1,0,1,1,1,1,0,1,0,0,1,1,1].map((b, i) => (
                  <span key={i} className={`rounded-[1px] ${b ? "bg-white" : "bg-transparent"}`} />
                ))}
              </div>
            </div>

            <div className="flex items-center justify-between text-[8px] font-mono text-white/60 mt-3 pt-2 border-t border-white/20">
              <span>▼ ENCLAVE_SECURED</span>
              <span>100% AIR-GAPPED</span>
              <span>▲ VERIFIED</span>
            </div>
          </div>
        </div>

        {/* ===================================================================== */}
        {/* COLUMN 2: CENTER HEAVY ELECTRONIC BADGE HARDWARE TERMINAL             */}
        {/* ===================================================================== */}
        <div className="lg:col-span-4 flex flex-col items-center">
          
          {/* Top Lanyard Strap Anchor Clip */}
          <div className="w-32 h-9 bg-[#1a1f29] border border-slate-700/80 rounded-t-lg flex flex-col items-center justify-center relative shadow-md">
            <div className="w-10 h-1.5 bg-[#e62846] rounded-full mb-1" />
            <div className="font-mono text-[9px] font-bold tracking-widest text-slate-300 uppercase">
              AGITO // CLIP
            </div>
            {/* Clamp Screws */}
            <div className="absolute left-2.5 top-3 w-1.5 h-1.5 rounded-full bg-slate-700 border border-slate-900" />
            <div className="absolute right-2.5 top-3 w-1.5 h-1.5 rounded-full bg-slate-700 border border-slate-900" />
          </div>

          {/* Main Chamfered Hardware Terminal Casing */}
          <div
            className="w-full max-w-sm bg-[#161a23] border border-slate-700/80 rounded-xl p-4 sm:p-5 flex flex-col relative shadow-2xl"
            style={{
              clipPath: "polygon(0 0, calc(100% - 24px) 0, 100% 24px, 100% 100%, 24px 100%, 0 calc(100% - 24px))",
            }}
          >
            {/* Top Status Bar with Coral Brand Emblem */}
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-1.5">
                <span className="w-2 h-2 rounded-full bg-[#e62846]" />
                <span className="font-mono text-[10px] text-slate-300 font-bold uppercase tracking-wider">
                  TERMINAL // ONLINE
                </span>
              </div>
              <div className="font-mono text-[9px] text-[#e62846] border border-[#e62846]/40 px-1.5 py-0.2 rounded bg-[#e62846]/10">
                CHIP: SEC-8000
              </div>
            </div>

            {/* Recessed Screen Area: Halftone Dithered Operator Portrait */}
            <div className="mt-4 rounded-lg bg-[#0d1016] border border-slate-800 p-3 flex space-x-3 relative overflow-hidden">
              {/* Scanline Texture Overlay */}
              <div
                className="absolute inset-0 pointer-events-none opacity-10 bg-repeat"
                style={{
                  backgroundImage: "linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px)",
                  backgroundSize: "100% 3px",
                }}
              />

              {/* Left Telemetry Rail Icons */}
              <div className="flex flex-col justify-between py-1 border-r border-slate-800/80 pr-2.5 shrink-0 text-slate-500">
                <Eye className="w-3.5 h-3.5 text-slate-400" />
                <Lock className="w-3.5 h-3.5 text-[#e62846]" />
                <Fingerprint className="w-3.5 h-3.5 text-slate-400" />
                <Activity className="w-3.5 h-3.5 text-emerald-400" />
              </div>

              {/* Dithered Matrix Operator Avatar Graphic */}
              <div className="flex-1 flex flex-col items-center justify-center p-2">
                <div className="w-28 h-32 rounded bg-[#131722] border border-slate-700/60 p-2 flex flex-col items-center justify-center relative">
                  {/* Stylized Halftone Grid Face */}
                  <div className="grid grid-cols-7 gap-1.5 opacity-80">
                    {[
                      0,0,1,1,1,0,0,
                      0,1,1,1,1,1,0,
                      1,1,0,1,0,1,1,
                      1,1,1,1,1,1,1,
                      0,1,0,0,0,1,0,
                      0,1,1,1,1,1,0,
                      0,0,1,1,1,0,0,
                      0,1,1,1,1,1,0,
                    ].map((dot, idx) => (
                      <span
                        key={idx}
                        className={`w-1.5 h-1.5 rounded-full ${
                          dot ? "bg-slate-300" : "bg-transparent"
                        }`}
                      />
                    ))}
                  </div>
                  <div className="font-mono text-[8px] text-slate-500 uppercase tracking-widest mt-2">
                    BIOMETRIC_OK
                  </div>
                </div>
              </div>
            </div>

            {/* Operator Identification & Barcode Strip */}
            <div className="mt-4 bg-[#0e1219] rounded-lg border border-slate-800 p-3">
              <div className="flex items-center justify-between text-xs font-mono">
                <span className="font-bold text-white tracking-wider">LOCAL OPERATOR</span>
                <span className="text-[10px] text-slate-400">AUTH: LVL 05</span>
              </div>

              {/* High-Density 1D Barcode Graphic */}
              <div className="mt-2.5 flex items-center justify-between h-7 bg-white p-1 rounded-sm">
                {[
                  3,1,2,1,1,3,2,1,1,2,3,1,2,1,3,1,1,2,1,3,2,1,2,3,1,1,2,1,3,1,2,3,1,1,2,3
                ].map((w, idx) => (
                  <span
                    key={idx}
                    className="bg-black h-full"
                    style={{ width: `${w}px` }}
                  />
                ))}
              </div>
              <div className="flex justify-between text-[8px] font-mono text-slate-500 mt-1">
                <span>[OP-004746-0016]</span>
                <span>DEVICE_BOUND</span>
              </div>
            </div>

            {/* Bottom 5-Dot Alignment Matrix & Heat-sink Vent */}
            <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between">
              <div className="flex space-x-1">
                <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                <div className="w-1.5 h-1.5 rounded-full bg-slate-600" />
              </div>
              <span className="font-mono text-[9px] text-slate-500">HEATSINK_VENT // PASSIVE</span>
            </div>
          </div>

          {/* Exposed Gold PCB Expansion Bus Fingers */}
          <div className="w-48 h-5 bg-[#12151c] border-x border-b border-slate-700/80 rounded-b-md flex justify-between px-2 pt-0.5">
            {[1,2,3,4,5,6,7,8,9,10,11,12].map((pin) => (
              <div
                key={pin}
                className="w-2 h-3.5 bg-gradient-to-b from-[#d4af37] to-[#aa8c2c] rounded-b-[1px] shadow-sm"
              />
            ))}
          </div>
        </div>

        {/* ===================================================================== */}
        {/* COLUMN 3: RIGHT CLEARANCE FOLIO ("SPECIAL INSTRUCTIONS FOR OPERATOR") */}
        {/* ===================================================================== */}
        <div className="lg:col-span-4 flex flex-col">
          <div className="rounded-xl bg-[#12151e] border border-slate-700/70 p-5 relative overflow-hidden shadow-xl">
            {/* Red Accent Bracket Header */}
            <div className="border-l-4 border-[#e62846] pl-3 py-1">
              <span className="font-mono text-[9px] text-[#e62846] font-bold uppercase tracking-widest block">
                PERSONNEL PROTOCOL
              </span>
              <h2 className="font-mono font-bold text-sm sm:text-base text-white tracking-wider uppercase">
                SPECIAL INSTRUCTIONS
              </h2>
              <span className="font-mono text-[10px] text-slate-400 uppercase tracking-widest block">
                FOR SOVEREIGN OPERATOR
              </span>
            </div>

            {/* Directive 1: Local-First Architecture */}
            <div className="mt-5 space-y-2 text-xs leading-relaxed text-slate-300 font-sans">
              <p>
                Poiesis operates strictly on a <strong className="text-white">Local-First sovereign architecture</strong>.
                Zero biometric data, acoustic recordings, or conversational transcripts ever exit this host machine.
              </p>
            </div>

            {/* Verified Subsystems Telemetry */}
            <div className="mt-5 space-y-2.5">
              <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400 block border-b border-slate-800 pb-1">
                // VERIFIED_LOCAL_SUBSYSTEMS
              </span>

              {/* Core Runtime */}
              <div className="flex items-center justify-between p-2.5 rounded bg-[#161a24] border border-slate-800 font-mono text-xs">
                <div className="flex items-center space-x-2">
                  <HardDrive className="w-3.5 h-3.5 text-slate-400" />
                  <span className="text-white">Poiesis Runtime</span>
                </div>
                <span className={`flex items-center space-x-1.5 text-[11px] ${connected ? "text-emerald-400" : "text-rose-400"}`}>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{connected ? "ONLINE (8000)" : "STANDBY"}</span>
                </span>
              </div>

              {/* Persistence Service */}
              <div className="flex items-center justify-between p-2.5 rounded bg-[#161a24] border border-slate-800 font-mono text-xs">
                <div className="flex items-center space-x-2">
                  <Database className="w-3.5 h-3.5 text-slate-400" />
                  <span className="text-white">Vector Memory DB</span>
                </div>
                <span className="flex items-center space-x-1.5 text-[11px] text-emerald-400">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>SYNCED</span>
                </span>
              </div>

              {/* Privacy Governance */}
              <div className="flex items-center justify-between p-2.5 rounded bg-[#161a24] border border-slate-800 font-mono text-xs">
                <div className="flex items-center space-x-2">
                  <ShieldCheck className="w-3.5 h-3.5 text-[#e62846]" />
                  <span className="text-white">Privacy Governance</span>
                </div>
                <span className="text-[10px] text-[#e62846] font-bold px-1.5 py-0.2 rounded bg-[#e62846]/10 border border-[#e62846]/30 uppercase">
                  {privacyMode}
                </span>
              </div>

              {/* Physical Audio Devices */}
              <div className="flex items-center justify-between p-2.5 rounded bg-[#161a24] border border-slate-800 font-mono text-xs">
                <div className="flex items-center space-x-2">
                  <Cpu className="w-3.5 h-3.5 text-slate-400" />
                  <span className="text-white">Voice Pipeline</span>
                </div>
                <span className="text-[10px] text-emerald-400 font-bold uppercase">
                  SILERO + KOKORO
                </span>
              </div>
            </div>

            {/* Cryptographic Corporate Seal */}
            <div className="mt-6 pt-4 border-t border-slate-800 flex items-center justify-between">
              <div className="flex items-center space-x-2 text-[#e62846] font-mono text-xs">
                <span className="text-base">◎</span>
                <span className="font-bold tracking-wider">SAKKAI-O // SOVEREIGN</span>
              </div>
              <span className="font-mono text-[9px] text-slate-500 uppercase">
                CLEARANCE: UNRESTRICTED
              </span>
            </div>
          </div>
        </div>

      </div>

      {/* ========================================================================= */}
      {/* 3. FOOTER CALIBRATION TICK LINE                                           */}
      {/* ========================================================================= */}
      <footer className="mt-auto pt-3 border-t border-slate-800/80 flex items-center justify-between text-[9px] font-mono text-slate-500 shrink-0">
        <div className="flex items-center space-x-2">
          <span>// AGITO_CORP_HARDWARE_SPEC_v4.2</span>
          <span>·</span>
          <span>SYSTEM_SOVEREIGN: ENGAGED</span>
        </div>
        {/* Calibration Ticks */}
        <div className="flex space-x-1 opacity-40">
          {[...Array(24)].map((_, i) => (
            <span key={i} className="w-0.5 h-2 bg-slate-400" />
          ))}
        </div>
        <span>ENCLAVE: LOCALHOST</span>
      </footer>
    </div>
  );
}
