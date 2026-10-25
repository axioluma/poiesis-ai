# Agent Routing State Machine

**Version:** V1.2  
**Source:** `src/poiesis/manager/manager.py` — `ManagerAgent.run()`

This document defines the exact decision cascade that processes every user message, the `current_mode` state machine, and the integration points for adding a third specialist agent.

---

## 1. Full `ManagerAgent.run()` Decision Cascade

Every user message passes through these checks **in order**. The first matching step returns immediately — later steps are not evaluated.

```mermaid
flowchart TD
    START([User message arrives]) --> S0

    S0["Step 0\nResolve active skins\nSet ctx.current_agent"] --> S1

    S1{"Step 1\nMemory command?\nmemory_handler.is_memory_command()"}
    S1 -- Yes --> R1["memory_handler.handle_command()\n< 1 ms fast path\nReturn immediately"]
    S1 -- No --> S2

    S2{"Step 2\nExplicit specialist switch?\nRE_SWITCH_TO_ORGANIZER.search()"}
    S2 -- Yes --> R2["current_mode = 'organizer'\nPublish agent change event\nReturn switch confirmation"]
    S2 -- No --> S3

    S3{"Step 3\nIdentity inquiry?\nRE_IDENTITY_INQUIRY.search()"}
    S3 -- Yes --> R3["Return who-am-I response\nbased on current_mode"]
    S3 -- No --> S4

    S4{"Step 4\nIn Organizer specialist mode?\ncurrent_mode == 'organizer'"}
    S4 -- Yes --> S4a{"Exit intent?\nis_specialist_exit()"}
    S4a -- Yes --> R4a["current_mode = 'manager'\nPublish agent change event\nReturn switch confirmation"]
    S4a -- No --> R4b["Pass directly to OrganizerAgent.run()\nReturn organizer response"]
    S4 -- No --> S5

    S5{"Step 5\nDirect time/date query?\nRE_TIME_INQUIRY / RE_DATE_INQUIRY"}
    S5 -- Yes --> R5["TimeService fast path\n< 1 ms — no LLM\nReturn formatted time/date"]
    S5 -- No --> S6

    S6["Step 6\nRouter decision\nrouter.route(user_text, ctx)\n→ RoutingDecision"]

    S6 --> S6a{"RouteIntent?"}

    S6a -- "ORGANIZER_DELEGATE" --> R6a["Attach laya_decision to ctx.metadata\nCall OrganizerAgent.run() directly\nSynthesize response via _synthesize_delegated_response()\nReturn Manager-voiced result"]

    S6a -- "SYSTEM_TOOL + is_safe_direct_execution" --> R6b["_resolve_system_tool(user_text)\nExecute via ToolRegistry\nReturn formatted result\n(skips LLM entirely)"]

    S6a -- "DIRECT_RESPONSE" --> S7
    S6a -- "No match / fallback" --> S7

    S7["Step 7\nAssemble LLM prompt\nLayer 1+2+3 assembly\nScope tools by intent"]

    S7 --> S8["Step 8\nLLM generation\nllm.generate(messages, tools)\n10 second timeout"]

    S8 --> S8a{"LLM response type?"}

    S8a -- "Tool call" --> R8a["Execute tool via ToolRegistry\nPublish tool events\nFormat and return result"]
    S8a -- "Direct text" --> R8b["Sanitize response\n(strip markdown, truncate)\nReturn to user"]
    S8a -- "Timeout / Error" --> R8c["Return graceful fallback\n'Something went wrong...'"]
```

---

## 2. Router (`ManagerRouter`) Decision Logic

The `router.route()` call at Step 6 returns a `RoutingDecision` with a `RouteIntent`. The router checks in this priority order:

| Priority | Source | Intent Labels |
|---|---|---|
| 1 (fastest) | Laya classifier | `ORGANIZER_DELEGATE`, `SYSTEM_TOOL`, `DIRECT_RESPONSE` |
| 2 (fallback) | Keyword heuristics | Same set — used if Laya confidence < threshold |
| 3 (default) | No match | `DIRECT_RESPONSE` — goes to LLM generation |

### `RouteIntent` Values

```python
class RouteIntent(str, Enum):
    ORGANIZER_DELEGATE = "organizer_delegate"   # Route to Kooki
    SYSTEM_TOOL = "system_tool"                 # Execute system tool directly
    DIRECT_RESPONSE = "direct_response"         # LLM generates answer without tools
```

### How Laya Decision Propagates

```
VoicePipeline → Laya.classify(transcript)
    → ClassificationDecision(route, intent, action, confidence, is_safe_direct_execution)
    → ManagerRouter.route() receives this decision
    → Returns RoutingDecision wrapping Laya's output
    → ctx.metadata["laya_decision"] = decision  (forwarded to Organizer)
    → OrganizerAgent reads laya_decision to skip its own intent inference
```

---

## 3. `current_mode` State Machine

`current_mode` is an instance variable on `ManagerAgent`. It controls whether the next turn goes to Manager (Kairo) or bypasses directly to Organizer (Kooki).

```mermaid
stateDiagram-v2
    [*] --> manager : App startup

    manager --> organizer : RE_SWITCH_TO_ORGANIZER matches\n("switch to kooki", "talk to organizer")
    organizer --> manager : is_specialist_exit() returns True\n("switch back", "talk to kairo", "go to manager")

    manager --> manager : All normal turns
    organizer --> organizer : All turns while in specialist mode\n(pass-through to OrganizerAgent.run())
```

**Valid states:**

| State | Value | Meaning |
|---|---|---|
| Manager mode | `"manager"` | All turns processed by ManagerAgent with routing |
| Organizer mode | `"organizer"` | All turns bypass Manager and go directly to OrganizerAgent |

**Transition triggers:**

| Trigger | Transition |
|---|---|
| `RE_SWITCH_TO_ORGANIZER.search(user_text)` matches | `manager → organizer` |
| `is_specialist_exit(message)` returns `True` | `organizer → manager` |

**Important:** `current_mode` is **instance-level state, not session-level**. It does not persist across app restarts. Each new `PoiesisApp` initialization starts in `"manager"` mode.

**Event emissions on transition:** Both transitions call `_publish_agent_change()` which publishes an event to the event bus. The HUD consumes this event to update the displayed agent identity and accent color.

---

## 4. How `ClassificationDecision` Propagates

```
[Laya Adapter]
  classify(text) → ClassificationDecision {
    route: RouteIntent
    action: str          (e.g. "create_task")
    confidence: float
    is_safe_direct_execution: bool
    intent: RouteIntent
  }

[ManagerRouter]
  route(text, ctx) wraps this → RoutingDecision

[ManagerAgent.run()]
  decision.intent == ORGANIZER_DELEGATE?
    → ctx.metadata["laya_decision"] = decision
    → OrganizerAgent.run(message, ctx)

[OrganizerAgent.run()]
  reads ctx.metadata.get("laya_decision")
    → Uses pre-classified action to skip its own LLM intent inference
    → Selects the already-identified tool directly
    → This is the "fast path" that avoids a second LLM call
```

---

## 5. How to Add a Third Specialist Agent (V1.3 Researcher)

Adding a new specialist requires changes in exactly five places. Make all five changes atomically or the routing will be broken between deploys.

### Step 1: Add the new `RouteIntent` label

In `src/poiesis/manager/router.py`:

```python
class RouteIntent(str, Enum):
    ORGANIZER_DELEGATE = "organizer_delegate"
    SYSTEM_TOOL = "system_tool"
    DIRECT_RESPONSE = "direct_response"
    RESEARCHER_DELEGATE = "researcher_delegate"  # ← ADD
```

### Step 2: Add the delegation tool schema

In `src/poiesis/manager/manager.py` (alongside `DELEGATE_ORGANIZER_TOOL`):

```python
DELEGATE_RESEARCHER_TOOL = ToolSchema(
    name="delegate_to_researcher",
    description="Delegate a research, web search, or document analysis task to the Researcher specialist.",
    parameters={
        "type": "object",
        "properties": {
            "research_objective": {
                "type": "string",
                "description": "The research goal or question to investigate"
            }
        },
        "required": ["research_objective"]
    }
)
```

### Step 3: Add routing logic in `ManagerAgent.run()`

After the `ORGANIZER_DELEGATE` block (Step 6 in the cascade), add:

```python
if decision and decision.intent == RouteIntent.RESEARCHER_DELEGATE:
    researcher = self.get_researcher()
    if researcher:
        ctx.metadata["laya_decision"] = decision
        ctx.metadata["delegated_by_manager"] = True
        researcher_resp = await researcher.run(
            Message(role=Role.USER, content=user_text),
            context=ctx,
        )
        ctx.metadata.pop("delegated_by_manager", None)
        final_content = await self._synthesize_delegated_response(user_text, researcher_resp, ctx)
        ...
        return Response(content=final_content, agent_name=self.agent_type, ...)
```

### Step 4: Add to tool injection list (Step 7 tool scoping)

```python
elif decision.intent == RouteIntent.RESEARCHER_DELEGATE:
    tools = [DELEGATE_RESEARCHER_TOOL, SWITCH_SPECIALIST_TOOL]
```

### Step 5: Add new Laya route label to training data and re-train

Add seed queries like `"Research quantum computing"`, `"Find me information about..."`, `"Look up..."` with `route: "RESEARCHER_DELEGATE"` to `data/training/laya_seeds.jsonl`. Re-run the fine-tuning runbook (`docs/Tasks/laya-finetuning-runbook.md`).

### `current_mode` for New Specialist

The `current_mode` state machine needs a new state for each new specialist that can be "locked into":

```python
# Add to ManagerAgent:
RE_SWITCH_TO_RESEARCHER = re.compile(
    r"\b(switch to researcher|talk to researcher|researcher mode)\b",
    re.IGNORECASE
)

# In run():
if RE_SWITCH_TO_RESEARCHER.search(user_text):
    self.current_mode = "researcher"
    ...
```

---

## 6. Tool Registry Scoping (Step 7 Detail)

The set of tools provided to the LLM at Step 7 is determined by `RouteIntent`:

| `RouteIntent` | Tools Injected to LLM |
|---|---|
| `DIRECT_RESPONSE` | `None` (no tools — pure generation, no function calling) |
| `SYSTEM_TOOL` | `tool_registry.get_schemas("manager")` + `SWITCH_SPECIALIST_TOOL` |
| `ORGANIZER_DELEGATE` | `[DELEGATE_ORGANIZER_TOOL, SWITCH_SPECIALIST_TOOL]` |
| No Laya decision | All manager tools + `DELEGATE_ORGANIZER_TOOL` + `SWITCH_SPECIALIST_TOOL` |

> [!TIP]
> This scoped injection is a key latency and accuracy optimization. Providing only the 1–2 most relevant tools instead of all 45 dramatically reduces LLM token usage and hallucinated tool calls.

---

## 7. Fast-Path Summary (Latency Budget)

| Step | Latency | Skips |
|---|---|---|
| Memory command | < 1 ms | Everything below |
| Explicit specialist switch | < 1 ms | Everything below |
| Identity inquiry | < 1 ms | Everything below |
| Organizer specialist mode passthrough | ~0 ms overhead | Manager LLM |
| Time/date direct | < 1 ms | Laya + LLM |
| Laya → ORGANIZER_DELEGATE direct dispatch | ~15–25 ms (Laya) | Manager LLM |
| Laya → SYSTEM_TOOL direct execute | ~15–25 ms (Laya) + tool exec | Manager LLM |
| LLM generation | 300–1500 ms | — |
