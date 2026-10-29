import { useState, useEffect, useRef, useCallback } from "react";
import {
  Brain,
  Trash2,
  Search,
  RefreshCw,
  X,
  AlertTriangle,
  ChevronLeft,
  Database,
  Clock,
  Tag,
  Hash,
} from "lucide-react";
import { MemoryItemData } from "../../types";

interface MemoryViewProps {
  memories: MemoryItemData[];
  isLoading: boolean;
  error?: string | null;
  onRefresh: () => void;
  onSearch: (query: string) => Promise<void>;
  onDeleteMemory: (id: string) => Promise<boolean>;
  onReturnHome?: () => void;
  formatDateTime: (iso?: string | null) => string;
}

export function MemoryView({
  memories,
  isLoading,
  error,
  onRefresh,
  onSearch,
  onDeleteMemory,
  onReturnHome,
  formatDateTime,
}: MemoryViewProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedMemoryId, setSelectedMemoryId] = useState<string | null>(null);

  // Deletion modal state
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = useState(false);
  const [isDeletingInProgress, setIsDeletingInProgress] = useState(false);
  const [deleteErrorMessage, setDeleteErrorMessage] = useState<string | null>(null);

  // Stale search sequence guard
  const latestSearchSeq = useRef(0);
  const searchTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Track currently selected memory object
  const selectedMemory = memories.find((m) => m.id === selectedMemoryId) || null;

  // Debounced search trigger preventing stale response overwriting
  const triggerSearch = useCallback(
    (query: string) => {
      const currentSeq = ++latestSearchSeq.current;

      if (searchTimeoutRef.current) {
        clearTimeout(searchTimeoutRef.current);
      }

      searchTimeoutRef.current = setTimeout(async () => {
        try {
          await onSearch(query);
          // If a newer search was initiated in the meantime, ignore this completion
          if (currentSeq !== latestSearchSeq.current) return;
        } catch {
          // Errors surfaced through error prop
        }
      }, 250);
    },
    [onSearch]
  );

  const handleQueryChange = (value: string) => {
    setSearchQuery(value);
    triggerSearch(value);
  };

  const handleClearSearch = () => {
    setSearchQuery("");
    latestSearchSeq.current++;
    if (searchTimeoutRef.current) {
      clearTimeout(searchTimeoutRef.current);
    }
    onSearch("");
  };

  // Teardown debounce timer on unmount
  useEffect(() => {
    return () => {
      if (searchTimeoutRef.current) {
        clearTimeout(searchTimeoutRef.current);
      }
    };
  }, []);

  // When selection is deleted or filtered out, handle clean state
  useEffect(() => {
    if (selectedMemoryId && !memories.some((m) => m.id === selectedMemoryId)) {
      setSelectedMemoryId(null);
    }
  }, [memories, selectedMemoryId]);

  // Open deletion modal
  const handleInitiateDelete = () => {
    if (!selectedMemory) return;
    setDeleteErrorMessage(null);
    setIsDeleteDialogOpen(true);
  };

  // Confirm deletion action
  const handleConfirmDelete = async () => {
    if (!selectedMemory || isDeletingInProgress) return;
    setIsDeletingInProgress(true);
    setDeleteErrorMessage(null);
    try {
      const success = await onDeleteMemory(selectedMemory.id);
      if (success) {
        setIsDeleteDialogOpen(false);
        setSelectedMemoryId(null);
      } else {
        setDeleteErrorMessage("Memory deletion was rejected by the server.");
      }
    } catch (err: any) {
      setDeleteErrorMessage(err.message || "Failed to delete memory record.");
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
                Memory Workspace
              </h1>
              <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-p-signal/10 border border-p-signal/30 text-p-signal font-semibold">
                SYS // MEMORY
              </span>
            </div>
            <p className="text-[11px] text-p-text-dim truncate">
              Inspect and search what Poiesis remembers across conversations.
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3 shrink-0">
          <span className="font-mono text-[10px] text-p-text-muted hidden sm:inline-block">
            {memories.length} {memories.length === 1 ? "RECORD" : "RECORDS"}
          </span>
          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoading}
            title="Refresh memory store"
            className="p-2 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-text-bright transition cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin text-p-signal" : ""}`} />
          </button>
        </div>
      </header>

      {/* ========================================================================= */}
      {/* 2. SEARCH CONTROLS                                                        */}
      {/* ========================================================================= */}
      <div className="px-5 py-3 border-b border-p-border-dark bg-p-void/40 shrink-0">
        <div className="relative flex items-center">
          <Search className="w-4 h-4 text-p-text-dim absolute left-3 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => handleQueryChange(e.target.value)}
            placeholder="Search memories by keyword or topic..."
            aria-label="Search memories"
            className="w-full bg-p-graphite/60 border border-p-border-dark focus:border-p-signal/70 focus:ring-1 focus:ring-p-signal/30 rounded-xl pl-9 pr-9 py-2 text-xs text-p-text-bright placeholder-p-text-muted focus:outline-none transition font-sans"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={handleClearSearch}
              title="Clear search"
              className="absolute right-3 p-0.5 rounded text-p-text-dim hover:text-p-signal transition cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 3. WORKSPACE BODY: RESPONSIVE SPLIT PANELS                                */}
      {/* ========================================================================= */}
      <div className="flex-1 flex overflow-hidden min-h-0 relative">
        {/* ===================================================================== */}
        {/* LEFT COLUMN: MEMORY LIST                                              */}
        {/* In narrow mode: hidden when a memory is selected for inspection       */}
        {/* ===================================================================== */}
        <section
          className={`flex-1 lg:w-[45%] xl:w-[40%] flex flex-col border-r border-p-border-dark overflow-hidden min-h-0 bg-p-void ${
            selectedMemory ? "hidden lg:flex" : "flex"
          }`}
          aria-label="Stored memories list"
        >
          {/* List Subheader */}
          <div className="px-4 py-2 border-b border-p-border-dark/60 flex items-center justify-between text-[10px] font-mono uppercase text-p-text-dim tracking-wider shrink-0 bg-p-graphite/20">
            <span>Indexed Records</span>
            {isLoading && <span className="text-p-signal animate-pulse">Syncing...</span>}
          </div>

          {/* List Content / State Machine */}
          <div className="flex-1 overflow-y-auto p-3 space-y-2 focus:outline-none">
            {/* Error State */}
            {error ? (
              <div className="h-full flex flex-col items-center justify-center p-6 text-center space-y-3">
                <div className="p-3 rounded-xl bg-rose-950/20 border border-rose-500/20 text-rose-400">
                  <AlertTriangle className="w-6 h-6" />
                </div>
                <div className="space-y-1 max-w-xs">
                  <p className="font-heading text-xs uppercase tracking-wider text-rose-400 font-bold">
                    Memory Store Error
                  </p>
                  <p className="text-[11px] text-p-text-dim leading-relaxed">{error}</p>
                </div>
                <button
                  type="button"
                  onClick={onRefresh}
                  className="px-3 py-1.5 rounded-lg bg-p-graphite border border-p-border hover:border-p-signal/40 text-xs text-p-text-bright transition cursor-pointer"
                >
                  Retry Connection
                </button>
              </div>
            ) : isLoading && memories.length === 0 ? (
              /* Loading State */
              <div className="h-full flex flex-col items-center justify-center p-6 text-center space-y-2">
                <RefreshCw className="w-6 h-6 text-p-signal animate-spin" />
                <p className="font-mono text-xs text-p-text-dim uppercase tracking-wider">
                  Loading memory records...
                </p>
              </div>
            ) : memories.length === 0 && searchQuery ? (
              /* No Search Matches State */
              <div className="h-full flex flex-col items-center justify-center p-6 text-center space-y-3">
                <Search className="w-6 h-6 text-p-text-muted" />
                <div className="space-y-1 max-w-xs">
                  <p className="font-heading text-xs uppercase tracking-wider text-p-text-dim font-bold">
                    No Matching Memories
                  </p>
                  <p className="text-[11px] text-p-text-muted leading-relaxed">
                    No stored memories match &ldquo;{searchQuery}&rdquo;.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleClearSearch}
                  className="px-3 py-1.5 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-xs text-p-signal transition cursor-pointer"
                >
                  Clear Search
                </button>
              </div>
            ) : memories.length === 0 ? (
              /* Empty Store State */
              <div className="h-full flex flex-col items-center justify-center p-6 text-center space-y-3">
                <div className="p-3 rounded-2xl bg-p-graphite/40 border border-p-border-dark text-p-text-dim">
                  <Brain className="w-6 h-6" />
                </div>
                <div className="space-y-1 max-w-xs">
                  <p className="font-heading text-xs uppercase tracking-wider text-p-text-bright font-bold">
                    Memory Store Empty
                  </p>
                  <p className="text-[11px] text-p-text-dim leading-relaxed">
                    No memories learned yet. Chat naturally with Poiesis to build long-term context and preferences.
                  </p>
                </div>
              </div>
            ) : (
              /* Stored Memory Cards */
              memories.map((item) => {
                const isSelected = item.id === selectedMemoryId;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelectedMemoryId(item.id)}
                    className={`w-full text-left p-3.5 rounded-xl border transition group cursor-pointer relative ${
                      isSelected
                        ? "bg-p-graphite border-p-signal/70 shadow-[0_0_12px_rgba(255,215,0,0.06)]"
                        : "bg-p-graphite/30 border-p-border-dark hover:border-p-border hover:bg-p-graphite/60"
                    }`}
                  >
                    {isSelected && (
                      <div className="absolute left-0 top-3 bottom-3 w-1 bg-p-signal rounded-r" />
                    )}
                    <div className="flex flex-col space-y-2">
                      <p className="text-xs text-p-text-bright line-clamp-3 leading-relaxed font-sans">
                        {item.content}
                      </p>
                      <div className="flex items-center space-x-2 text-[10px] text-p-text-muted font-mono pt-1">
                        {item.category && (
                          <span className="px-1.5 py-0.5 rounded bg-p-void border border-p-border-dark uppercase text-[9px] text-p-signal font-semibold tracking-wide">
                            {item.category}
                          </span>
                        )}
                        {item.created_at && (
                          <span className="truncate">{formatDateTime(item.created_at)}</span>
                        )}
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* ===================================================================== */}
        {/* RIGHT COLUMN: MEMORY DETAILS INSPECTION                               */}
        {/* In narrow mode: visible full-screen when an item is selected          */}
        {/* ===================================================================== */}
        <section
          className={`flex-1 flex flex-col overflow-hidden min-h-0 bg-p-graphite/20 ${
            selectedMemory ? "flex" : "hidden lg:flex"
          }`}
          aria-label="Selected memory inspector"
        >
          {selectedMemory ? (
            <div className="flex-1 flex flex-col h-full overflow-hidden">
              {/* Inspection Header */}
              <div className="px-5 py-3 border-b border-p-border-dark flex items-center justify-between shrink-0 bg-p-graphite/30">
                <div className="flex items-center space-x-2">
                  {/* Narrow Back Button */}
                  <button
                    type="button"
                    onClick={() => setSelectedMemoryId(null)}
                    className="p-1 rounded-lg bg-p-graphite border border-p-border-dark hover:border-p-signal/40 text-p-text-dim hover:text-p-text-bright transition cursor-pointer lg:hidden mr-1"
                    title="Return to memory list"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <span className="font-mono text-[10px] uppercase text-p-signal tracking-wider font-semibold">
                    RECORD INSPECTION
                  </span>
                </div>

                {/* Delete Memory Button */}
                <button
                  type="button"
                  onClick={handleInitiateDelete}
                  className="px-2.5 py-1.5 rounded-lg border border-rose-500/30 text-rose-400 hover:text-rose-300 hover:bg-rose-950/30 transition flex items-center space-x-1.5 text-xs font-mono cursor-pointer"
                  title="Permanently delete this memory"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Delete</span>
                </button>
              </div>

              {/* Inspection Scrollable Content */}
              <div className="flex-1 overflow-y-auto p-5 space-y-6">
                {/* Full Stored Text */}
                <div className="space-y-2">
                  <span className="font-mono text-[10px] uppercase text-p-text-dim tracking-wider">
                    Stored Content
                  </span>
                  <div className="p-4 rounded-xl bg-p-void border border-p-border-dark text-xs sm:text-sm text-p-text-bright leading-relaxed font-sans whitespace-pre-wrap select-text">
                    {selectedMemory.content}
                  </div>
                </div>

                {/* Verified Metadata Grid */}
                <div className="space-y-3">
                  <span className="font-mono text-[10px] uppercase text-p-text-dim tracking-wider">
                    Verified Metadata
                  </span>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {/* Record ID */}
                    <div className="p-3 rounded-lg bg-p-graphite/40 border border-p-border-dark flex items-start space-x-2.5">
                      <Hash className="w-4 h-4 text-p-text-dim shrink-0 mt-0.5" />
                      <div className="min-w-0">
                        <div className="font-mono text-[9px] uppercase text-p-text-muted">
                          Record ID
                        </div>
                        <div className="font-mono text-[11px] text-p-text-bright truncate select-all">
                          {selectedMemory.id}
                        </div>
                      </div>
                    </div>

                    {/* Category */}
                    {selectedMemory.category && (
                      <div className="p-3 rounded-lg bg-p-graphite/40 border border-p-border-dark flex items-start space-x-2.5">
                        <Tag className="w-4 h-4 text-p-signal shrink-0 mt-0.5" />
                        <div className="min-w-0">
                          <div className="font-mono text-[9px] uppercase text-p-text-muted">
                            Category
                          </div>
                          <div className="font-mono text-[11px] text-p-signal uppercase font-semibold">
                            {selectedMemory.category}
                          </div>
                        </div>
                      </div>
                    )}

                    {/* Created At */}
                    {selectedMemory.created_at && (
                      <div className="p-3 rounded-lg bg-p-graphite/40 border border-p-border-dark flex items-start space-x-2.5 sm:col-span-2">
                        <Clock className="w-4 h-4 text-p-text-dim shrink-0 mt-0.5" />
                        <div className="min-w-0">
                          <div className="font-mono text-[9px] uppercase text-p-text-muted">
                            Indexed Timestamp
                          </div>
                          <div className="font-mono text-[11px] text-p-text-bright">
                            {formatDateTime(selectedMemory.created_at)}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            /* Unselected Prompt */
            <div className="h-full flex flex-col items-center justify-center p-8 text-center space-y-3">
              <div className="p-4 rounded-2xl bg-p-graphite/30 border border-p-border-dark text-p-text-muted">
                <Database className="w-8 h-8" />
              </div>
              <div className="space-y-1 max-w-xs">
                <p className="font-heading text-xs uppercase tracking-wider text-p-text-dim font-bold">
                  Inspection Panel
                </p>
                <p className="text-[11px] text-p-text-muted leading-relaxed">
                  Select a memory record from the list to inspect its stored content and metadata.
                </p>
              </div>
            </div>
          )}
        </section>
      </div>

      {/* ========================================================================= */}
      {/* 4. DELETION CONFIRMATION MODAL                                            */}
      {/* ========================================================================= */}
      {isDeleteDialogOpen && selectedMemory && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-dialog-title"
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
                  id="delete-dialog-title"
                  className="font-heading text-sm font-bold text-p-text-bright uppercase tracking-wider"
                >
                  Confirm Memory Deletion
                </h3>
                <p className="text-xs text-p-text-dim mt-1 leading-relaxed">
                  This memory will be permanently purged from local SQLite storage and vector indexes. This action cannot be undone.
                </p>
              </div>
            </div>

            {/* Target Memory Snippet */}
            <div className="p-3 rounded-lg bg-p-graphite/50 border border-p-border-dark text-xs text-p-text-bright line-clamp-3 italic font-sans">
              &ldquo;{selectedMemory.content}&rdquo;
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
                onClick={() => setIsDeleteDialogOpen(false)}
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
                    <span>Purging...</span>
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
