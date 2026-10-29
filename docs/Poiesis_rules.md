# Poiesis — Project Development Rules & Constitution

> **Status:** Active Law — All development decisions must be evaluated against these rules.
> These rules are derived from PRD v1.0, Final Architecture Reference, Agent Evolution Specs, ADRs, and observed architectural patterns.

---

## Part I — Product Identity Rules

### RULE-P1: This is NOT a chatbot
Poiesis is a **personal AI execution layer**, not a conversational chatbot. Every feature decision must answer: *"Does this help the user understand, decide, organise, execute, or supervise their digital work?"* If yes, it may belong. If it just makes the system chattier, it does not.

### RULE-P2: Voice is the primary interface — never degrade it
Every change to any part of the stack must be evaluated against its TTFA (Time-to-First-Audio) impact. The target is **< 800 ms**. Any feature that adds latency to the voice pipeline must come with a measured justification. Text and GUI are secondary.

### RULE-P3: Local-first is non-negotiable
Personal data (audio, transcripts, memories, tasks, calendar events) must stay on the user's machine by default. Cloud services are opt-in only. Never design a feature that silently requires cloud connectivity.

### RULE-P4: User data belongs to the user
No telemetry, no model training on private data, no data sales — **without explicit user consent**. The system must never silently collect, transmit, or use private data.

You **may** ask the user if they want to voluntarily share selected data (conversations, usage patterns) to help improve Poiesis. This must be:
- An explicit opt-in screen/prompt — never a pre-ticked default
- Granular (user chooses *what* to share, e.g. "only task commands, not conversations")
- Revocable at any time from settings
- Never a condition of using the product

The distinction is: **silent collection = never allowed. Asking the user = the right way.**

---

## Part II — Agent Hierarchy & Communication Rules

### RULE-A1: Kairo is the ONLY voice the user hears by default (Unified Manager Voice)
The user talks to Kairo (the Manager). Kairo talks to specialists. The user does **not** hear Kooki, the Researcher, or any future specialist unless they explicitly ask to switch (`"Talk to Kooki"` / `"Switch to organizer"`). This is the **Unified Manager Voice** principle.

**The exception for proactive notifications:**
When an agent (Kooki, Researcher, Scheduler) has something the user **needs to know** (a critical deadline breach, a schedule conflict, a completed research result), it pushes an event to the **Attention Queue**. Kairo evaluates and speaks on its behalf — the user still hears Kairo's voice, not the specialist's. The specialist does not interrupt directly.

> [!IMPORTANT]
> **Future proactive design** (V3+): Direct specialist voice interruptions may be permitted for P0-critical events, but only after the Attention Queue system, priority gating, and interruption scoring are fully implemented. **Do not pre-implement this.**

### RULE-A2: Kairo is an executive, not a do-everything agent
Kairo's job is: understand → delegate → synthesize → report. Kairo does not implement specialist logic. Do not put task management, calendar operations, email workflows, research crawling, or code execution inside Kairo's core.

```
Kairo decides WHO handles it.
The specialist decides HOW.
The tool executes WHAT.
```

### RULE-A3: Kooki is an operations agent, not a conversational peer
Kooki does not speak freely to the user unless the user has explicitly switched to `organizer` mode. In normal `manager` mode, Kooki's results are synthesized and spoken by Kairo. Kooki communicates its operational status to Kairo via structured `OrganizerResultEvent` objects — never through raw text replies.

### RULE-A4: Agents communicate via structured events, not text
Any inter-agent communication must use defined event schemas (`OrganizerResultEvent`, `ResearchResult`, `AttentionQueue` item). Never pass raw strings between agents as if they were people talking. This is a system — treat it like one.

### RULE-A5: Skins are identity, not capability
A skin changes Kairo's name, voice, personality tone, accent color, and avatar. It does **not** change Kairo's tools, routing logic, or authority level. A custom skin cannot gain new capabilities. Skins are cosmetic and behavioral overlays — not agent upgrades.

### RULE-A6: New agents only when the domain justifies one
Before creating a new agent, ask:
1. Does this domain have its own independent tools, permissions, and workflows?
2. Does this domain require reasoning that is fundamentally different from existing agents?

If you can build it as a Tool, Skill, or MCP integration — **do that instead**. The agent count must stay minimal and purposeful.

---

## Part III — Routing & Classification Rules

### RULE-R1: Laya classifies, the Policy Engine authorizes, agents execute
The routing chain is strict and must not be bypassed:

```
User Input
  → Laya (fast classifier: DIRECT / ORGANIZER / SYSTEM_TOOL)
  → PolicyEngine (is this allowed? at what tier?)
  → Agent (how to handle it)
  → Tool (execute deterministically)
```

Never shortcut this chain. Never call a tool directly from the voice pipeline. Never let the LLM self-route by picking from a list of agent names.

### RULE-R2: Laya routes quickly but does not replace LLM reasoning
Laya's role is fast pre-classification (< 50 ms). It returns a confidence score. Below the threshold, the ManagerRouter falls back to keyword heuristics, then to LLM. Laya's output is a hint — not an unoverridable command.

### RULE-R3: Never duplicate routing logic
The routing decision is made once, at the Manager layer. Do not re-implement intent detection inside Kooki, inside individual tools, or inside the voice pipeline. The `laya_decision` is attached to `ctx.metadata` and passed downstream — do not re-classify it.

### RULE-R4: Specialist mode is explicit and reversible
The user enters `organizer` mode by saying something like "Switch to Kooki" or "Talk to the organizer." The system confirms the switch. The user exits by saying "Switch back to Kairo" or "Go to manager." The `current_mode` state machine on `ManagerAgent` is the single source of truth. Nothing else should bypass it.

### RULE-R5: The routing cascade is single-pass and ordered — never re-route
Every user message passes through the routing steps **once, in order**. The first matching step returns immediately — later steps are never evaluated. No step may loop back, re-route, or recursively trigger the cascade. The order is:

```
Step 1: Memory command fast path       (< 1 ms)
Step 2: Explicit specialist switch     (< 1 ms)
Step 3: Identity inquiry fast path     (< 1 ms)
Step 4: Specialist mode passthrough    (~0 ms)
Step 5: Time/Date fast path            (< 1 ms, no LLM)
Step 6: Router decision (Laya)
Step 7: LLM prompt assembly (scoped tools)
Step 8: LLM generation (10s timeout)
```

### RULE-R6: Fast paths are strictly for deterministic operations — no heuristic expansion
Steps 1–5 are deterministic fast paths. They use exact state checks, structured memory commands, and deterministic services (`TimeService`). 
- Regex and pattern matching must be reserved exclusively for syntax with zero linguistic ambiguity (e.g. formatted time/date queries, exact system commands).
- Do **not** use regex heuristics to simulate intent classification (e.g., trying to catch all variations of exiting or routing). If an intent requires understanding natural language variation, it belongs to the neural classifier (Laya) or LLM fallback, not expanding regex tables.
- If `is_specialist_exit()` fails to resolve via exact matches, any fallback must be handled through structured classification or trained into Laya, keeping fast paths free of unbounded regex sprawl.

### RULE-R7: Tools given to the LLM are scoped by intent — never pass all tools
At Step 7 (LLM prompt assembly), only the tools relevant to the detected `RouteIntent` are injected. Never provide all 40+ tools to the LLM in a single call.

| RouteIntent | Tools passed to LLM |
|---|---|
| `DIRECT_RESPONSE` | None — pure generation, no function calling |
| `SYSTEM_TOOL` | Manager-owned tools + switch tool only |
| `ORGANIZER_DELEGATE` | Delegation tool + switch tool only |
| `RESEARCHER_DELEGATE` (V1.3+) | Researcher delegation tool + switch tool only |

Passing all tools at once: increases token cost, increases hallucinated tool calls, increases latency. Scoped injection is a hard requirement.

### RULE-R8: Routing confidence has a graceful degradation chain
When Laya's confidence is below threshold, the router falls back in order — never fails silently:

```
1. Laya classifier (high confidence)
2. Keyword heuristic matching (medium confidence fallback)
3. DIRECT_RESPONSE → LLM generation (default — always produces a result)
```

The routing system must always return a response to the user. Silent failure, null returns, and unhandled exceptions in the routing chain are not acceptable.

### RULE-R9: Before delegating to a specialist, verify it is healthy and ready
Kairo must verify both registration AND operational readiness via `AgentRegistry` before delegating any work:
```python
if not self.agent_registry or not self.agent_registry.has(agent_type):
    return "Specialist is not available."
if hasattr(self.agent_registry, "is_ready") and not self.agent_registry.is_ready(agent_type):
    return "Specialist is currently unavailable or recovering."
```
Never dispatch tasks to uninitialized, suspended, or crashed agents. Handle failures gracefully with clear user feedback instead of unhandled exceptions.

### RULE-R10: Agents may only call tools registered to them
Kairo cannot directly invoke Kooki's tools. Kooki cannot invoke Kairo's tools. Each agent calls tools from its own registered tool set. Cross-agent tool calling must go through a delegation call (`OrganizerAgent.run()`), not a direct tool registry lookup.

### RULE-R11: Laya must be retrained when a new RouteIntent is added
Adding a new specialist (e.g., Researcher at V1.3) requires a new `RouteIntent` label. This label must be added to Laya's training data (`laya_seeds.jsonl`) and the model must be re-finetuned before the new route is activated in production. Never add a `RouteIntent` that Laya doesn't know about — it will never be classified correctly.

### RULE-R12: No string-scraping fallback for LLM tool hallucinations (No patchwork)
Never write fallback logic that scrapes tool invocations out of plain LLM text strings (e.g. checking `if "delegate_to_organizer" in text`).
- If the model is expected to execute a tool or delegate, function calling / tool calling schemas must be strictly enforced.
- If the model emits the tool name as text instead of an actual structured tool call, handle it at the root cause:
  1. Verify the model provider supports native function calling.
  2. Enforce schema compliance via structured outputs or system prompt constraints.
  3. If a tool call was strictly required by the route but omitted, perform a structured single-turn retry or report an honest failure rather than parsing text pseudo-code.

### RULE-R13: Phase out heuristic regex in favor of Laya dataset expansion
Heuristic regex patterns (`RE_ORGANIZER`, `RE_SYSTEM_TOOL`, `RE_MEMORY`) are temporary scaffolds, not a permanent architecture.
- Do NOT patch routing mistakes by appending new regex rules or keywords.
- When an utterance is misrouted or ambiguous, add the utterance directly into Laya's evaluation and training datasets (`data/training/laya_seeds.jsonl`) and retrain Laya.
- The architectural goal is for Layer 1 to handle only non-ambiguous deterministic patterns, Layer 2 (Laya) to handle >= 95% of natural language classifications, and Layer 3 (LLM) to handle genuine novel ambiguity. Regex keyword dictionaries must be retired as Laya matures.

---

## Part IV — Proactivity Rules

### RULE-PRO1: No random proactivity. Ever.
The system must **never** interrupt the user simply to appear helpful or intelligent. Proactive behavior must be triggered by a meaningful, traceable event:

| Allowed Triggers | Not Allowed |
|---|---|
| Imminent hard deadline (< 60 min) | "I thought you'd like to know..." |
| Severe schedule collision | Random factoids |
| Blocked high-priority task | Unsolicited suggestions |
| Explicitly scheduled reminder | Chit-chat |
| Critical system event | "Just checking in..." |
| User-defined automation | Any LLM-hallucinated reason |

### RULE-PRO2: All proactive events go through the Attention Queue
No agent (Kooki, Scheduler, Researcher) may directly trigger a TTS output or interrupt the audio pipeline. They push a priority-tagged item to the **Attention Queue**. Kairo evaluates the queue at turn boundaries and decides whether to speak. This preserves the Unified Manager Voice and prevents audio chaos.

```
Priority levels:
P0 CRITICAL — Imminent deadline breach, severe collision → speak immediately at turn end
P1 HIGH     — Blocked priority task, unconfirmed high-stakes action → speak at next turn
P2 MEDIUM   — Routine deviation, soft deadline → surface in HUD first
P3 LOW      — Backlog reminders → HUD only, no voice
```

### RULE-PRO3: Every important autonomous action must be observable
If Poiesis did something proactively — the user can see it. Every background action goes to the execution log. The HUD shows it. Nothing happens in the dark.

---

## Part V — Tool & Policy Rules

### RULE-T1: Agents reason; tools execute. Never mix these.
A tool must be deterministic, stateless (except for DB writes), and schema-validated. Tools do not contain dialogue, LLM calls, routing logic, or agent state management. An agent calls a tool; a tool does not call another agent.

### RULE-T2: All tools must declare their permission tier explicitly
Do not rely on naming-convention inference. Every new `BaseTool` subclass must set `permission_tier` explicitly:

| Tier | Actions | Confirmation |
|---|---|---|
| Tier 1 | Read-only (get, list, search) | None |
| Tier 2 | Safe mutations (create, update) | Silent execute |
| Tier 3 | Reversible/significant (delete, send) | Voice confirmation |
| Tier 4 | Destructive/irreversible (bulk clear, wipe) | Strong GUI confirmation |

### RULE-T3: send_email is always Tier 3. No exceptions.
Email is irreversible once sent. The draft-hold pattern (compose → draft → user confirms → send) is mandatory. Never short-circuit this for "convenience."

### RULE-T4: Undo must work if undo is promised
If the system says "Say undo to reverse that" — undo must actually work. The `UndoManager` must be wired before any undo language is spoken. This is a live bug rule: never promise a capability that isn't implemented.

### RULE-T5: No hallucinated fallbacks
When a tool receives incomplete or ambiguous arguments, it returns an honest error or asks for clarification. It does **not** guess, fill in random values, or trigger a different tool as a fallback. Honest failure is better than silent wrong action.

---

## Part VI — Memory Rules

### RULE-M1: SQLite is the single source of truth
ChromaDB (semantic/vector memory) is a retrieval layer only. It does not override, replace, or conflict with SQLite records. If there is a discrepancy between SQLite and ChromaDB, SQLite wins.

### RULE-M2: LLMs do not write directly to permanent memory
Memory candidates extracted from conversation go through an extraction pipeline with confidence scoring. No raw LLM output is written directly into the permanent User Model or long-term memory store. Memory extraction is gated.

### RULE-M3: The context firewall is always active
When selecting memory for LLM context, the firewall strips data that is not relevant or not authorized for the current request scope. No memory leaks across privacy modes.

### RULE-M4: Privacy mode gates network access
| Mode | Behavior |
|---|---|
| Privacy | Local-only. No outbound requests. Researcher disabled. |
| Balanced | Network allowed. Privacy-respecting providers preferred. |
| Intelligence | Network allowed. Premium providers enabled if configured. |

---

## Part VII — Voice Pipeline Rules

### RULE-V1: The voice pipeline contains no agent logic
The voice pipeline (`VoicePipeline`) is responsible for: VAD, STT streaming, partial transcript handling, TTS synthesis, audio playback, and barge-in. It does not contain intent classification, memory operations, tool calls, or routing decisions. These belong to the manager layer.

### RULE-V2: Barge-in must be handled in < 32 ms
When VAD detects `SpeechStarted` during playback: stop audio, cancel the active turn, reset STT. This is a hard latency requirement. No async delay, no LLM round-trip, no waiting.

### RULE-V3: Sentence-chunked streaming is mandatory
Tokens from the LLM stream into a sentence buffer. The first complete sentence triggers TTS immediately. The user must hear something within the TTFA target — not wait for the entire LLM response.

### RULE-V4: No blocking calls in the audio event loop
`time.sleep()`, synchronous HTTP, blocking subprocess — none of these are permitted anywhere in the voice pipeline or its async handlers. The event loop must never stall.

### RULE-V5: TTS voice identity is owned by the skin
The TTS `voice_id` is a property of the active `Skin` model. The voice pipeline queries the skin manager for the current voice. No hardcoded voice IDs in the pipeline code.

### RULE-V6: PTT mode suspends all continuous-listening logic
When Push-to-Talk is active, the mic opens only when the user holds the button. In this mode:
- Continuous VAD gating is **suspended**
- Barge-in detection is **suspended** — the button press IS the barge-in
- The 32 ms stop rule does not apply (audio stops when the button is released)
- Sentence-chunked streaming still applies for the response

Never apply continuous-listen logic (VAD thresholds, barge-in timers) during PTT operation. They are different interaction models — treat them as such.

### RULE-V7: Tune the VAD trigger threshold for naturalness — not the stop latency
The 32 ms stop rule (RULE-V2) must never be relaxed for the sake of "naturalness." Naturalness in turn-taking comes from tuning **when barge-in triggers**, not from making the stop slower.

```
VAD trigger threshold (tunable):
  → How many ms of confident speech before the system commits to barge-in
  → A longer window (e.g. 200-400ms) prevents false triggers from coughs/filler sounds
  → This is where "natural feeling" is engineered

Stop latency (fixed at < 32 ms):
  → Once barge-in is committed — how fast does audio stop?
  → Must always be fast — a slow stop feels broken, not natural
```

Rule: **Trigger late, stop fast.**

### RULE-V8: Contextual fillers must be pre-generated PCM — never synthesized at runtime
Fillers ("Let me check...", "Hmm...", "Yes, go on...") are latency-sensitive. They must be pre-baked PCM audio clips loaded into memory at startup — never TTS-synthesized on demand. Runtime synthesis adds 200-400 ms of TTS latency, defeating the purpose entirely.

Two filler categories, both served from `assets/audio/fillers/`:

| Category | When | Examples |
|---|---|---|
| **Thinking fillers** | LLM or tool is slow, user is waiting | *"Let me check..."*, *"One moment..."* |
| **Turn-taking fillers** | Barge-in detected, system is resetting | *"Mm-hmm..."*, *"Yes, go on..."*, *"I'm listening..."* |

Fillers are played from a randomized pool to avoid repetition. They must never mask a slow barge-in stop — they are an overlay on top of correct behavior, not a substitute for it.

### RULE-V9: STT reconnection uses a single-flight guard — no stampede
If the STT WebSocket drops, exactly one reconnection attempt runs at a time. A `_is_reconnecting` lock must prevent multiple concurrent reconnection attempts. If a second drop is detected while reconnection is already in progress, it is ignored until the first attempt resolves.

### RULE-V10: Only final STT transcripts trigger agent processing
Partial transcripts from STT (interim results) must not be forwarded to the manager agent. Only finalized transcripts (or partials above a defined confidence threshold) enter the routing cascade. Processing partial results leads to duplicate agent invocations and racing responses.

### RULE-V11: Cancellation token must propagate to all tools and LLM calls
The `ExecutionContext.cancellation_token` is set when a barge-in occurs. Every tool call and every LLM generation call must check and respect this token. If a tool is mid-execution when barge-in fires, it must exit at the next safe checkpoint — not complete and then discard the result.

### RULE-V12: All proactive/scheduler audio goes through `pipeline.speak_notification()`
The Scheduler and any background agent may not call TTS directly. All proactive speech must be submitted via `pipeline.speak_notification(text)`. This ensures queue ordering, respects the current turn state, and prevents audio collision with an in-progress response.

---

## Part VIII — Skin & Persona Rules

### RULE-S1: One skin per agent slot at a time
A skin is active per agent slot (`manager`, `organizer`, etc.). Only one skin can be active per slot. Skin switches are runtime operations via `SkinManager.set_active_skin()`.

### RULE-S2: Persona prompt is the only LLM-visible identity surface
The `personality_prompt` (≤ 6 sentences) is the only part of a skin that the LLM sees. It declares: who the agent is, how it speaks, and who it is NOT. It does not grant new tools, permissions, or routing logic.

### RULE-S3: Skins cannot claim to be human
Every skin's `personality_prompt` must be written so the agent never deliberately represents itself as a human being. Personality and warmth are fine. Deception is not.

### RULE-S4: Future skins (marketplace) do not get elevated permissions
Third-party or marketplace skins operate in a sandboxed persona layer. They do not have access to system tools, elevated policy tiers, or private memory beyond what the base agent slot is authorized for.

---

## Part IX — Versioning & Feature Sequencing Rules

### RULE-SEQ1: Do not build V1.3 before V1.2 is stable
The versioning sequence is a dependency chain, not a suggestion:

```
V1.1 (reliable routing + tool accuracy)
  ↓
V1.2 (extensible platform: undo, capability registry, MCP, skills, policy hardening)
  ↓
V1.3 (Researcher specialist — requires V1.2 AgentRegistry and CapabilityRegistry)
  ↓
V1.4 (Coder specialist — requires verified Researcher delegation pattern)
  ↓
V2.0 (Objective Engine, multi-step planning — requires V1.4 baseline)
```

Starting a later version before the previous one is verified introduces technical debt that compounds. **No skipping stages.**

### RULE-SEQ2: V1.2 phases are sequential, not parallel
The 11 phases of V1.2 must be completed in order. No phase starts until the previous phase's acceptance criteria are fully verified. This prevents dependency hell.

### RULE-SEQ3: Every autonomous feature requires the safety layer first
Before adding any capability that acts without direct user command (proactive notifications, background jobs, auto-scheduling), the Policy Engine, Attention Queue, and undo system must already be in place.

---

## Part X — Engineering Standards Rules

### RULE-E1: Root-cause only. No patchwork.
Fix the architectural defect. Never add regex hacks, string overrides, or band-aids to mask a deeper bug. If you find yourself writing a workaround, stop and fix the root cause.

### RULE-E2: Strict typing everywhere
Python 3.11+ type annotations on all function signatures. Pydantic v2 schemas for all tool parameters, API payloads, and inter-agent events. `mypy`-clean code is the goal.

### RULE-E3: Structured logging with context
Use `structlog`. Every log entry must include `component`, `session_id`, `turn_id` where applicable. No unstructured `print()` or f-string logging in production code.

### RULE-E4: Tests verify before shipping
No version ships without running `pytest` and achieving green. Tests that interact with hardware (audio devices), GPU (PyTorch/CUDA models), or databases must explicitly tear down all resources in their teardown.

### RULE-E5: Dead code is deleted, not commented out
When replacing logic: delete the old code, remove the unused imports, clean the file. No commented-out blocks left behind. No orphaned functions.

---

## Part XI — Architectural Boundaries (Non-Negotiable)

These are the hard lines that must never be crossed regardless of feature pressure:

```
1.  Kairo does not become every specialist.
2.  Kooki does not become Kairo.
3.  Tools execute; agents reason.
4.  Policy decides authority — agents cannot self-authorize.
5.  Laya routes quickly — it does not replace LLM reasoning.
6.  Memory is controlled and user-owned — no silent writes.
7.  Cloud is optional — local must always work.
8.  High-risk actions require stronger authorization.
9.  Third-party skins and skills do not receive elevated permissions.
10. Skins do not change core agent capabilities.
11. Proactivity must have a meaningful, traceable trigger.
12. Every important autonomous action must be observable by the user.
13. The user hears Kairo's voice unless they explicitly choose otherwise.
14. Specialist agents do not interrupt the audio pipeline directly.
15. New agents are created only when the domain justifies one — prefer tools/skills.
16. No text-scraping patches for missing tool calls; resolve at schema, prompt, or model level.
17. Do not patch routing failures with new regex keywords; expand Laya datasets and retrain.
```

---

## Quick Decision Checklist

When evaluating any new feature or code change, run through this:

- [ ] Does it respect the Unified Manager Voice? (User hears Kairo unless they chose otherwise)
- [ ] Does it touch the voice pipeline? If yes: does TTFA stay < 800 ms?
- [ ] Does it store or transmit private data? If yes: is it local-first and opt-in?
- [ ] Does it add proactive behavior? If yes: does it go through the Attention Queue with a real trigger?
- [ ] Does it require a new agent? If yes: can it be a tool/skill/MCP instead?
- [ ] Does it mutate state? If yes: is the policy tier declared and the undo record written?
- [ ] Is this in scope for the current version (V1.x)? If V1.3+ feature, defer it.
- [ ] Does the test suite pass after this change?
