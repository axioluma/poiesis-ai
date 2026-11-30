export interface ChatExchange {
  id: string;
  query: string;
  reply?: string;
  agent: string;
  skin: string;
  status: "thinking" | "speaking" | "done" | "error";
  createdAt: number;
  expiresAt?: number | null;
}

export type LogSource =
  | "vad"
  | "stt"
  | "router"
  | "manager"
  | "organizer"
  | "tool"
  | "tts"
  | "policy"
  | "system";

export interface PerformanceMetrics {
  ttfa_ms?: number | null;
  stt_latency_ms?: number | null;
  llm_ttft_ms?: number | null;
  tts_latency_ms?: number | null;
  full_response_ms?: number | null;
}

export interface StatusState {
  agent: string;
  skin: string;
  skin_name: string;
  voice_state: string;
  privacy_mode: string;
  llm_provider?: string;
  session_id: string;
  avatar_path?: string | null;
  accent_color?: string | null;
}

export interface TaskData {
  id: string;
  title: string;
  description?: string | null;
  status: string;
  priority: string;
  due_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface CalendarEventData {
  id: string;
  title: string;
  description?: string | null;
  start_at: string;
  end_at: string;
  location?: string | null;
  is_all_day: boolean;
  created_at: string;
}

export interface ReminderData {
  id: string;
  title: string;
  remind_at: string;
  is_recurring: boolean;
  recurrence_rule?: string | null;
  is_done: boolean;
  created_at: string;
}

export interface MemoryItemData {
  id: string;
  content: string;
  category?: string;
  importance?: number;
  confidence?: number;
  source?: string;
  created_at: string;
}

export interface ConfirmationData {
  request_id?: string;
  action: string;
  prompt?: string;
  details?: Record<string, any>;
  tier?: number;
  risk_level?: string;
}

export interface CurrentActionData {
  tool_name: string;
  status: "running" | "completed" | "failed";
}

export interface AudioDeviceItem {
  index: number;
  name: string;
  type: string;
  channels: number;
  is_default: boolean;
}

export interface AudioDevicesResponse {
  input_devices: AudioDeviceItem[];
  output_devices: AudioDeviceItem[];
  default_input?: number | null;
  default_output?: number | null;
}

export interface SetupStatusResponse {
  first_run_completed: boolean;
  models_ready: boolean;
  models: Record<string, boolean>;
  active_manager: string;
  active_organizer: string;
  llm_provider: string;
  llm_ready: boolean;
  local_llm_available?: boolean;
  local_llm_model?: string;
  local_llm_models?: string[];
}

export interface ModelInfoItem {
  name: string;
  category: string;
  provider: string;
  is_installed: boolean;
  is_active: boolean;
  size_mb: number;
  description: string;
}

export interface ModelsStatusResponse {
  models: ModelInfoItem[];
  total_installed_mb: number;
  active_stt: string;
  active_tts: string;
  active_router: string;
  active_llm?: string;
}

export type AppWindowMode = "full" | "capsule";
export type RadialDestination = "chat" | "agents" | "memory" | "calendar";
export type NavigationState =
  | "home"
  | "chat"
  | "agents"
  | "tasks"
  | "calendar"
  | "reminders"
  | "memory"
  | "settings"
  | "profile";

export interface CpuTelemetryData {
  percent: number;
  cores: number;
  freq_mhz: number;
}

export interface GpuTelemetryData {
  available: boolean;
  name: string;
  util_percent: number;
  vram_used_mb: number;
  vram_total_mb: number;
  vram_percent: number;
  temp_c?: number | null;
}

export interface MemoryTelemetryData {
  used_bytes: number;
  total_bytes: number;
  percent: number;
  used_gb: number;
  total_gb: number;
}

export interface NetworkTelemetryData {
  rx_bytes_per_sec: number;
  tx_bytes_per_sec: number;
  total_rx_bytes: number;
  total_tx_bytes: number;
}

export interface SystemTelemetryData {
  timestamp: number;
  cpu: CpuTelemetryData;
  memory: MemoryTelemetryData;
  gpu: GpuTelemetryData;
  network: NetworkTelemetryData;
}



