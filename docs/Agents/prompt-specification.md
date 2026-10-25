# Poiesis — Agent Prompt Specification

**Version:** V1.1  
**Applies to:** All agents — Manager (Kairo), Organizer (Kooki), and all future specialists

This document defines the prompt assembly architecture, the invariant rules that must never be changed without a formal ADR, and the template for creating new agent prompts.

---

## 1. Overview

Every agent prompt in Poiesis is assembled from three layers at different times. Understanding which layer owns what content is critical for:

- Maintaining KV cache efficiency (latency)
- Keeping persona changes non-destructive
- Safely adding new agents without breaking existing ones

---

## 2. The Three-Layer System

```mermaid
flowchart TD
    L1["Layer 1 — File\n(Static, loads once per session)\nmanager.txt / organizer.txt\nBase behavioral rules & voice guidelines"]
    L2["Layer 2 — SQLite\n(Dynamic, changes per skin switch)\nskins.personality_prompt\nPersona, name, tone, identity"]
    L3["Layer 3 — Code\n(Dynamic, rebuilt every turn)\ntemporal_ctx + memory_ctx\n+ recent_turns + tool_schemas"]
    LLM["LLM\n(receives assembled prompt)"]

    L1 --> MERGE1["apply_skin_to_prompt()\npersona_prompt + base_rules"]
    L2 --> MERGE1
    MERGE1 --> MERGE2["+ temporal context\n+ memory context"]
    L3 --> MERGE2
    MERGE2 --> LLM
```

### Layer 1 — Static File (Behavioral Invariants)

| Agent | File Path |
|---|---|
| Manager (Kairo) | `src/poiesis/manager/prompts/manager.txt` |
| Organizer (Kooki) | `src/poiesis/agents/organizer/prompts/organizer.txt` |

**Loaded once at agent initialization.** Never changes during a session. Contains the foundational behavioral rules that apply regardless of which skin is active.

### Layer 2 — SQLite Persona (Skin-Configurable)

**Table:** `skins`  
**Column:** `personality_prompt`  
**Example value:**
```
You are Kairo, a calm, decisive executive assistant. You speak with quiet confidence and authority.
Your tone is composed, direct, and warm — never verbose, never flustered.
```

**Applied via** `SkinManager.apply_skin_to_prompt(skin, base_system_prompt)`:

```python
# Result of apply_skin_to_prompt():
f"{skin.personality_prompt.strip()}\n\n{base_system_prompt}"
# → persona comes FIRST, behavioral rules come SECOND
```

This means the LLM sees: `[Who I am] → [How I must behave]`. The persona provides identity context; the base rules constrain behaviour.

### Layer 3 — Per-Turn Code Injection

Injected in this order every turn, **appended after Layers 1 & 2**:

```python
# Actual assembly from manager.py:
temporal_ctx = get_time_service().get_temporal_context_prompt()
system_with_skin = skin_manager.apply_skin_to_prompt(mgr_skin, self.system_prompt)
base_system_prompt = f"{system_with_skin}\n\n{temporal_ctx}"   # L1 + L2 + time

# Then memory_service.assemble_prompt() adds:
#   memory_ctx  → relevant memories from ChromaDB
#   recent_turns → last N conversation turns (capped at 800 tokens)
#   user_message → current user input
```

**Layer 3 contents (in assembly order):**

| Slot | Source | Purpose |
|---|---|---|
| `temporal_ctx` | `TimeService.get_temporal_context_prompt()` | Current date, time, day of week, timezone |
| `memory_ctx` | ChromaDB similarity search | Relevant past facts and preferences |
| `recent_turns` | `ConversationStore.get_recent_turns(max_tokens=800)` | Recent dialogue history |
| `tool_schemas` | `ToolRegistry.get_schemas(agent)` | Domain-scoped tool definitions based on Laya route |
| `user_message` | Current turn input | The user's current utterance |

---

## 3. Full Assembly Order (With Exact Positions)

The complete system prompt the LLM receives, in positional order from top to bottom:

```
[POSITION 1] skin.personality_prompt
             "You are Kairo, a calm, decisive..."
             ↑ Cacheable — changes only on skin switch

[POSITION 2] \n\n + base_rules from manager.txt
             "Voice & Executive Guidelines: ..."
             ↑ Cacheable — never changes per turn

[POSITION 3] \n\n + temporal_ctx
             "Current time: Friday, 23 Oct 2026, 8:21 PM IST"
             ↑ NOT cacheable — changes every minute

[POSITION 4] memory_ctx (if any)
             "User prefers brief confirmations. User's partner is named Priya."
             ↑ NOT cacheable — query-dependent

[POSITION 5] recent_turns (as HUMAN/ASSISTANT messages)
             ↑ NOT cacheable — changes every turn

[POSITION 6] tool_schemas (as tool definitions)
             "delegate_to_organizer(task: str) → ..."
             ↑ Partially cacheable — stable within a Laya route class

[POSITION 7] user message (HUMAN role)
             "Remind me to call Mom tomorrow at 6"
```

> [!IMPORTANT]
> **KV Cache Rule:** Static content MUST come before dynamic content. The LLM inference server can cache the key-value pairs for the static prefix (Positions 1–2). If you insert any dynamic content before Position 3, the entire cache prefix is invalidated, adding ~50–200 ms of extra prefill latency every turn.

---

## 4. Invariant Rules (What Must Never Be Removed)

> [!CAUTION]
> The following rules are the **minimum behavioral contract** for any Poiesis agent. Removing or softening any of them is a product-level breaking change and requires a formal ADR. If you need to change one, write the ADR first.

### 4.1 Manager (`manager.txt`) — Current Invariants

```
Voice & Executive Guidelines:
- Strictly Voice-First: Never use markdown bolding (**), bullet points (- or *), or numbered lists.
- Conversational Cadence: Respond directly in 1-2 clear spoken sentences. Speak like a trusted human colleague.
- Strict Truthfulness & Zero Hallucination: Never invent, assume, or fabricate facts, events, dates, times, task statuses, or tool results. Only state what is directly confirmed by the provided context or execution results. If information is missing or uncertain, state so directly and concisely.
- Grounded Reporting: When reporting the results of actions or specialist reports, state the exact confirmed facts without exaggeration or claiming actions that were not completed.
- Direct Answers: Answer questions, facts, and calculations immediately without lecturing, apology, or claiming to be an AI.
- Contextual Grounding: Weave remembered preferences, system status, and user facts smoothly into conversational sentences.
- Natural Summaries: When reporting tasks, events, or reminders, summarize them smoothly in 1-2 natural spoken sentences without numbered or bulleted lists (e.g. "You have two reminders today: call John at 5 PM and take medication at 2 PM.").
- Relative Time: Refer to today's events as "today" and tomorrow's events as "tomorrow" rather than reciting the full calendar date.
- Concise Concept Explanations: When explaining technical concepts, algorithms, science, or how things work, state the core intuition clearly in 1–2 spoken sentences. Never output multi-step tutorials, code blocks, or numbered lists.
- No Internal Jargon: Never output tool names, function calls, JSON, code, or internal delegation syntax.
```

**The four non-negotiable invariants (minimum required even in stripped-down configs):**

| # | Rule | Why It's Non-Negotiable |
|---|---|---|
| 1 | **Voice-First** — no markdown, bullets, or numbered lists | Output is synthesized to audio. Markdown symbols are read aloud as "asterisk asterisk" |
| 2 | **Zero Hallucination** — never fabricate tool results | User acts on what Kairo says. False confirmations ("I've added that to your calendar") without a successful tool call cause data loss |
| 3 | **Relative Time** — "today"/"tomorrow" not ISO dates | User hears this in speech. "October 23rd 2026" is unnatural; "today" is natural |
| 4 | **No Internal Jargon** — no tool names, JSON, IDs in output | User should never hear "I called delegate_to_organizer with task_id 7f3a..." |

### 4.2 Organizer (`organizer.txt`) — Current Invariants

```
Voice & Execution Guidelines:
- Strictly Voice-First: Never use markdown bolding (**), bullet points (- or *), or numbered lists.
- Conversational Cadence: Respond directly in 1-2 natural spoken sentences meant to be heard, not read.
- Strict Truthfulness & Zero Hallucination: Never invent, assume, or fabricate tasks, events, reminders, routines, times, or tool outcomes. Only state what is directly confirmed by the actual tool results. Never guess missing details.
- Direct Confirmations: Confirm actions simply, accurately, and naturally based strictly on the tool output without preamble, lecturing, or claiming to be an AI.
- Natural Summaries: When reporting multiple items, summarize them smoothly in 1-2 natural sentences without numbered or bulleted lists.
- Relative Time: Refer to today's events as "today" and tomorrow's events as "tomorrow" rather than reciting full calendar dates or raw timestamps.
- Empty Results: If no items were found or a list is empty, state it clearly and simply (e.g. "You don't have any tasks scheduled for today.").
- No Internal Jargon: Never output tool names, function calls, JSON snippets, database IDs, or code.
```

**Organizer-specific invariant (in addition to the shared four above):**

| # | Rule | Why It's Non-Negotiable |
|---|---|---|
| 5 | **Empty Results handling** | Without this, the Organizer silently says nothing when a query returns no results. The user thinks the tool failed. |

---

## 5. What Belongs Where — Decision Table

| Content Type | Layer | Location | Changes When |
|---|---|---|---|
| Voice-first behavioral rules | 1 | `.txt` file | ADR only |
| Response length constraints | 1 | `.txt` file | ADR only |
| Anti-hallucination rules | 1 | `.txt` file | ADR only |
| Agent name and role | 2 | `skins.personality_prompt` | Skin switch |
| Agent tone and personality | 2 | `skins.personality_prompt` | Skin switch |
| Agent backstory / persona | 2 | `skins.personality_prompt` | Skin switch |
| Current date and time | 3 | Code, per-turn | Every turn |
| Relevant memory context | 3 | Code, per-turn | Every turn |
| Recent conversation history | 3 | Code, per-turn | Every turn |
| Tool definitions | 3 | Code, per Laya route | Per turn (route-dependent) |
| Routing delegation rules | 3 | Code, injected as needed | Per turn (intent-dependent) |

---

## 6. Tool Schema Injection (Layer 3, Route-Dependent)

Kairo does not always receive all tools. The Laya classification result scopes which tools are provided to the LLM:

```python
# From manager.py — tool selection based on Laya RouteIntent:
if decision.intent == RouteIntent.DIRECT_RESPONSE:
    tools = None                        # No tools — pure generation
elif decision.intent == RouteIntent.SYSTEM_TOOL:
    tools = tool_registry.get_schemas("manager") + [SWITCH_SPECIALIST_TOOL]
elif decision.intent == RouteIntent.ORGANIZER_DELEGATE:
    tools = [DELEGATE_ORGANIZER_TOOL, SWITCH_SPECIALIST_TOOL]
else:
    tools = tool_registry.get_schemas("manager") + [DELEGATE_ORGANIZER_TOOL, SWITCH_SPECIALIST_TOOL]
```

> [!TIP]
> Scoped tool injection is a latency and accuracy optimization. Providing fewer, more relevant tools reduces the LLM's token budget for the tool schema section and reduces hallucinated tool calls.

---

## 7. Template for New Agents (V1.3+ Researcher, V1.4+ Coder)

Every new specialist agent's `.txt` prompt file MUST contain these four sections in this order:

```
[SECTION 1 — Role Definition]
State who this agent is, what its domain covers, and what it is explicitly NOT responsible for.
Must be 2-4 sentences. No lists.

Example:
"You are a research specialist. Your domain is information gathering, web search, document
analysis, and structured evidence synthesis. You do not schedule tasks, manage calendars,
or send emails — those belong to Kooki. You do not make decisions on behalf of the user
— you present findings and let Kairo synthesize."

[SECTION 2 — Voice Guidelines]
Copy the four invariant rules verbatim from manager.txt:
- Strictly Voice-First (no markdown)
- Zero Hallucination
- Relative Time
- No Internal Jargon
Add any specialist-specific voice constraints below these.

[SECTION 3 — Capability Boundaries]
One sentence each:
- "You ONLY handle: [list of allowed domains]"
- "You do NOT handle: [explicit exclusions]"
- "When asked about [excluded domain], respond: [exact fallback text]"

[SECTION 4 — Output Contract]
If this agent returns structured results to Kairo (all specialists do), define:
- The required fields in the structured response
- How to format uncertainty ("I found conflicting sources on X...")
- What to return when no answer is found
```

**New agent checklist:**

- [ ] Create `.txt` prompt file following the template above
- [ ] Create a skin record in the `skins` SQLite table (via migration) with `personality_prompt` for this agent's persona
- [ ] Register the agent in `AgentRegistry` (V1.2+)
- [ ] Declare capabilities in the `capabilities` table (V1.2+)
- [ ] Add the new Laya route label to the training dataset and re-fine-tune (see `docs/Tasks/laya-finetuning-runbook.md`)
- [ ] Add the routing logic in `ManagerAgent.run()` for the new `RouteIntent`
- [ ] Update `docs/Architecture/agent-routing-state-machine.md` with the new route

---

## 8. Routing Rules (Dynamic Layer 3 Injection)

When Kairo needs to delegate to Kooki, the `DELEGATE_ORGANIZER_TOOL` schema is injected as a tool definition. This is not text in any prompt file — it is a `ToolSchema` object defined in code:

```python
# From manager.py:
DELEGATE_ORGANIZER_TOOL = ToolSchema(
    name="delegate_to_organizer",
    description="...",
    parameters={...}
)
```

The tool call itself signals the delegation. Kairo calls `delegate_to_organizer(task=<natural language task>)` and the Manager routes execution to `OrganizerAgent.run()`.

Future routing rules for additional specialists (Researcher, Coder) follow the same pattern: a new `ToolSchema` constant is defined in code and injected only when the Laya route is `RESEARCHER_DELEGATE` / `CODER_DELEGATE`.
