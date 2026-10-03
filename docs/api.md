# Poiesis Backend API Contract (V1)

**Status:** Approved & Implemented  
**Protocol:** HTTP/1.1 + Server-Sent Events (SSE)  
**Host:** `http://127.0.0.1:8000` (configurable)  
**Clients:** Tauri Floating HUD (`src-tauri` / `ui`) and CLI utilities

---

## 1. Overview & Architecture

The Poiesis desktop architecture separates the presentation layer from the core application intelligence:
- **Presentation Layer (Tauri v2 + React):** A lightweight, glassmorphic desktop HUD running in a transparent, frameless window. The GUI holds zero persistent business state and performs no direct database or file system mutations.
- **Application Engine (Python FastAPI):** Orchestrates the `PoiesisApp`, `ManagerAgent` (Kairo), `OrganizerAgent` (Kooki), `MemoryService` (SQLite + ChromaDB), `VoicePipeline`, and `ConfirmationManager`.

Communication between Tauri and Python occurs purely over `localhost` via standard REST endpoints and an asynchronous Server-Sent Events (SSE) event bridge.

```mermaid
flowchart LR
    subgraph Frontend["Tauri v2 Desktop App"]
        HUD["React HUD (ui/)"]
    end

    subgraph Backend["Python FastAPI (src/poiesis/interfaces/api)"]
        Routes["API Endpoints (/status, /message, /confirmation, /memory)"]
        SSE["SSE Bridge (/events)"]
        Core["PoiesisApp Core Engine"]
    end

    HUD -- "POST /message, GET /status" --> Routes
    HUD -- "SSE Connection" --> SSE
    Routes --> Core
    Core -- "EventBus Events" --> SSE
    SSE -- "Real-time updates" --> HUD
```

---

## 2. Global Conventions

- **Content-Type:** `application/json` (except `/events` which is `text/event-stream`).
- **CORS:** Origins permitted include `http://localhost:1420`, `http://127.0.0.1:1420`, `tauri://localhost`, and `https://tauri.localhost`.
- **Timestamps:** ISO-8601 UTC string (`YYYY-MM-DDTHH:MM:SS.mmmmmmZ`).
- **Error Responses:** Standard FastAPI error responses with `{ "detail": "<error_message>" }`.

---

## 3. Endpoints

### 3.1 `GET /health`
Liveness check for frontend initialization.

- **Response `200 OK`**:
```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

---

### 3.2 `GET /status`
Returns the current active identity, voice pipeline state, privacy mode, and active session identifier.

- **Response `200 OK`**:
```json
{
  "agent": "kairo",
  "skin": "kairo",
  "mode": "idle",
  "privacy_mode": "balanced",
  "session_id": "c97bbd88-cf6a-459d-9a49-2679859c9e92"
}
```

**Field Values:**
- `agent`: `"manager"` | `"organizer"`
- `skin`: `"kairo"` (cyan theme) | `"kooki"` (purple theme)
- `mode`: `"idle"` | `"listening"` | `"processing"` | `"speaking"`
- `privacy_mode`: `"privacy"` | `"balanced"` | `"intelligence"`
- `session_id`: Unique session UUID string

---

### 3.3 `POST /message`
Sends text query to the `PoiesisApp` engine for natural language processing, specialist routing, and execution.

- **Request Body**:
```json
{
  "text": "Add a task to submit the quarterly report tomorrow"
}
```

- **Response `200 OK`**:
```json
{
  "response": "I've scheduled 'submit the quarterly report' for tomorrow.",
  "agent": "kairo",
  "skin": "kairo"
}
```

---

### 3.4 `GET /events`
Establishes a persistent Server-Sent Events (SSE) connection streaming real-time system events from the core `EventBus` to the desktop HUD.

- **Content-Type**: `text/event-stream`
- **Cache-Control**: `no-cache`
- **Heartbeat**: A comment line `: keepalive\n\n` is emitted every 15 seconds if no events occur.

#### Event Stream Format
```
event: <event_type>
data: <json_payload>

```

#### Supported Event Types:

| Event Type | Description | Sample Data Payload |
|---|---|---|
| `transcript_partial` | Streaming STT interim text | `{"text": "remind me to check"}` |
| `transcript_final` | Final recognized user speech | `{"text": "remind me to check the oven"}` |
| `agent_changed` | Specialist or skin transition | `{"agent": "organizer", "skin": "kooki"}` |
| `tool_started` | Agent initiated tool execution | `{"tool_name": "create_task", "arguments": {...}}` |
| `tool_finished` | Agent finished tool execution | `{"tool_name": "create_task", "success": true}` |
| `confirmation_required` | Level B/C action needs approval | `{"request_id": "req-123", "action": "delete_all", "description": "Delete all emails?", "risk_level": "CRITICAL"}` |
| `privacy_mode_changed` | Active privacy mode toggled | `{"mode": "privacy", "description": "Privacy Mode: uses local models."}` |
| `tts_started` | Audio playback began | `{"text": "Understood."}` |
| `tts_finished` | Audio playback ended | `{}` |
| `scheduler_triggered` | Scheduled job/routine fired | `{"job_id": "job-001", "action": "check_weather"}` |

---

### 3.5 `POST /confirmation`
Submits a user decision for a pending high-risk tool action awaiting approval.

- **Request Body**:
```json
{
  "request_id": "req-123",
  "confirmed": true
}
```

- **Response `200 OK`**:
```json
{
  "status": "ok"
}
```

---

### 3.5A `POST /privacy`
Switches the active privacy/intelligence mode (`privacy`, `balanced`, `intelligence`). Takes effect immediately for subsequent requests.

- **Request Body**:
```json
{
  "mode": "privacy"
}
```

- **Response `200 OK`**:
```json
{
  "status": "ok",
  "privacy_mode": "privacy",
  "message": "Privacy Mode: uses local models. Your data doesn't leave this device."
}
```

---

### 3.6 `GET /memory`
Retrieves memories stored in the semantic and structured memory stores.

- **Query Parameters**:
  - `category` (optional, string): Filter by category (e.g., `preference`, `fact`, `work`, `routine`).
  - `limit` (optional, int, default `20`): Maximum entries to return.

- **Response `200 OK`**:
```json
{
  "memories": [
    {
      "id": "mem-456",
      "content": "Prefers dark mode in all applications",
      "category": "preference",
      "created_at": "2026-10-01T12:00:00.000000Z"
    }
  ]
}
```

---

### 3.7 `DELETE /memory/{id}`
Deletes a specific memory from both SQLite and ChromaDB by ID.

- **Response `200 OK`**:
```json
{
  "status": "ok"
}
```

- **Response `404 Not Found`**:
```json
{
  "detail": "Memory with id mem-999 not found"
}
```

---

## 4. Verification & Testing

Unit tests for this contract are maintained in [`tests/unit/test_api.py`](file:///home/avinash/projects/Aither_Project/tests/unit/test_api.py). All endpoints are verified with automated test suites verifying status codes, request/response models, and SSE event streaming.
