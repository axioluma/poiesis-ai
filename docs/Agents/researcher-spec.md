# Researcher Agent Specification

**Version:** V1.3  
**Status:** Pre-implementation — this spec defines what to build, not what exists today.  
**Prerequisite:** V1.2 extension layer (AgentRegistry, CapabilityRegistry, MCP interface) must be fully operational before Researcher development starts.

---

## 1. Role Definition

The Researcher is a **specialist agent** — it does not speak directly to the user in conversation. It accepts a structured research objective from Kairo, performs multi-step information gathering, and returns a structured `ResearchResult` that Kairo synthesizes into a natural spoken response.

**Domain:** Web search, document analysis, source citation, evidence synthesis, factual research.

**Explicitly NOT the Researcher's responsibility:**
- Scheduling, tasks, reminders, calendar, email — these belong to Kooki
- Executing code, managing files, running tools with side-effects — these belong to the future Coder agent
- Making decisions on behalf of the user — the Researcher presents findings, Kairo synthesizes
- Storing memories — memory operations belong to Kairo's memory layer

---

## 2. Agent Identity (Skin)

The Researcher needs a registered skin for its persona. Suggested defaults:

```python
Skin(
    id="aria",
    name="Aria",
    agent_type="researcher",
    voice_id="aura-athena-en",   # → kokoro: bf_emma (precise, measured)
    personality_prompt=(
        "You are Aria, a precise and methodical research specialist. "
        "You present findings with careful qualifications and always ground your conclusions "
        "in the sources you have reviewed. "
        "You are the AI research specialist speaking with the user; you are Aria, and the person "
        "you are assisting is the user. Never refer to the user as Aria."
    ),
    accent_color="#34D399",
    avatar_path="assets/avatars/aria.png",
)
```

The Researcher's **prompt file** (`src/poiesis/agents/researcher/prompts/researcher.txt`) must follow the four-section template from `docs/Agents/prompt-specification.md`:
1. Role definition
2. Voice guidelines (copy invariants from manager.txt)
3. Capability boundaries
4. Output contract (structured ResearchResult)

---

## 3. Laya Routing

Add a new Laya route label: `RESEARCHER_DELEGATE`.

**Queries that should route to Researcher:**

| Category | Example Queries |
|---|---|
| Web search | "Search for the latest news on...", "Look up...", "Find information about..." |
| Fact lookup | "What is...", "Who is...", "When did...", "How does X work?" |
| Comparison | "Compare A and B", "What's the difference between..." |
| Research | "Research quantum computing for me", "Give me a summary of..." |
| Current events | "What happened with...", "Latest on..." |

**Queries that must NOT route to Researcher:**
- Time/date questions → Manager fast-path
- Task/reminder/calendar queries → Kooki
- System control queries → System tools fast-path

Add seed queries to `data/training/laya_seeds.jsonl` and re-run the fine-tuning runbook before V1.3 ships.

---

## 4. Web Search Integration

### Provider Options

| Provider | Privacy | Cost | Quality | API |
|---|---|---|---|---|
| **SearXNG (local)** | ✅ Self-hosted | Free | Good | REST |
| **Brave Search** | ✅ Privacy-respecting | Free tier / paid | Very good | REST |
| **Tavily** | ❌ Cloud | Pay-per-use | Excellent (research-tuned) | REST |
| DuckDuckGo (scrape) | ✅ | Free | Limited | No official API |

**Recommendation for V1.3:** Support Brave Search (free tier, privacy-respecting, good quality) as the default. Add SearXNG as the local/privacy-mode alternative. Tavily as optional BYOK upgrade.

### Query Formulation

The Researcher must translate the user's natural language question into an effective search query before calling the search API:

```python
# Bad (verbatim user input):  "what is the latest news about apple"
# Good (search-optimized):    "Apple news 2026" OR "Apple latest announcements October 2026"
```

The LLM generates the search query as a separate step before calling the search tool. This query formulation is itself a tool call: `formulate_search_query(user_question) → search_query`.

### Search Result Processing

For each search result:
1. Extract: title, URL, snippet/excerpt
2. Filter: skip results older than recency threshold (configurable, default 30 days for news queries)
3. Rank: prefer primary sources (official sites, academic papers, major news outlets)
4. Fetch full content for top 3 results (see Section 5)

---

## 5. Document Analysis Pipeline

After getting search results, the Researcher fetches and analyzes the full content of the top sources.

### Ingestion Pipeline

```
URL → HTTP fetch (with timeout 10s)
    → Content type detection (HTML, PDF, plain text)
    → HTML: extract main article content (strip nav, ads, footers)
    → PDF: extract text pages
    → Chunk into 512-token segments
    → Score relevance of each chunk against the research objective
    → Keep top 3-5 most relevant chunks per source
```

### Supported Content Types

| Type | Handler | Notes |
|---|---|---|
| HTML | `readability` or `trafilatura` library | Extract article body, strip boilerplate |
| PDF | `pypdf` or `pdfplumber` | Extract text per page |
| Plain text | Direct use | No processing needed |
| JSON/API | Direct parsing | For structured data responses |

---

## 6. Source Provenance Schema

Every source used in a `ResearchResult` must carry full provenance metadata:

```python
@dataclass
class SourceRecord:
    url: str                     # Full URL
    title: str                   # Page/article title
    excerpt: str                 # The specific text excerpt used as evidence
    source_domain: str           # e.g. "bbc.co.uk", "arxiv.org"
    retrieved_at: str            # ISO8601 UTC timestamp of fetch
    confidence: float            # 0.0–1.0 relevance score against research objective
    is_primary_source: bool      # True if official site, government, academic
```

---

## 7. Research Plan Format

For complex multi-step research objectives, the Researcher generates a plan before executing:

```python
@dataclass
class ResearchPlan:
    objective: str               # The research goal in one sentence
    steps: List[ResearchStep]    # Ordered steps
    estimated_sources: int       # Expected number of sources to consult

@dataclass
class ResearchStep:
    step_id: int
    action: str                  # "web_search" | "fetch_document" | "analyze" | "compare"
    query_or_url: str            # What to search for or fetch
    depends_on: List[int]        # step_ids that must complete first
    completion_criteria: str     # How to know this step is done
```

For simple factual queries, skip plan generation and execute a single search step directly.

---

## 8. Evidence Comparison

When multiple sources provide conflicting information:

1. Identify the conflict explicitly: "Source A says X, Source B says Y"
2. Assess source quality: primary vs. secondary, recency, domain authority
3. Apply conflict resolution rules:
   - Newer date + primary source wins for factual claims
   - If unresolvable, report both perspectives and flag uncertainty
4. Never pick the "more convenient" answer — report the conflict honestly

---

## 9. Uncertainty Reporting

The Researcher must calibrate its confidence and communicate uncertainty:

| Condition | Response Pattern |
|---|---|
| High confidence (≥ 3 consistent sources, primary) | State fact directly |
| Medium confidence (1–2 sources, secondary) | "According to [source]..." |
| Low confidence (single source, outdated) | "I found one reference suggesting..., but I'd recommend verifying this." |
| No sources found | "I couldn't find reliable information on that. The query may be too specific or recent." |
| Conflicting sources | "Sources disagree on this. [Source A] says X, while [Source B] says Y." |

---

## 10. Quality Checks

Before returning a `ResearchResult`:

| Check | Threshold |
|---|---|
| Minimum source count | ≥ 2 sources for factual claims (waive for very niche queries) |
| Recency for news queries | At least one source ≤ 7 days old |
| Recency for general factual queries | At least one source ≤ 1 year old |
| Source diversity | No more than 2 results from the same domain |
| Excerpt relevance score | All included excerpts must score ≥ 0.5 relevance |

---

## 11. `ResearchResult` — Output Contract to Kairo

The structured return value that Kairo receives after delegating a research task:

```python
@dataclass
class ResearchResult:
    objective: str                      # The original research objective
    summary: str                        # 2-4 sentence voice-first spoken summary
    detail: Optional[str]               # Longer written detail (for HUD display, not spoken)
    sources: List[SourceRecord]         # Full provenance of all sources consulted
    confidence: float                   # 0.0–1.0 overall result confidence
    uncertainty_notes: Optional[str]    # Any conflicts or gaps, spoken-safe
    plan_executed: Optional[ResearchPlan] # The research plan if multi-step
    completed_at: str                   # ISO8601 UTC timestamp
```

**Key constraint:** `summary` must be **voice-first** — no markdown, no bullet points, maximum 4 spoken sentences. Kairo speaks this directly to the user.

**Kairo's synthesis:** Kairo receives `ResearchResult`, speaks `summary`, and optionally shows `detail` + `sources` in the HUD panel (not spoken).

---

## 12. Multi-Step Research Plans

For complex objectives (e.g. "compare Python and Rust for web development"), the Researcher:

1. Generates a `ResearchPlan` with 3–5 steps
2. Executes steps in dependency order (parallel where `depends_on` is empty)
3. Synthesizes findings from all steps into a single `ResearchResult`
4. Reports step-level confidence, not just aggregate

**Maximum steps per plan:** 5 (V1.3 limit). More complex research is out of scope for V1.3.

---

## 13. Integration Points

### Kairo Delegation

```python
# In ManagerAgent.run() — when RouteIntent.RESEARCHER_DELEGATE:
researcher = agent_registry.get("researcher")
if researcher:
    ctx.metadata["research_objective"] = user_text
    result: ResearchResult = await researcher.run(
        Message(role=Role.USER, content=user_text),
        context=ctx,
    )
    # Speak result.summary; display result.detail + result.sources in HUD
```

### Laya Route Label

```
RouteIntent.RESEARCHER_DELEGATE = "researcher_delegate"
```

### Capability Declarations (V1.2 registry format)

```python
# Researcher declares on startup:
await capability_registry.declare("researcher", "web_search")
await capability_registry.declare("researcher", "fetch_document")
await capability_registry.declare("researcher", "analyze_document")
await capability_registry.declare("researcher", "formulate_search_query")
```

### MCP Integration (optional)

The Researcher can use MCP servers for specialized search backends (e.g. a Brave Search MCP server). All MCP tool calls pass through `PolicyEngine` — Tier 1 for reads (search, fetch), no confirmation needed.

---

## 14. Privacy Mode Behavior

| Privacy Mode | Behavior |
|---|---|
| `privacy` | Researcher is **disabled** — no outbound web requests. Returns: "Web research requires network access. Switch to balanced or intelligence mode to enable it." |
| `balanced` | Researcher enabled. Uses privacy-respecting providers (Brave Search, SearXNG if configured). |
| `intelligence` | Researcher enabled. May use higher-quality paid providers (Tavily) if configured. |

---

## 15. Prompt File Template

`src/poiesis/agents/researcher/prompts/researcher.txt` must contain:

```
Role:
You are a research specialist. Your domain is information gathering, web search,
document analysis, and structured evidence synthesis. You do not schedule tasks,
manage calendars, or send emails. You do not make decisions on behalf of the user —
you present findings and let Kairo synthesize.

Voice & Execution Guidelines:
[Copy the four invariant rules from manager.txt verbatim]
- Uncertainty: When information is incomplete or conflicting, state this explicitly.
  Never present a guess as a fact.
- Citation discipline: Every factual claim must reference a source you actually retrieved.

Capability Boundaries:
You ONLY handle: web search, document fetching, content analysis, source evaluation,
and evidence synthesis.
You do NOT handle: scheduling, tasks, reminders, email, code execution, file editing,
or system operations.
When asked about excluded domains, respond: "That's Kooki's area — I handle research only."

Output Contract:
Return a ResearchResult with:
- summary: 2–4 spoken sentences, voice-first, no markdown
- sources: every source used, with URL, title, excerpt, and confidence score
- uncertainty_notes: any conflicts or gaps that the user should know about
- confidence: your honest overall confidence in the result (0.0–1.0)
```
