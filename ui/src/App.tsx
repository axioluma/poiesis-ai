import React, { useEffect, useState, useRef, useCallback } from "react";
import { getCurrentWindow, LogicalSize } from "@tauri-apps/api/window";
import { Mic } from "lucide-react";
import {
  ChatExchange,
  StatusState,
  TaskData,
  CalendarEventData,
  ReminderData,
  MemoryItemData,
  ConfirmationData,
  CurrentActionData,
  AudioDevicesResponse,
  SetupStatusResponse,
  ModelsStatusResponse,
  AppWindowMode,
  NavigationState,
  LogSource,
} from "./types";
import { CapsuleWidget } from "./components/CapsuleWidget";
import { AppShell } from "./components/layout/AppShell";
import { AICore } from "./components/core/AICore";
import { ActivationSequence } from "./components/core/ActivationSequence";
import { HomeView } from "./components/views/HomeView";
import { ProfileModal } from "./components/views/ProfileModal";
import { ChatView } from "./components/views/ChatView";
import { AgentRosterView } from "./components/views/AgentRosterView";
import { CalendarView } from "./components/views/CalendarView";
import { MemoryView } from "./components/views/MemoryView";
import { SettingsView } from "./components/views/SettingsView";
import { ConfirmationModal } from "./components/ConfirmationModal";
import { SetupWizard } from "./components/SetupWizard";

const API_BASE = "http://127.0.0.1:8000";

const OPENROUTER_PRESETS = [
  { id: "meta-llama/llama-3.3-70b-instruct", label: "Llama 3.3 70B" },
  { id: "anthropic/claude-3.5-sonnet", label: "Claude 3.5 Sonnet" },
  { id: "openai/gpt-4o-mini", label: "GPT-4o Mini" },
  { id: "deepseek/deepseek-chat", label: "DeepSeek V3" },
];

const isTauriEnv = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

export default function App() {
  // Window Mode ("full" desktop application vs "capsule" floating widget)
  const [windowMode, setWindowMode] = useState<AppWindowMode>(() => {
    return (localStorage.getItem("poiesis_window_mode") as AppWindowMode) || "full";
  });
  const [currentTab, setCurrentTab] = useState<NavigationState>("home");
  const [isProfileOpen, setIsProfileOpen] = useState(false);

  // Core System & Agent Status
  const [status, setStatus] = useState<StatusState>({
    agent: "manager",
    skin: "kairo",
    skin_name: "Kairo",
    voice_state: "idle",
    privacy_mode: "balanced",
    session_id: "",
    avatar_path: null,
    accent_color: "#0ea5e9",
  });
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  const [connected, setConnected] = useState(false);
  const [isMorphing, setIsMorphing] = useState(false);
  const [switchBanner, setSwitchBanner] = useState<string | null>(null);
  const [hasActivated, setHasActivated] = useState(false);

  // Chat & Conversation
  const [exchanges, setExchanges] = useState<ChatExchange[]>([]);
  const currentVoiceIdRef = useRef<string | null>(null);
  const [inputText, setInputText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isPttRecording, setIsPttRecording] = useState(false);
  const isPttRecordingRef = useRef(false);

  // Policy Confirmation
  const [confirmation, setConfirmation] = useState<ConfirmationData | null>(null);
  const [countdown, setCountdown] = useState<number>(30);
  const confirmationRef = useRef<ConfirmationData | null>(null);
  useEffect(() => {
    confirmationRef.current = confirmation;
  }, [confirmation]);

  // Turn Latencies & Current Tool Action
  const [currentAction, setCurrentAction] = useState<CurrentActionData | null>(null);
  const [perfMetrics, setPerfMetrics] = useState<any | null>(null);

  // Organizer: Tasks, Schedules, Reminders, Memories
  const [tasks, setTasks] = useState<TaskData[]>([]);
  const [schedules, setSchedules] = useState<CalendarEventData[]>([]);
  const [reminders, setReminders] = useState<ReminderData[]>([]);
  const [memories, setMemories] = useState<MemoryItemData[]>([]);
  const [isLoadingOrganizer, setIsLoadingOrganizer] = useState(false);
  const [organizerErrors, setOrganizerErrors] = useState<{
    tasks?: string | null;
    schedules?: string | null;
    reminders?: string | null;
  }>({});
  const [isLoadingMemories, setIsLoadingMemories] = useState(false);
  const [memoryError, setMemoryError] = useState<string | null>(null);

  // Hardware & Model Hub
  const [audioDevices, setAudioDevices] = useState<AudioDevicesResponse | null>(null);
  const [selectedInputDev, setSelectedInputDev] = useState<number | null>(null);
  const [selectedOutputDev, setSelectedOutputDev] = useState<number | null>(null);
  const [modelsData, setModelsData] = useState<ModelsStatusResponse | null>(null);
  const [isLoadingDevices, setIsLoadingDevices] = useState(false);
  const [isLoadingModels, setIsLoadingModels] = useState(false);
  const [deviceSaveMsg, setDeviceSaveMsg] = useState<string | null>(null);

  // LLM Configuration
  const [llmMode, setLlmMode] = useState<"local" | "api">("local");
  const [cloudProvider, setCloudProvider] = useState<"openrouter" | "cloudflare">("openrouter");
  const [localLlmModel, setLocalLlmModel] = useState("qwen2.5:1.5b");
  const [cfAccountId, setCfAccountId] = useState("");
  const [cfApiToken, setCfApiToken] = useState("");
  const [openrouterApiKey, setOpenrouterApiKey] = useState("");
  const [openrouterModel, setOpenrouterModel] = useState("meta-llama/llama-3.3-70b-instruct");
  const [customOpenrouterModel, setCustomOpenrouterModel] = useState("");
  const [isSavingLlm, setIsSavingLlm] = useState(false);
  const [llmSaveMsg, setLlmSaveMsg] = useState<string | null>(null);

  // Setup Wizard
  const [isWizardOpen, setIsWizardOpen] = useState(false);
  const [setupStatus, setSetupStatus] = useState<SetupStatusResponse | null>(null);

  // Console Diagnostic Logger
  const addLog = useCallback(
    (
      source: LogSource,
      message: string,
      level: "info" | "debug" | "warning" | "error" = "info",
      details?: Record<string, any> | null
    ) => {
      if (level === "error") {
        console.error(`[${source}] ${message}`, details || "");
      } else if (level === "warning") {
        console.warn(`[${source}] ${message}`, details || "");
      } else {
        console.debug(`[${source}] ${message}`, details || "");
      }
    },
    []
  );

  // Push-to-Talk (PTT)
  const startPtt = useCallback(async () => {
    if (isPttRecordingRef.current) return;
    isPttRecordingRef.current = true;
    setIsPttRecording(true);
    try {
      await fetch(`${API_BASE}/ptt/start`, { method: "POST" });
    } catch (err) {
      console.debug("Failed to start PTT:", err);
    }
  }, []);

  const stopPtt = useCallback(async () => {
    if (!isPttRecordingRef.current) return;
    isPttRecordingRef.current = false;
    setIsPttRecording(false);
    try {
      await fetch(`${API_BASE}/ptt/stop`, { method: "POST" });
    } catch (err) {
      console.debug("Failed to stop PTT:", err);
    }
  }, []);

  // Window Mode Transitions (Full Desktop App <-> Floating Capsule Widget)
  const applyWindowMode = useCallback(async (mode: AppWindowMode) => {
    setWindowMode(mode);
    localStorage.setItem("poiesis_window_mode", mode);
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      if (mode === "capsule") {
        await appWindow.setSize(new LogicalSize(310, 64));
        await appWindow.setAlwaysOnTop(true);
      } else {
        await appWindow.setSize(new LogicalSize(1024, 700));
        await appWindow.setAlwaysOnTop(false);
        await appWindow.center();
      }
    } catch (err) {
      console.debug("Tauri window resize error:", err);
    }
  }, []);

  // Initial Window Size Sync on mount
  useEffect(() => {
    const saved = (localStorage.getItem("poiesis_window_mode") as AppWindowMode) || "full";
    if (isTauriEnv()) {
      const appWindow = getCurrentWindow();
      if (saved === "capsule") {
        appWindow.setSize(new LogicalSize(310, 64));
        appWindow.setAlwaysOnTop(true);
      } else {
        appWindow.setSize(new LogicalSize(1024, 700));
        appWindow.setAlwaysOnTop(false);
      }
    }
  }, []);

  // Drag handler for custom titlebars
  const handleDragMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0 || !isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      appWindow.startDragging();
    } catch {}
  };

  const handleMinimizeWindow = async () => {
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      await appWindow.minimize();
    } catch {}
  };

  const handleCloseWindow = async () => {
    if (!isTauriEnv()) return;
    try {
      const appWindow = getCurrentWindow();
      await appWindow.close();
    } catch {}
  };

  // Switch specialist by target mode ("manager" | "organizer")
  const handleSelectAgentMode = async (targetMode: "manager" | "organizer") => {
    if (status.agent === targetMode) return;
    const targetName = targetMode === "organizer" ? "Kooki" : "Kairo";

    setIsMorphing(true);
    setSwitchBanner(`Switching to ${targetName} (${targetMode === "organizer" ? "Operations Specialist" : "Executive Supervisor"})...`);
    setTimeout(() => setIsMorphing(false), 550);
    setTimeout(() => setSwitchBanner(null), 3200);

    const res = await fetch(`${API_BASE}/mode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: targetMode }),
    });

    if (res.ok) {
      const data = await res.json();
      setStatus(data);
    } else {
      const err = await res.json().catch(() => ({}));
      fetchStatus();
      throw new Error(err.detail || "Failed to switch agent mode on backend.");
    }
  };

  // Toggle specialist (Kairo <-> Kooki)
  const handleToggleMode = async () => {
    const nextMode = status.agent === "manager" ? "organizer" : "manager";
    try {
      await handleSelectAgentMode(nextMode);
    } catch {}
  };

  // Status & SSE Fetching
  const fetchStatus = async () => {
    try {
      const res = await fetch(`${API_BASE}/status`);
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
      }
    } catch {}
  };

  const fetchAudioDevices = useCallback(async () => {
    setIsLoadingDevices(true);
    try {
      const res = await fetch(`${API_BASE}/system/devices`);
      if (res.ok) {
        const data: AudioDevicesResponse = await res.json();
        setAudioDevices(data);
        if (data.default_input !== undefined && data.default_input !== null) {
          setSelectedInputDev((prev) => (prev !== null ? prev : data.default_input!));
        }
        if (data.default_output !== undefined && data.default_output !== null) {
          setSelectedOutputDev((prev) => (prev !== null ? prev : data.default_output!));
        }
      }
    } catch (err) {
      console.debug("Failed fetching audio devices:", err);
    } finally {
      setIsLoadingDevices(false);
    }
  }, []);

  const fetchModelsStatus = useCallback(async () => {
    setIsLoadingModels(true);
    try {
      const res = await fetch(`${API_BASE}/models/status`);
      if (res.ok) {
        const data: ModelsStatusResponse = await res.json();
        setModelsData(data);
      }
    } catch (err) {
      console.debug("Failed fetching models status:", err);
    } finally {
      setIsLoadingModels(false);
    }
  }, []);

  const fetchTasks = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/tasks`);
      if (res.ok) {
        const data = await res.json();
        setTasks(data.tasks || []);
      }
    } catch (err) {
      console.debug("Failed to fetch tasks:", err);
    }
  }, []);

  const fetchSchedules = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/schedules`);
      if (res.ok) {
        const data = await res.json();
        setSchedules(data.events || []);
      }
    } catch (err) {
      console.debug("Failed to fetch schedules:", err);
    }
  }, []);

  const fetchReminders = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/reminders`);
      if (res.ok) {
        const data = await res.json();
        setReminders(data.reminders || []);
      }
    } catch (err) {
      console.debug("Failed to fetch reminders:", err);
    }
  }, []);

  const fetchAllOrganizer = useCallback(async () => {
    setIsLoadingOrganizer(true);
    const errMap: { tasks?: string | null; schedules?: string | null; reminders?: string | null } = {};

    const [tRes, sRes, rRes] = await Promise.allSettled([
      fetch(`${API_BASE}/tasks`).then(async (r) => {
        if (!r.ok) throw new Error(`Tasks: HTTP ${r.status}`);
        const d = await r.json();
        setTasks(d.tasks || []);
      }),
      fetch(`${API_BASE}/schedules`).then(async (r) => {
        if (!r.ok) throw new Error(`Schedules: HTTP ${r.status}`);
        const d = await r.json();
        setSchedules(d.events || []);
      }),
      fetch(`${API_BASE}/reminders`).then(async (r) => {
        if (!r.ok) throw new Error(`Reminders: HTTP ${r.status}`);
        const d = await r.json();
        setReminders(d.reminders || []);
      }),
    ]);

    if (tRes.status === "rejected") errMap.tasks = tRes.reason?.message || "Failed to load tasks";
    if (sRes.status === "rejected") errMap.schedules = sRes.reason?.message || "Failed to load schedules";
    if (rRes.status === "rejected") errMap.reminders = rRes.reason?.message || "Failed to load reminders";

    setOrganizerErrors(errMap);
    setIsLoadingOrganizer(false);
  }, []);

  const fetchMemories = useCallback(async (query?: string) => {
    setIsLoadingMemories(true);
    setMemoryError(null);
    try {
      const url = query && query.trim()
        ? `${API_BASE}/memory?query=${encodeURIComponent(query.trim())}`
        : `${API_BASE}/memory`;
      const res = await fetch(url);
      if (!res.ok) {
        throw new Error(`Failed to load memories (${res.status})`);
      }
      const data = await res.json();
      setMemories(data.memories || []);
    } catch (err: any) {
      console.debug("Failed fetching memories:", err);
      setMemoryError(err.message || "Failed to load memories");
    } finally {
      setIsLoadingMemories(false);
    }
  }, []);

  const fetchSetupStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/setup/status`);
      if (res.ok) {
        const data: SetupStatusResponse = await res.json();
        setSetupStatus(data);
        if (!data.first_run_completed) {
          setIsWizardOpen(true);
        }
      }
    } catch (err) {
      console.debug("Failed to fetch setup status:", err);
    }
  }, []);

  const fetchAllData = useCallback(async () => {
    setIsLoadingOrganizer(true);
    await Promise.all([
      fetchTasks(),
      fetchSchedules(),
      fetchReminders(),
      fetchMemories(),
    ]);
    setIsLoadingOrganizer(false);
  }, [fetchTasks, fetchSchedules, fetchReminders, fetchMemories]);

  // Initial load
  useEffect(() => {
    fetchStatus();
    fetchSetupStatus();
    fetchAudioDevices();
    fetchModelsStatus();
    fetchAllData();
  }, [fetchSetupStatus, fetchAudioDevices, fetchModelsStatus, fetchAllData]);

  // SSE Realtime Subscription
  useEffect(() => {
    let eventSource: EventSource | null = null;
    let reconnectTimeout: any = null;

    const connectSSE = () => {
      eventSource = new EventSource(`${API_BASE}/events`);

      eventSource.onopen = () => {
        setConnected(true);
        fetchStatus();
        fetchSetupStatus();
      };

      eventSource.addEventListener("connected", () => {
        setConnected(true);
        fetchStatus();
        fetchSetupStatus();
        fetchModelsStatus();
        fetchAudioDevices();
      });

      eventSource.addEventListener("speech_started", () => {
        setStatus((prev) => ({ ...prev, voice_state: "listening" }));
        addLog("vad", "Speech onset detected (microphone active)");
      });

      eventSource.addEventListener("speech_ended", () => {
        setStatus((prev) => ({ ...prev, voice_state: "processing" }));
        addLog("vad", "Speech ended (processing audio)");
      });

      eventSource.addEventListener("transcript_final", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          const tr = data.transcript || "";
          if (tr) {
            addLog("stt", `Final transcript: "${tr}"`, "info");
            const voiceId = "voice_" + Date.now() + "_" + Math.random().toString(36).substring(2, 6);
            currentVoiceIdRef.current = voiceId;
            setExchanges((prev) => [
              ...prev,
              {
                id: voiceId,
                query: tr,
                reply: "",
                agent: statusRef.current.agent || "manager",
                skin: statusRef.current.skin || "kairo",
                status: "thinking",
                createdAt: Date.now(),
                expiresAt: null,
              },
            ]);
          }
        } catch {}
      });

      eventSource.addEventListener("tts_started", (e: MessageEvent) => {
        setStatus((prev) => ({ ...prev, voice_state: "speaking" }));
        try {
          const data = JSON.parse(e.data);
          if (data && data.text) {
            const currentVoiceId = currentVoiceIdRef.current;
            if (currentVoiceId) {
              setExchanges((prev) =>
                prev.map((item) =>
                  item.id === currentVoiceId
                    ? {
                        ...item,
                        reply: item.reply ? `${item.reply} ${data.text}` : data.text,
                        status: "speaking",
                      }
                    : item
                )
              );
            }
          }
        } catch {}
      });

      eventSource.addEventListener("tts_finished", () => {
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
        const currentVoiceId = currentVoiceIdRef.current;
        if (currentVoiceId) {
          setExchanges((prev) =>
            prev.map((item) =>
              item.id === currentVoiceId
                ? {
                    ...item,
                    status: "done",
                    expiresAt: Date.now() + 60_000,
                  }
                : item
            )
          );
          currentVoiceIdRef.current = null;
        }
      });

      eventSource.addEventListener("barge_in", () => {
        setStatus((prev) => ({ ...prev, voice_state: "listening" }));
        const currentVoiceId = currentVoiceIdRef.current;
        if (currentVoiceId) {
          setExchanges((prev) =>
            prev.map((item) =>
              item.id === currentVoiceId
                ? { ...item, status: "done", expiresAt: Date.now() + 60_000 }
                : item
            )
          );
          currentVoiceIdRef.current = null;
        }
      });

      eventSource.addEventListener("agent_changed", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          const toAgent = data.to_agent;
          const skinName = data.skin_name || (toAgent === "organizer" ? "Kooki" : "Kairo");
          setStatus((prev) => ({
            ...prev,
            agent: toAgent || prev.agent,
            skin: data.skin_id || prev.skin,
            skin_name: skinName,
          }));
          setIsMorphing(true);
          setSwitchBanner(`Switched to ${skinName} (${toAgent === "organizer" ? "Organizer Mode" : "Manager Mode"})`);
          setTimeout(() => setIsMorphing(false), 550);
          setTimeout(() => setSwitchBanner(null), 3200);
        } catch {}
      });

      eventSource.addEventListener("tool_started", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setCurrentAction({ tool_name: data.tool_name || "action", status: "running" });
        } catch {}
      });

      eventSource.addEventListener("tool_finished", () => {
        setCurrentAction((prev) => (prev ? { ...prev, status: "completed" } : null));
        setTimeout(() => setCurrentAction(null), 3000);
        fetchTasks();
        fetchSchedules();
        fetchReminders();
      });

      eventSource.addEventListener("confirmation_required", (e: MessageEvent) => {
        const data = JSON.parse(e.data);
        setConfirmation(data);
        setStatus((prev) => ({ ...prev, voice_state: "waiting_for_confirmation" }));
      });

      eventSource.addEventListener("confirmation_received", () => {
        setConfirmation(null);
        setStatus((prev) => ({ ...prev, voice_state: "idle" }));
      });

      eventSource.addEventListener("metrics_recorded", (e: MessageEvent) => {
        try {
          const data = JSON.parse(e.data);
          setPerfMetrics(data);
        } catch {}
      });

      eventSource.onerror = () => {
        setConnected(false);
        eventSource?.close();
        reconnectTimeout = setTimeout(connectSSE, 2500);
      };
    };

    connectSSE();

    return () => {
      eventSource?.close();
      clearTimeout(reconnectTimeout);
    };
  }, [addLog, fetchTasks, fetchSchedules, fetchReminders, fetchModelsStatus, fetchAudioDevices, fetchSetupStatus]);

  // Spacebar Push-to-Talk (Hold to Speak)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.isContentEditable ||
        confirmation
      ) {
        return;
      }
      if (e.code === "Space" && !e.repeat) {
        e.preventDefault();
        startPtt();
      }
    };

    const handleKeyUp = (e: KeyboardEvent) => {
      if (e.code === "Space" && isPttRecordingRef.current) {
        e.preventDefault();
        stopPtt();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keyup", handleKeyUp);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keyup", handleKeyUp);
    };
  }, [startPtt, stopPtt, confirmation]);

  // Send Text Message
  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || isSubmitting) return;

    const textToSend = inputText.trim();
    setInputText("");
    setIsSubmitting(true);

    const exchangeId = "msg_" + Date.now() + "_" + Math.random().toString(36).substring(2, 6);
    const newExchange: ChatExchange = {
      id: exchangeId,
      query: textToSend,
      reply: "",
      agent: status.agent || "manager",
      skin: status.skin || "kairo",
      status: "thinking",
      createdAt: Date.now(),
      expiresAt: null,
    };

    setExchanges((prev) => [...prev, newExchange]);
    setStatus((prev) => ({ ...prev, voice_state: "processing" }));

    try {
      const res = await fetch(`${API_BASE}/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: textToSend }),
      });

      if (res.ok) {
        const data = await res.json();
        setExchanges((prev) =>
          prev.map((item) =>
            item.id === exchangeId
              ? {
                  ...item,
                  reply: data.response,
                  status: "done",
                  expiresAt: Date.now() + 60_000,
                }
              : item
          )
        );
        fetchStatus();
      } else {
        const err = await res.json().catch(() => ({}));
        setExchanges((prev) =>
          prev.map((item) =>
            item.id === exchangeId
              ? {
                  ...item,
                  reply: err.detail || "Error receiving response.",
                  status: "error",
                  expiresAt: Date.now() + 60_000,
                }
              : item
          )
        );
      }
    } catch {
      setExchanges((prev) =>
        prev.map((item) =>
          item.id === exchangeId
            ? {
                ...item,
                reply: "Unable to reach Poiesis backend.",
                status: "error",
                expiresAt: Date.now() + 60_000,
              }
            : item
        )
      );
    } finally {
      setIsSubmitting(false);
      setStatus((prev) => ({ ...prev, voice_state: "idle" }));
    }
  };

  // Confirmation Decision
  const handleConfirmation = useCallback(async (confirmed: boolean) => {
    const current = confirmationRef.current;
    try {
      await fetch(`${API_BASE}/confirmation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_id: current?.request_id,
          confirmed,
        }),
      });
    } catch {}
    finally {
      setConfirmation(null);
    }
  }, []);

  // 30s confirmation auto-cancel countdown
  useEffect(() => {
    if (!confirmation) {
      setCountdown(30);
      return;
    }
    setCountdown(30);
    const interval = setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          handleConfirmation(false);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(interval);
  }, [confirmation, handleConfirmation]);

  // Confirmation keyboard accessibility (Enter/Esc)
  useEffect(() => {
    if (!confirmation) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target?.tagName === "INPUT" || target?.tagName === "TEXTAREA") {
        if (e.key === "Escape") handleConfirmation(false);
        return;
      }
      if (e.key === "Enter" || e.key === "y" || e.key === "Y") {
        e.preventDefault();
        handleConfirmation(true);
      } else if (e.key === "Escape" || e.key === "n" || e.key === "N") {
        e.preventDefault();
        handleConfirmation(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [confirmation, handleConfirmation]);

  // Task & Organizer Handlers (Authoritative & Verified)
  const handleToggleTask = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/tasks/${id}/complete`, { method: "PATCH" });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Task toggle failed (${res.status})`);
      }
      const data = await res.json();
      setTasks((prev) =>
        prev.map((t) => (t.id === id ? { ...t, status: data.new_status } : t))
      );
      return true;
    } catch (err: any) {
      console.error("Failed toggling task:", err);
      throw err;
    }
  };

  const handleDeleteTask = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/tasks/${id}`, { method: "DELETE" });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Task deletion failed (${res.status})`);
      }
      setTasks((prev) => prev.filter((t) => t.id !== id));
      return true;
    } catch (err: any) {
      console.error("Failed deleting task:", err);
      throw err;
    }
  };

  const handleDeleteSchedule = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/schedules/${id}`, { method: "DELETE" });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Schedule deletion failed (${res.status})`);
      }
      setSchedules((prev) => prev.filter((s) => s.id !== id));
      return true;
    } catch (err: any) {
      console.error("Failed deleting schedule:", err);
      throw err;
    }
  };

  const handleToggleReminder = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/reminders/${id}/complete`, { method: "PATCH" });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Reminder toggle failed (${res.status})`);
      }
      const data = await res.json();
      setReminders((prev) =>
        prev.map((r) => (r.id === id ? { ...r, is_done: data.is_done } : r))
      );
      return true;
    } catch (err: any) {
      console.error("Failed toggling reminder:", err);
      throw err;
    }
  };

  const handleDeleteReminder = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/reminders/${id}`, { method: "DELETE" });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(err?.detail || `Reminder deletion failed (${res.status})`);
      }
      setReminders((prev) => prev.filter((r) => r.id !== id));
      return true;
    } catch (err: any) {
      console.error("Failed deleting reminder:", err);
      throw err;
    }
  };

  const handleDeleteMemory = async (id: string): Promise<boolean> => {
    try {
      const res = await fetch(`${API_BASE}/memory/${id}`, { method: "DELETE" });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Server returned ${res.status}`);
      }
      setMemories((prev) => prev.filter((m) => m.id !== id));
      return true;
    } catch (err: any) {
      console.error("Failed to delete memory:", err);
      throw err;
    }
  };

  const handleSaveDevices = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    try {
      const res = await fetch(`${API_BASE}/system/devices`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_device_index: selectedInputDev,
          output_device_index: selectedOutputDev,
        }),
      });
      if (res.ok) {
        setDeviceSaveMsg("Audio hardware saved");
        setTimeout(() => setDeviceSaveMsg(null), 2500);
      }
    } catch {}
  };

  const handleSaveLlmConfig = async (provider: "local" | "cloudflare" | "openrouter") => {
    setIsSavingLlm(true);
    setLlmSaveMsg(null);
    try {
      const payload: any = { provider };
      if (provider === "local") {
        payload.model = localLlmModel;
      } else if (provider === "openrouter") {
        payload.model = customOpenrouterModel || openrouterModel;
        if (openrouterApiKey) payload.openrouter_api_key = openrouterApiKey;
      } else if (provider === "cloudflare") {
        payload.model = "@cf/meta/llama-3.1-8b-instruct-fp8";
        if (cfAccountId) payload.cloudflare_account_id = cfAccountId;
        if (cfApiToken) payload.cloudflare_api_token = cfApiToken;
      }

      const res = await fetch(`${API_BASE}/llm/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (res.ok) {
        const data = await res.json();
        setLlmSaveMsg(data.message || `Switched to ${provider}`);
        setSwitchBanner(data.message || `Switched to ${provider}`);
        setTimeout(() => setSwitchBanner(null), 3000);
        fetchStatus();
        fetchModelsStatus();
      } else {
        const err = await res.json();
        setLlmSaveMsg(`Error: ${err.detail || "Failed to update LLM"}`);
      }
    } catch (err: any) {
      setLlmSaveMsg(`Error: ${err.message || "Failed to update LLM"}`);
    } finally {
      setIsSavingLlm(false);
    }
  };

  const [privacySaveMsg, setPrivacySaveMsg] = useState<string | null>(null);
  const [isSavingPrivacy, setIsSavingPrivacy] = useState(false);

  const handleUpdatePrivacyMode = async (mode: string) => {
    setIsSavingPrivacy(true);
    setPrivacySaveMsg(null);
    try {
      const res = await fetch(`${API_BASE}/privacy`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      if (res.ok) {
        const data = await res.json();
        setStatus((prev) => ({ ...prev, privacy_mode: data.privacy_mode }));
        setPrivacySaveMsg(data.message || `Privacy mode switched to ${data.privacy_mode}`);
        setTimeout(() => setPrivacySaveMsg(null), 3000);
      } else {
        const err = await res.json().catch(() => null);
        setPrivacySaveMsg(err?.detail || `Failed to update privacy mode (${res.status})`);
      }
    } catch (err: any) {
      setPrivacySaveMsg(err.message || "Network error updating privacy mode");
    } finally {
      setIsSavingPrivacy(false);
    }
  };

  const handleFinishWizard = async () => {
    try {
      await fetch(`${API_BASE}/setup/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_device_index: selectedInputDev,
          output_device_index: selectedOutputDev,
          privacy_mode: status.privacy_mode,
          active_manager_skin: "kairo",
          active_organizer_skin: "kooki",
        }),
      });
      setIsWizardOpen(false);
      fetchStatus();
      fetchSetupStatus();
    } catch {
      setIsWizardOpen(false);
    }
  };

  const formatDateTime = (isoStr?: string | null) => {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      return d.toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
    } catch {
      return isoStr;
    }
  };

  const isKooki = status.agent === "organizer" || status.skin === "kooki";
  const skinKey = isKooki ? "kooki" : "kairo";

  // Render Full Application View Tab
  const renderActiveView = () => {
    switch (currentTab) {
      case "home":
        return (
          <HomeView
            status={status}
            connected={connected}
            isMorphing={isMorphing}
            isPttRecording={isPttRecording}
            perfMetrics={perfMetrics}
            onNavigate={(dest) => setCurrentTab(dest)}
            onOpenChat={() => setCurrentTab("chat")}
            onToggleTalk={isPttRecording ? stopPtt : startPtt}
            onPttStart={startPtt}
            onPttStop={stopPtt}
            onToggleAgentMode={handleToggleMode}
          />
        );
      case "agents":
        return (
          <AgentRosterView
            status={status}
            connected={connected}
            onSelectAgentMode={handleSelectAgentMode}
            onReturnHome={() => setCurrentTab("home")}
          />
        );
      case "chat":
        return (
          <div className="flex-1 flex overflow-hidden w-full h-full font-ui">
            {/* Split View Left Panel: Companion Skin + AI Core (Visible on md/lg desktop viewports) */}
            <div className="hidden md:flex w-72 lg:w-80 shrink-0 border-r border-p-frame p-bg-void/60 flex-col items-center justify-between p-6 overflow-hidden">
              <div className="flex flex-col items-center text-center space-y-1.5 shrink-0 pt-2">
                <div className="flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full p-bg-steel border border-p-frame text-[11px] font-mono tracking-wider">
                  <span className="w-1.5 h-1.5 rounded-full bg-p-signal" />
                  <span className="text-p-text font-medium uppercase">
                    {status.agent === "organizer" ? "Operations" : "Supervisor"}
                  </span>
                  <span className="text-p-text-muted">·</span>
                  <span className="text-p-text-secondary uppercase">{status.skin_name}</span>
                </div>
                <span className="font-mono text-[10px] text-p-text-muted tracking-widest uppercase">
                  Active Companion
                </span>
              </div>

              {/* Scaled-down AI Core */}
              <div className="my-auto py-2 scale-90 lg:scale-95">
                <AICore
                  skin={status.skin}
                  skinName={status.skin_name}
                  voiceState={status.voice_state}
                  isMorphing={isMorphing}
                  connected={connected}
                  accentColor={status.accent_color}
                  interactive={false}
                />
              </div>

              {/* Voice PTT Action & Collapse button */}
              <div className="w-full flex flex-col space-y-2 shrink-0">
                <button
                  type="button"
                  onClick={isPttRecording ? stopPtt : startPtt}
                  onMouseDown={startPtt}
                  onMouseUp={stopPtt}
                  className={`w-full flex items-center justify-center space-x-2 py-2 px-3 rounded-md font-mono text-xs font-semibold tracking-wider transition cursor-pointer p-focus-ring ${
                    isPttRecording || status.voice_state === "listening"
                      ? "bg-p-signal text-p-signal-ink shadow-lg shadow-p-signal/30 animate-pulse"
                      : "p-bg-steel hover:p-bg-graphite text-p-text border border-p-frame hover:border-p-signal/60"
                  }`}
                  aria-label="Voice Push to Talk"
                >
                  <Mic className="w-3.5 h-3.5" />
                  <span>{isPttRecording ? "RECORDING..." : "VOICE PTT"}</span>
                </button>

                <button
                  type="button"
                  onClick={() => setCurrentTab("home")}
                  className="w-full flex items-center justify-center space-x-1.5 py-1.5 px-3 rounded-md font-mono text-xs text-p-text-secondary hover:text-p-text hover:p-bg-steel/60 transition cursor-pointer p-focus-ring"
                >
                  <span>← Return to Core</span>
                </button>
              </div>
            </div>

            {/* Expanded Chat Conversation View */}
            <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
              <ChatView
                exchanges={exchanges}
                status={status}
                inputText={inputText}
                setInputText={setInputText}
                isSubmitting={isSubmitting}
                isPttRecording={isPttRecording}
                perfMetrics={perfMetrics}
                currentAction={currentAction}
                onSendMessage={handleSendMessage}
                onStartPtt={startPtt}
                onStopPtt={stopPtt}
                onCollapse={() => setCurrentTab("home")}
              />
            </div>
          </div>
        );
      case "calendar":
      case "tasks":
      case "reminders":
        return (
          <CalendarView
            tasks={tasks}
            schedules={schedules}
            reminders={reminders}
            isLoading={isLoadingOrganizer}
            errors={organizerErrors}
            initialFilter={
              currentTab === "tasks"
                ? "tasks"
                : currentTab === "reminders"
                ? "reminders"
                : "all"
            }
            onRefresh={fetchAllOrganizer}
            onToggleTask={handleToggleTask}
            onDeleteTask={handleDeleteTask}
            onDeleteSchedule={handleDeleteSchedule}
            onToggleReminder={handleToggleReminder}
            onDeleteReminder={handleDeleteReminder}
            onReturnHome={() => setCurrentTab("home")}
            formatDateTime={formatDateTime}
          />
        );
      case "memory":
        return (
          <MemoryView
            memories={memories}
            isLoading={isLoadingMemories}
            error={memoryError}
            onRefresh={() => fetchMemories()}
            onSearch={async (q: string) => fetchMemories(q)}
            onDeleteMemory={handleDeleteMemory}
            onReturnHome={() => setCurrentTab("home")}
            formatDateTime={formatDateTime}
          />
        );
      case "settings":
        return (
          <SettingsView
            status={status}
            audioDevices={audioDevices}
            selectedInputDev={selectedInputDev}
            selectedOutputDev={selectedOutputDev}
            setSelectedInputDev={setSelectedInputDev}
            setSelectedOutputDev={setSelectedOutputDev}
            onSaveDevices={handleSaveDevices}
            deviceSaveMsg={deviceSaveMsg}
            modelsData={modelsData}
            isLoadingModels={isLoadingModels}
            isLoadingDevices={isLoadingDevices}
            onRefreshHardware={() => {
              fetchAudioDevices();
              fetchModelsStatus();
            }}
            onOpenWizard={() => {
              setIsWizardOpen(true);
              fetchSetupStatus();
              fetchAudioDevices();
            }}
            onReturnHome={() => setCurrentTab("home")}
            onUpdatePrivacyMode={handleUpdatePrivacyMode}
            isSavingPrivacy={isSavingPrivacy}
            privacySaveMsg={privacySaveMsg}
            llmMode={llmMode}
            setLlmMode={setLlmMode}
            cloudProvider={cloudProvider}
            setCloudProvider={setCloudProvider}
            localLlmModel={localLlmModel}
            setLocalLlmModel={setLocalLlmModel}
            cfAccountId={cfAccountId}
            setCfAccountId={setCfAccountId}
            cfApiToken={cfApiToken}
            setCfApiToken={setCfApiToken}
            openrouterApiKey={openrouterApiKey}
            setOpenrouterApiKey={setOpenrouterApiKey}
            openrouterModel={openrouterModel}
            setOpenrouterModel={setOpenrouterModel}
            customOpenrouterModel={customOpenrouterModel}
            setCustomOpenrouterModel={setCustomOpenrouterModel}
            isSavingLlm={isSavingLlm}
            llmSaveMsg={llmSaveMsg}
            onSaveLlmConfig={handleSaveLlmConfig}
            OPENROUTER_PRESETS={OPENROUTER_PRESETS}
          />
        );
      default:
        return null;
    }
  };

  return (
    <div data-skin={skinKey} className="w-screen h-screen select-none overflow-hidden bg-transparent font-sans">
      {/* ========================================================================= */}
      {/* 1. APPLICATION WORKSPACE (Rendered beneath activation blast doors)          */}
      {/* ========================================================================= */}
      {windowMode === "capsule" ? (
        <div className="w-full h-full flex flex-col items-center justify-center relative p-1">
          <CapsuleWidget
            status={status}
            skinKey={skinKey}
            isMorphing={isMorphing}
            connected={connected}
            isPttRecording={isPttRecording}
            onToggleMode={handleToggleMode}
            onExpandToFull={() => applyWindowMode("full")}
            onDragMouseDown={handleDragMouseDown}
          />

          {/* Floated Confirmation Modal in Capsule Mode */}
          {confirmation && (
            <div className="fixed inset-x-2 bottom-16 z-50 animate-in fade-in zoom-in-95">
              <ConfirmationModal
                confirmation={confirmation}
                countdown={countdown}
                onConfirm={() => handleConfirmation(true)}
                onCancel={() => handleConfirmation(false)}
              />
            </div>
          )}
        </div>
      ) : (
        /* FULL DESKTOP APPLICATION MODE (AppShell + Workspace) */
        <AppShell
          status={status}
          connected={connected}
          switchBanner={switchBanner}
          perfMetrics={perfMetrics}
          onNavigateHome={() => setCurrentTab("home")}
          onOpenSettings={() => setCurrentTab("settings")}
          onOpenProfile={() => setIsProfileOpen(true)}
          onDockToCapsule={() => applyWindowMode("capsule")}
          onMinimizeWindow={handleMinimizeWindow}
          onCloseWindow={handleCloseWindow}
          onDragMouseDown={handleDragMouseDown}
        >
          <main className="flex-1 overflow-hidden flex flex-col relative">
            {confirmation && (
              <div className="p-3 pb-0 shrink-0">
                <ConfirmationModal
                  confirmation={confirmation}
                  countdown={countdown}
                  onConfirm={() => handleConfirmation(true)}
                  onCancel={() => handleConfirmation(false)}
                />
              </div>
            )}
            {renderActiveView()}
          </main>
        </AppShell>
      )}

      {/* ========================================================================= */}
      {/* 2. ACTIVATION SEQUENCE (Mechanical Seam Blast Shutter Overlay)             */}
      {/* ========================================================================= */}
      {!hasActivated && (
        <ActivationSequence
          status={status}
          connected={connected}
          onActivationComplete={() => setHasActivated(true)}
          onRetryConnection={() => {
            fetchStatus();
            fetchSetupStatus();
          }}
        />
      )}

      {/* ========================================================================= */}
      {/* 3. FIRST-RUN ONBOARDING SETUP WIZARD & OPERATOR PROFILE MODALS             */}
      {/* ========================================================================= */}
      <ProfileModal
        isOpen={isProfileOpen}
        onClose={() => setIsProfileOpen(false)}
        connected={connected}
        privacyMode={status.privacy_mode}
      />

      <SetupWizard
        isOpen={isWizardOpen}
        setupStatus={setupStatus}
        audioDevices={audioDevices}
        selectedInputDev={selectedInputDev}
        selectedOutputDev={selectedOutputDev}
        setSelectedInputDev={setSelectedInputDev}
        setSelectedOutputDev={setSelectedOutputDev}
        onSaveDevices={handleSaveDevices}
        onFinishWizard={handleFinishWizard}
        onClose={() => setIsWizardOpen(false)}
        onSaveLlmConfig={handleSaveLlmConfig}
        localLlmModel={localLlmModel}
        setLocalLlmModel={setLocalLlmModel}
        cfAccountId={cfAccountId}
        setCfAccountId={setCfAccountId}
        cfApiToken={cfApiToken}
        setCfApiToken={setCfApiToken}
        openrouterApiKey={openrouterApiKey}
        setOpenrouterApiKey={setOpenrouterApiKey}
      />
    </div>
  );
}
