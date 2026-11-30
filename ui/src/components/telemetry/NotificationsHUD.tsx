import { ConfirmationData, ReminderData, TaskData } from "../../types";

interface NotificationsHUDProps {
  className?: string;
  confirmation?: ConfirmationData | null;
  reminders?: ReminderData[];
  tasks?: TaskData[];
  onOpenAgenda?: () => void;
}

export function NotificationsHUD({
  className = "",
  confirmation,
  reminders = [],
  tasks = [],
  onOpenAgenda,
}: NotificationsHUDProps) {
  const pendingReminders = reminders.filter((r) => !r.is_done).slice(0, 2);
  const pendingTasks = tasks.filter((t) => t.status !== "done").slice(0, 2);

  const totalCount =
    (confirmation ? 1 : 0) + pendingReminders.length + pendingTasks.length;

  return (
    <aside
      aria-label="System Notifications HUD"
      className={`relative z-20 select-none ${className}`}
    >
      {/* Outer Cyberpunk Card 02 Silhouette Container (No Back Glow) */}
      <div className="relative w-[304px] sm:w-[314px] h-[214px]">
        {/* SVG Vector Background Frame: Card 02 (Straight Right Edge & Solid Gold Ground Rail) */}
        <svg
          viewBox="0 0 314 214"
          className="absolute inset-0 w-full h-full pointer-events-none overflow-visible"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="card02BgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#0b0e14" stopOpacity="0.96" />
              <stop offset="100%" stopColor="#05070a" stopOpacity="0.98" />
            </linearGradient>
            <linearGradient id="card02BorderGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ffd700" />
              <stop offset="50%" stopColor="#ffea75" />
              <stop offset="100%" stopColor="#d4af37" />
            </linearGradient>
          </defs>

          {/* 1. Main Outer Hull: Straight Right Edge */}
          <path
            d="M 36 14
               H 255
               L 275 34
               V 176
               L 255 196
               H 36
               L 16 176
               V 34
               Z"
            fill="url(#card02BgGrad)"
            stroke="url(#card02BorderGrad)"
            strokeWidth="1.8"
            strokeLinejoin="round"
          />

          {/* 2. Lower-Left Solid Gold Ground Rail & Filled Accent */}
          <polygon
            points="16,138 44,138 44,196 36,196 16,176"
            fill="url(#card02BorderGrad)"
          />
          <line x1="16" y1="110" x2="16" y2="176" stroke="#ffd700" strokeWidth="3.5" strokeLinecap="round" />

          {/* 3. Lower-Left Inner Angled Trace Line */}
          <path
            d="M 16 110 L 44 138 V 196"
            stroke="#121316"
            strokeWidth="1.6"
            fill="none"
          />

          {/* 4. Top-Left Chamfer Vertex Dot */}
          <circle cx="36" cy="14" r="1.5" fill="#ffd700" />
        </svg>

        {/* Interior Notifications Content (Centered alignment inside Card 02 usable area) */}
        <div className="absolute left-[24px] right-[24px] top-[18px] bottom-[16px] flex flex-col space-y-2 z-10 overflow-hidden">
          {/* Header (Centered, No Tag, No Dot) */}
          <div className="flex items-center justify-center border-b border-white/10 pb-1.5 shrink-0 text-center">
            <span className="font-display text-xs font-normal tracking-[0.2em] text-[#e5e7e0]">
              NOTIFICATIONS
            </span>
          </div>

          {/* Notifications Feed */}
          <div className="space-y-1.5 max-h-[140px] overflow-y-auto pr-1">
            {/* 1. High Priority Confirmation Request */}
            {confirmation && (
              <div className="p-2 rounded bg-amber-500/10 border border-amber-400/40 flex flex-col items-center justify-center text-center space-y-0.5 animate-pulse">
                <div className="flex items-center justify-center space-x-2 font-mono text-[9.5px]">
                  <span className="text-amber-400 font-bold uppercase tracking-wider">
                    [CONFIRMATION REQUIRED]
                  </span>
                  <span className="text-amber-300 text-[8.5px]">TIER {confirmation.tier || 2}</span>
                </div>
                <p className="font-ui text-xs text-white font-medium line-clamp-2">
                  {confirmation.prompt || confirmation.action}
                </p>
              </div>
            )}

            {/* 2. Pending Reminders */}
            {pendingReminders.map((rem) => (
              <div
                key={rem.id}
                onClick={onOpenAgenda}
                className="p-1.5 rounded bg-white/5 hover:bg-white/10 border border-white/5 transition-colors cursor-pointer flex flex-col items-center justify-center text-center space-y-0.5"
              >
                <span className="font-mono text-[8.5px] text-[#ffd700] uppercase font-bold tracking-wider">
                  REMINDER {rem.remind_at && `// ${new Date(rem.remind_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`}
                </span>
                <span className="font-ui text-xs text-[#e5e7e0] truncate max-w-[240px]">
                  {rem.title}
                </span>
              </div>
            ))}

            {/* 3. Pending Tasks */}
            {pendingTasks.map((task) => (
              <div
                key={task.id}
                onClick={onOpenAgenda}
                className="p-1.5 rounded bg-white/5 hover:bg-white/10 border border-white/5 transition-colors cursor-pointer flex flex-col items-center justify-center text-center space-y-0.5"
              >
                <span className="font-mono text-[8.5px] text-[#00f0ff] uppercase font-bold tracking-wider">
                  TASK // {task.priority.toUpperCase()}
                </span>
                <span className="font-ui text-xs text-[#e5e7e0] truncate max-w-[240px]">
                  {task.title}
                </span>
              </div>
            ))}

            {/* Empty State */}
            {totalCount === 0 && (
              <div className="py-2.5 flex flex-col items-center justify-center text-center space-y-1">
                <span className="font-mono text-[9.5px] text-emerald-400 font-bold tracking-widest uppercase">
                  SYSTEM NOMINAL // FEED CLEAR
                </span>
                <span className="font-mono text-[8.5px] text-p-text-muted">
                  No active alerts or pending scheduled actions.
                </span>
              </div>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}
