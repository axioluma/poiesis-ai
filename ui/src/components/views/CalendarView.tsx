import React, { useState, useMemo } from "react";
import {
  Calendar as CalendarIcon,
  CheckSquare,
  Bell,
  Clock,
  Trash2,
  Check,
  RefreshCw,
  AlertTriangle,
  ChevronLeft,
  MapPin,
  Repeat,
  Sparkles,
  Layers,
} from "lucide-react";
import { TaskData, CalendarEventData, ReminderData } from "../../types";

export type CalendarFilterType = "all" | "tasks" | "schedules" | "reminders";

// =============================================================================
// TYPED PRESENTATION ADAPTER PRESERVING SOURCE RECORD INTEGRITY
// =============================================================================
export type NormalizedAgendaKind = "task" | "schedule" | "reminder";

export interface NormalizedAgendaItem {
  id: string;
  kind: NormalizedAgendaKind;
  title: string;
  description?: string | null;
  displayDate?: string | null;
  rawDate?: string | null;
  isDone?: boolean;
  isAllDay?: boolean;
  location?: string | null;
  priority?: string | null;
  recurrenceRule?: string | null;
  sourceTask?: TaskData;
  sourceSchedule?: CalendarEventData;
  sourceReminder?: ReminderData;
}

interface CalendarViewProps {
  tasks: TaskData[];
  schedules: CalendarEventData[];
  reminders: ReminderData[];
  isLoading: boolean;
  errors?: {
    tasks?: string | null;
    schedules?: string | null;
    reminders?: string | null;
  };
  initialFilter?: CalendarFilterType;
  onRefresh: () => void;
  onToggleTask: (id: string) => Promise<boolean>;
  onDeleteTask: (id: string) => Promise<boolean>;
  onDeleteSchedule: (id: string) => Promise<boolean>;
  onToggleReminder: (id: string) => Promise<boolean>;
  onDeleteReminder: (id: string) => Promise<boolean>;
  onReturnHome?: () => void;
  formatDateTime: (iso?: string | null) => string;
}

export function CalendarView({
  tasks,
  schedules,
  reminders,
  isLoading,
  errors = {},
  initialFilter = "all",
  onRefresh,
  onToggleTask,
  onDeleteTask,
  onDeleteSchedule,
  onToggleReminder,
  onDeleteReminder,
  onReturnHome,
  formatDateTime,
}: CalendarViewProps) {
  const [activeFilter, setActiveFilter] = useState<CalendarFilterType>(initialFilter);

  // Modal confirmation state for destructive deletion
  const [deleteTarget, setDeleteTarget] = useState<NormalizedAgendaItem | null>(null);
  const [isDeletingInProgress, setIsDeletingInProgress] = useState(false);
  const [deleteErrorMessage, setDeleteErrorMessage] = useState<string | null>(null);

  // In-flight action tracking per record ID to prevent double submissions
  const [pendingActionIds, setPendingActionIds] = useState<Record<string, boolean>>({});

  // 1. Adapter Normalization
  const normalizedItems = useMemo<NormalizedAgendaItem[]>(() => {
    const list: NormalizedAgendaItem[] = [];

    // Normalize Tasks
    if (activeFilter === "all" || activeFilter === "tasks") {
      tasks.forEach((t) => {
        list.push({
          id: t.id,
          kind: "task",
          title: t.title,
          description: t.description,
          displayDate: t.due_at ? formatDateTime(t.due_at) : null,
          rawDate: t.due_at || null,
          isDone: t.status === "done",
          priority: t.priority,
          sourceTask: t,
        });
      });
    }

    // Normalize Schedules
    if (activeFilter === "all" || activeFilter === "schedules") {
      schedules.forEach((s) => {
        const startFormatted = formatDateTime(s.start_at);
        const endFormatted = s.end_at ? formatDateTime(s.end_at) : null;
        const displayDate = endFormatted ? `${startFormatted} - ${endFormatted}` : startFormatted;

        list.push({
          id: s.id,
          kind: "schedule",
          title: s.title,
          description: s.description,
          displayDate,
          rawDate: s.start_at,
          isAllDay: s.is_all_day,
          location: s.location,
          sourceSchedule: s,
        });
      });
    }

    // Normalize Reminders
    if (activeFilter === "all" || activeFilter === "reminders") {
      reminders.forEach((r) => {
        list.push({
          id: r.id,
          kind: "reminder",
          title: r.title,
          displayDate: r.remind_at ? formatDateTime(r.remind_at) : null,
          rawDate: r.remind_at || null,
          isDone: r.is_done,
          recurrenceRule: r.recurrence_rule,
          sourceReminder: r,
        });
      });
    }

    // 2. Safe Date Sorting: Sort parseable timestamps chronologically; undated items placed stably
    return list.sort((a, b) => {
      // Completed items placed below pending
      if (a.isDone !== b.isDone) {
        return a.isDone ? 1 : -1;
      }

      if (a.rawDate && b.rawDate) {
        const timeA = new Date(a.rawDate).getTime();
        const timeB = new Date(b.rawDate).getTime();
        if (!isNaN(timeA) && !isNaN(timeB)) {
          return timeA - timeB;
        }
      }
      if (a.rawDate && !b.rawDate) return -1;
      if (!a.rawDate && b.rawDate) return 1;
      return a.title.localeCompare(b.title);
    });
  }, [tasks, schedules, reminders, activeFilter, formatDateTime]);

  // Check partial vs total failure
  const hasTaskError = Boolean(errors.tasks);
  const hasScheduleError = Boolean(errors.schedules);
  const hasReminderError = Boolean(errors.reminders);
  const isTotalFailure =
    hasTaskError &&
    hasScheduleError &&
    hasReminderError &&
    tasks.length === 0 &&
    schedules.length === 0 &&
    reminders.length === 0;
  const isPartialFailure =
    (hasTaskError || hasScheduleError || hasReminderError) && !isTotalFailure;

  // Handle completion toggle
  const handleToggleComplete = async (item: NormalizedAgendaItem, e: React.MouseEvent) => {
    e.stopPropagation();
    if (pendingActionIds[item.id]) return;

    setPendingActionIds((prev) => ({ ...prev, [item.id]: true }));
    try {
      if (item.kind === "task") {
        await onToggleTask(item.id);
      } else if (item.kind === "reminder") {
        await onToggleReminder(item.id);
      }
    } catch {
      // Error surfaced in console / state
    } finally {
      setPendingActionIds((prev) => ({ ...prev, [item.id]: false }));
    }
  };

  // Open delete confirmation modal
  const handleInitiateDelete = (item: NormalizedAgendaItem, e: React.MouseEvent) => {
    e.stopPropagation();
    setDeleteErrorMessage(null);
    setDeleteTarget(item);
  };

  // Confirm delete execution
  const handleConfirmDelete = async () => {
    if (!deleteTarget || isDeletingInProgress) return;
    setIsDeletingInProgress(true);
    setDeleteErrorMessage(null);

    try {
      let success = false;
      if (deleteTarget.kind === "task") {
        success = await onDeleteTask(deleteTarget.id);
      } else if (deleteTarget.kind === "schedule") {
        success = await onDeleteSchedule(deleteTarget.id);
      } else if (deleteTarget.kind === "reminder") {
        success = await onDeleteReminder(deleteTarget.id);
      }

      if (success) {
        setDeleteTarget(null);
      } else {
        setDeleteErrorMessage("Deletion rejected by the server.");
      }
    } catch (err: any) {
      setDeleteErrorMessage(err.message || "Failed to delete record.");
    } finally {
      setIsDeletingInProgress(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full bg-p-void overflow-hidden text-p-text select-none">
      {/* ========================================================================= */}
      {/* 1. TOP HEADER                                                             */}
      {/* ========================================================================= */}
      <header className="px-5 py-3 border-b border-p-border-dark flex items-center justify-between shrink-0 bg-p-void/80 backdrop-blur-sm">
        <div className="flex items-center space-x-3 min-w-0">
          {onReturnHome && (
            <button
              type="button"
              onClick={onReturnHome}
              aria-label="Return to Core"
              className="p-1.5 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-signal transition cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}
          <div className="min-w-0">
            <div className="flex items-center space-x-2">
              <h1 className="font-heading text-sm md:text-base font-bold text-p-text-bright tracking-wider uppercase">
                Calendar Workspace
              </h1>
              <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-signal/10 border border-p-signal/30 text-p-signal font-semibold">
                SYS // AGENDA
              </span>
            </div>
            <p className="text-[11px] text-p-text-dim truncate">
              Tasks, schedules, and reminders in one unified agenda.
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3 shrink-0">
          <span className="font-mono text-[10px] text-p-text-muted hidden sm:inline-block">
            {normalizedItems.length} {normalizedItems.length === 1 ? "ENTRY" : "ENTRIES"}
          </span>
          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoading}
            title="Refresh calendar and agenda"
            className="p-2 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-text-bright transition cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin text-p-signal" : ""}`} />
          </button>
        </div>
      </header>

      {/* ========================================================================= */}
      {/* 2. FILTER PILLS & ASSISTANT WORKFLOW BANNER                               */}
      {/* ========================================================================= */}
      <div className="px-5 py-2.5 border-b border-p-border-dark bg-p-void/40 flex flex-wrap items-center justify-between gap-3 shrink-0">
        <nav aria-label="Agenda filters" className="flex items-center space-x-1.5">
          {(
            [
              { id: "all", label: "All", icon: <Layers className="w-3.5 h-3.5" /> },
              { id: "tasks", label: "Tasks", icon: <CheckSquare className="w-3.5 h-3.5" /> },
              { id: "schedules", label: "Schedules", icon: <CalendarIcon className="w-3.5 h-3.5" /> },
              { id: "reminders", label: "Reminders", icon: <Bell className="w-3.5 h-3.5" /> },
            ] as const
          ).map((filter) => {
            const isActive = activeFilter === filter.id;
            return (
              <button
                key={filter.id}
                type="button"
                onClick={() => setActiveFilter(filter.id)}
                className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-mono transition cursor-pointer ${
                  isActive
                    ? "bg-p-signal text-p-void font-bold shadow-[0_0_10px_rgba(255,215,0,0.2)]"
                    : "bg-p-graphite border border-p-border-dark text-p-text-dim hover:text-p-text-bright hover:border-p-border"
                }`}
              >
                {filter.icon}
                <span>{filter.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Note on creation workflow (grounded in existing Kooki capabilities) */}
        <div className="flex items-center space-x-1.5 text-[11px] text-p-text-muted font-sans">
          <Sparkles className="w-3 h-3 text-p-signal shrink-0" />
          <span className="hidden md:inline">
            Say &ldquo;Schedule meeting...&rdquo; or &ldquo;Remind me...&rdquo; to add entries via Kooki.
          </span>
          <span className="md:hidden">Add entries via voice or chat.</span>
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 3. PARTIAL FAILURE WARNING BANNER                                         */}
      {/* ========================================================================= */}
      {isPartialFailure && (
        <div className="px-5 py-2 bg-amber-950/20 border-b border-amber-500/20 flex items-center justify-between text-xs text-amber-300">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
            <span>
              Partial sync warning:
              {hasTaskError && " [Tasks failed]"}
              {hasScheduleError && " [Schedules failed]"}
              {hasReminderError && " [Reminders failed]"}
            </span>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            className="text-[11px] underline hover:text-amber-200 cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 4. MAIN AGENDA SCROLLABLE LIST                                            */}
      {/* ========================================================================= */}
      <main className="flex-1 overflow-y-auto p-4 md:p-6 space-y-2.5 focus:outline-none">
        {/* Total Failure State */}
        {isTotalFailure ? (
          <div className="h-full flex flex-col items-center justify-center p-8 text-center space-y-3">
            <div className="p-3.5 rounded-2xl bg-rose-950/20 border border-rose-500/30 text-rose-400">
              <AlertTriangle className="w-7 h-7" />
            </div>
            <div className="space-y-1 max-w-sm">
              <p className="font-heading text-sm uppercase tracking-wider text-rose-400 font-bold">
                Agenda Synchronization Failed
              </p>
              <p className="text-xs text-p-text-dim leading-relaxed">
                Unable to retrieve tasks, schedules, or reminders from the local database.
              </p>
            </div>
            <button
              type="button"
              onClick={onRefresh}
              className="px-4 py-2 rounded-xl bg-p-graphite border border-p-border hover:border-p-signal text-xs text-p-text-bright transition cursor-pointer"
            >
              Retry Synchronization
            </button>
          </div>
        ) : isLoading && normalizedItems.length === 0 ? (
          /* Loading State */
          <div className="h-full flex flex-col items-center justify-center p-8 text-center space-y-2">
            <RefreshCw className="w-6 h-6 text-p-signal animate-spin" />
            <p className="font-mono text-xs text-p-text-dim uppercase tracking-wider">
              Retrieving agenda records...
            </p>
          </div>
        ) : normalizedItems.length === 0 ? (
          /* Empty State for current filter */
          <div className="h-full flex flex-col items-center justify-center p-8 text-center space-y-3">
            <div className="p-4 rounded-2xl bg-p-graphite/40 border border-p-border-dark text-p-text-muted">
              {activeFilter === "tasks" ? (
                <CheckSquare className="w-7 h-7" />
              ) : activeFilter === "schedules" ? (
                <CalendarIcon className="w-7 h-7" />
              ) : activeFilter === "reminders" ? (
                <Bell className="w-7 h-7" />
              ) : (
                <Layers className="w-7 h-7" />
              )}
            </div>
            <div className="space-y-1 max-w-xs">
              <p className="font-heading text-xs uppercase tracking-wider text-p-text-bright font-bold">
                No {activeFilter === "all" ? "Agenda" : activeFilter} Entries
              </p>
              <p className="text-[11px] text-p-text-dim leading-relaxed">
                No records found. Ask Kooki to schedule meetings, create reminders, or log tasks.
              </p>
            </div>
          </div>
        ) : (
          /* Agenda Items */
          normalizedItems.map((item) => {
            const isPendingAction = pendingActionIds[item.id] || false;

            return (
              <div
                key={`${item.kind}-${item.id}`}
                className={`p-4 rounded-xl border transition group flex items-start justify-between gap-3 ${
                  item.isDone
                    ? "bg-p-graphite/20 border-p-border-dark/40 opacity-70"
                    : "bg-p-graphite/40 border-p-border-dark hover:border-p-border hover:bg-p-graphite/70"
                }`}
              >
                {/* Left Section: Complete Toggle & Information */}
                <div className="flex items-start space-x-3.5 min-w-0 flex-1">
                  {/* Completion Action (Tasks & Reminders only) */}
                  {item.kind !== "schedule" ? (
                    <button
                      type="button"
                      onClick={(e) => handleToggleComplete(item, e)}
                      disabled={isPendingAction}
                      aria-label={item.isDone ? "Mark incomplete" : "Mark completed"}
                      className={`mt-0.5 w-5 h-5 rounded-md border flex items-center justify-center transition cursor-pointer shrink-0 ${
                        item.isDone
                          ? "bg-p-signal border-p-signal text-p-void"
                          : "border-p-border-dark hover:border-p-signal/80 bg-p-void text-transparent"
                      } ${isPendingAction ? "opacity-50 cursor-not-allowed" : ""}`}
                    >
                      <Check className="w-3.5 h-3.5 stroke-[3]" />
                    </button>
                  ) : (
                    /* Calendar Schedule icon marker */
                    <div className="mt-0.5 w-5 h-5 rounded-md bg-p-void border border-p-border-dark flex items-center justify-center text-p-signal shrink-0">
                      <CalendarIcon className="w-3 h-3" />
                    </div>
                  )}

                  {/* Record Details */}
                  <div className="flex flex-col min-w-0 space-y-1">
                    <div className="flex items-center space-x-2">
                      {/* Kind Badge */}
                      <span
                        className={`font-mono text-[9px] uppercase font-semibold px-1.5 py-0.5 rounded border ${
                          item.kind === "task"
                            ? "bg-blue-950/30 text-blue-300 border-blue-500/30"
                            : item.kind === "schedule"
                            ? "bg-purple-950/30 text-purple-300 border-purple-500/30"
                            : "bg-amber-950/30 text-amber-300 border-amber-500/30"
                        }`}
                      >
                        {item.kind}
                      </span>

                      {/* Priority Badge (if present on task) */}
                      {item.priority && (
                        <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-void border border-p-border-dark text-p-text-muted">
                          {item.priority}
                        </span>
                      )}

                      {/* Recurrence Badge (if present on reminder) */}
                      {item.recurrenceRule && (
                        <span className="flex items-center space-x-1 font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-void border border-p-border-dark text-p-signal">
                          <Repeat className="w-2.5 h-2.5" />
                          <span>{item.recurrenceRule}</span>
                        </span>
                      )}

                      {/* All Day Badge (schedule) */}
                      {item.isAllDay && (
                        <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-void border border-p-border-dark text-purple-300">
                          ALL DAY
                        </span>
                      )}
                    </div>

                    {/* Title */}
                    <span
                      className={`text-xs md:text-sm font-sans font-medium text-p-text-bright leading-relaxed ${
                        item.isDone ? "line-through text-p-text-muted" : ""
                      }`}
                    >
                      {item.title}
                    </span>

                    {/* Optional Description */}
                    {item.description && (
                      <p className="text-xs text-p-text-dim line-clamp-2 font-sans">
                        {item.description}
                      </p>
                    )}

                    {/* Metadata: Date & Location */}
                    <div className="flex flex-wrap items-center gap-3 pt-1 text-[11px] font-mono text-p-text-muted">
                      {item.displayDate && (
                        <span className="flex items-center space-x-1 text-p-text-dim">
                          <Clock className="w-3 h-3 text-p-signal shrink-0" />
                          <span>{item.displayDate}</span>
                        </span>
                      )}

                      {item.location && (
                        <span className="flex items-center space-x-1 text-purple-300 truncate max-w-[200px]">
                          <MapPin className="w-3 h-3 shrink-0" />
                          <span className="truncate">{item.location}</span>
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Right Section: Destructive Delete Action */}
                <button
                  type="button"
                  onClick={(e) => handleInitiateDelete(item, e)}
                  title={`Delete ${item.kind}`}
                  className="p-1.5 rounded-lg text-p-text-muted hover:text-rose-400 hover:bg-rose-950/30 transition opacity-80 md:opacity-0 group-hover:opacity-100 cursor-pointer shrink-0 mt-0.5"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            );
          })
        )}
      </main>

      {/* ========================================================================= */}
      {/* 5. DESTRUCTION CONFIRMATION DIALOG                                         */}
      {/* ========================================================================= */}
      {deleteTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-record-title"
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-md bg-p-void border border-rose-500/30 rounded-2xl p-6 shadow-2xl space-y-4 font-sans select-none">
            {/* Modal Header */}
            <div className="flex items-start space-x-3">
              <div className="p-2.5 rounded-xl bg-rose-950/40 border border-rose-500/30 text-rose-400 shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <h3
                  id="delete-record-title"
                  className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider"
                >
                  Confirm {deleteTarget.kind} Deletion
                </h3>
                <p className="text-xs text-p-text-dim mt-1 leading-relaxed">
                  Permanently delete this {deleteTarget.kind} from local storage. This action cannot be undone.
                </p>
              </div>
            </div>

            {/* Target Snippet */}
            <div className="p-3 rounded-lg bg-p-graphite/50 border border-p-border-dark space-y-1">
              <div className="font-mono text-[9px] uppercase text-p-signal font-semibold">
                {deleteTarget.kind} // {deleteTarget.id}
              </div>
              <div className="text-xs text-p-text-bright font-sans font-medium">
                {deleteTarget.title}
              </div>
            </div>

            {/* Error Message if Deletion Failed */}
            {deleteErrorMessage && (
              <div className="p-3 rounded-lg bg-rose-950/30 border border-rose-500/40 text-xs text-rose-300">
                {deleteErrorMessage}
              </div>
            )}

            {/* Modal Actions */}
            <div className="flex items-center justify-end space-x-3 pt-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                disabled={isDeletingInProgress}
                className="px-4 py-2 rounded-xl border border-p-border-dark text-xs text-p-text-dim hover:text-p-text-bright hover:bg-p-graphite transition cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={isDeletingInProgress}
                className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 border border-rose-400 text-xs text-white font-medium shadow-[0_0_12px_rgba(225,29,72,0.3)] transition flex items-center space-x-1.5 cursor-pointer disabled:opacity-50"
              >
                {isDeletingInProgress ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <>
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Confirm Delete</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
