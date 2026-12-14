# Architecture

This document explains how a request moves through the system: the nodes and edges of the
LangGraph graph, how state changes, how the checkpointer makes the pauses work, how tool
calling is wired, and where data flows. File references are relative to the repository root.

## 1. Layers

| Layer | Package | Depends on | Notes |
|---|---|---|---|
| Presentation | `frontend/` | HTTP only | Streamlit pages call the API; no business logic |
| API | `app/api/` | services, graph | FastAPI routes, request validation, error mapping |
| Orchestration | `app/services/run_manager.py`, `runner.py` | graph | Runs the compiled graph (background threads for the API, synchronous for the CLI) |
| Agent | `app/graph/` | agents, tools, analysis, services | `StateGraph`, nodes, routing, checkpointer, dependency container |
| Reasoning | `app/agents/` | analysis, schemas | Rules, LLM reasoner with fallbacks, tool caller, prompts |
| Data access | `app/tools/` | schemas, analysis.geo | Adzuna client, mock source, `search_jobs` tool |
| Domain logic | `app/analysis/`, `app/services/brief_builder.py` | schemas | Pure functions: dedupe, salary, skills, stats, confidence, outlook, facts, validation |
| Models | `app/schemas/` | pydantic | Shared Pydantic models (also the checkpoint allowlist) |

Nodes receive their collaborators through `ScoutDependencies` (`app/graph/dependencies.py`):
settings, reasoner, tool caller, jobs client, the bound `search_jobs` tool, a clock and the
LLM mode label. Tests swap any of these for fakes.

## 2. Nodes

| Node | Reads | Writes | Notes |
|---|---|---|---|
| `intake_request` | `request_text`, `request_fields`, `user_id` | `request`, counters, `data_source`, `llm_mode`, `assumptions` | Rules parse short requests; the LLM parses long ones (>8 words or no location found). Location resolved via `app/analysis/geo.py`. Reads the Store for a saved currency |
| `check_request_clarity` | `request`, `clarification_round` | `clarity`, maybe `request`/`assumptions` | Rules flag generic titles and unclear location scope/country; the LLM's `RoleReview` is consulted only for titles the rules do not know. Out of rounds: applies explicit defaults |
| `clarify_request` | `clarity`, `request` | `request`, `clarifications`, `clarification_round` | `interrupt()`; answers applied by rules first, then the LLM for free text the rules could not use |
| `plan_search` | `request`, `options` | `plan`, retrieval counters | Title variants = requested role + rule family + LLM suggestions (deduplicated by core words, max 4 + 4 fallbacks) |
| `review_search_plan` | `plan` | `plan` or `assumptions` | Optional `interrupt()`; edits validated with `PlanEdit` and re-validated as a `SearchPlan` |
| `fetch_job_postings` | `plan`, `retrieval_messages`, `query_log` | `retrieval_messages`, `tool_round`, `retrieval_done` | Starts each attempt with a fresh conversation containing the plan; stops at `MAX_TOOL_ROUNDS` or when the call budget is spent |
| `execute_job_search` | last AI message, `plan` | `raw_postings`, `query_log`, `retrieval_messages`, `warnings` | Every tool call gets a ToolMessage (result, error or rejection). Rejects unknown tools, other countries, more than 8 calls per turn, calls beyond the run budget, and exact repeats of a search already made in this attempt. A rate limit skips the remaining calls in the turn |
| `deduplicate_postings` | `raw_postings`, `plan`, `request` | `postings`, `dedupe_summary` | Dedupe by id, then re-posts, then relevance; caps the analysed set at `MAX_POSTINGS_ANALYSED` |
| `broaden_search` | `plan`, `search_attempt` | `plan`, counters reset | Retry 1: adjacent titles + double window (≥60 days). Retry 2: widen location one level + window ≥120 days |
| `analyse_batch` | `BatchInput` (Send payload) | `posting_annotations`, `batch_reports` | Skill extraction for one batch |
| `merge_analysis` | `postings`, annotations, `query_log` | `stats` | Reconciles ids, backfills missing annotations, computes demand/compensation/skills/signals |
| `generate_market_brief` | `stats`, `plan`, `validation_errors` | `facts`, `brief_draft`, `brief_source`, `brief_attempts` | LLM draft with feedback from a failed attempt, or the template |
| `validate_output` | `facts`, `brief_draft`, `stats` | `brief`, `markdown` or `validation_errors` | Retry once for LLM drafts, then template; saves preferences to the Store |

## 3. Edges and routing decisions

| From | Condition (function in `app/graph/routing.py`) | To |
|---|---|---|
| `check_request_clarity` | `clarity.needs_clarification` (`route_after_clarity`) | `clarify_request`, else `plan_search` |
| `clarify_request` | always | `check_request_clarity` (answers are re-checked) |
| `plan_search` | `options.require_plan_approval` (`route_after_plan`) | `review_search_plan`, else `fetch_job_postings` |
| `fetch_job_postings` | `retrieval_done` (`route_after_fetch`) | `deduplicate_postings`, else `execute_job_search` |
| `execute_job_search` | always | `fetch_job_postings` |
| `deduplicate_postings` | not `dedupe_summary.enough` and `search_attempt < 2` (`route_after_dedupe`) | `broaden_search` |
| | otherwise, with postings | `Send("analyse_batch", batch)` for each batch |
| | otherwise, no postings | `merge_analysis` |
| `broaden_search` | always | `fetch_job_postings` |
| `analyse_batch` | always (after all parallel tasks finish) | `merge_analysis` |
| `validate_output` | `validation_errors` non-empty (`route_after_validation`) | `generate_market_brief`, else `END` |

Routing functions only read state. The decisions they read are made by nodes and stored in
state (`clarity.needs_clarification`, `dedupe_summary.enough`, `retrieval_done`,
`validation_errors`), so each decision is visible in the checkpoint history.

## 4. State transitions for the two samples

**Clear request ("Data Analyst, Bangalore").** `intake_request` sets `request.location_scope =
"city"`, `country_code = "in"`. `check_request_clarity` finds no questions → `plan_search`
(three title variants, 30 days, target 250) → retrieval loop: round 1 asks for page 1 of each
title, rounds 2-3 for further pages of the main title while below target (`MAX_TOOL_ROUNDS` = 3)
→ `deduplicate_postings`
(`enough = true`) → six `analyse_batch` tasks in one superstep → `merge_analysis` →
`generate_market_brief` → `validate_output` → `END`.

**Ambiguous request ("Engineer, Texas").** `check_request_clarity` returns two questions (role
type; whole state vs city) and `needs_clarification = true` → `clarify_request` hits
`interrupt()`; the run is now `awaiting_input` with `next = ("clarify_request",)`. Resuming with
`Command(resume={"answers": {...}})` re-enters `clarify_request`, which applies the answers
(`role = "Software Engineer"`, `location_confirmed = true`) and loops back to
`check_request_clarity`, now clear → `plan_search` → ... as above.

## 5. Checkpointer and threads

- The graph is compiled with a checkpointer: `InMemorySaver` (the MemorySaver) in tests/CLI
  and `SqliteSaver` for the API (`CHECKPOINT_BACKEND`). Every superstep is checkpointed under
  `config["configurable"]["thread_id"]`.
- The API creates one `thread_id` (UUID hex) per run and stores it in the run table. Resume and
  continue requests must use that id; unknown ids return 404 before LangGraph is touched.
- `RunManager.resume` also checks `graph.get_state(config).interrupts` so a run whose
  checkpoint was lost (memory backend after a restart) gives a clear 409 instead of starting a
  new execution by accident.
- `RunManager.continue_run` re-invokes the graph with `None` input on a failed or interrupted
  thread, which LangGraph resumes from the last successful superstep.
- The serializer uses an explicit allowlist of the project's Pydantic models, and the test
  suite runs with `LANGGRAPH_STRICT_MSGPACK=true` so an unlisted type would fail the tests.
- The long-term `Store` (`InMemoryStore` or `SqliteStore`) is separate from thread state:
  namespace `("preferences", user_id)`, key `defaults`, value `{"currency": "INR"}`.

## 6. Tool calling

```mermaid
sequenceDiagram
    participant F as fetch_job_postings
    participant M as Chat model (search_jobs bound)
    participant E as execute_job_search
    participant T as search_jobs tool
    participant A as Adzuna API / mock
    F->>M: system rules + plan (title variants, location, window, target)
    M-->>F: AIMessage(tool_calls=[search_jobs(title, page=1), ...])
    F->>E: retrieval_done = false
    loop each tool call
        E->>E: validate (tool name, country = plan, budget, ≤ 8 per turn)
        E->>T: invoke(tool_call)
        T->>A: GET /{country}/search/{page}
        A-->>T: JSON
        T-->>E: ToolMessage(summary) + artifact(SearchResult)
    end
    E->>F: postings to state; summaries + progress note to the conversation
    F->>M: conversation so far
    M-->>F: more calls, or a final message with no tool calls (retrieval_done = true)
```

- The tool uses `response_format="content_and_artifact"`: the model only sees a summary
  string, while the normalised postings go into `raw_postings`. This keeps hundreds of
  postings out of the prompt.
- `DeterministicToolCaller` produces the same `AIMessage(tool_calls=...)` structure from fixed
  rules (page 1 of every title, then up to two more pages per title per round while below
  target). It is used offline and as the fallback if the model call fails, so execution is
  identical in both modes. Once an attempt has fallen back, it stays deterministic: Gemini 3
  validates thought signatures on function calls in the current turn, and rule-made calls have
  none.
- The model's `AIMessage` objects are stored unchanged in `retrieval_messages` (and in the
  checkpoint), so provider metadata such as Gemini 3 thought signatures is sent back on the
  next turn as the API requires.

## 7. LLM resilience

- `invoke_structured` (`app/agents/llm.py`) calls `with_structured_output(schema,
  include_raw=True)`; for Gemini this uses native JSON-schema output. Invalid output is retried
  once with the validation error appended; then `LLMOutputError` is raised and the caller
  uses its rule-based fallback.
- `LLMCircuitBreaker` is shared by the reasoner and the tool caller. Provider errors are
  classified by `describe_provider_error`: network/proxy failures are retryable; a rejected
  key, unknown model or exhausted quota opens the breaker immediately; three consecutive
  retryable failures also open it. While open (5 minutes by default), calls fail fast and the
  run continues on the deterministic path with a warning that names the cause.

## 8. Data flow, evidence and where numbers come from

```
Adzuna JSON ─► normalize_adzuna_job ─► JobPosting (raw_postings, with duplicates)
           ─► deduplicate (id ► repost fingerprint ► relevance) ─► postings
           ─► batches ─► extract skills (LLM ∪ lexicon, grounded) ─► posting_annotations
           ─► build_market_stats (demand, compensation, skills, outlook signals)
           ─► build_facts (formatted once) ─► LLM/template draft citing fact ids
           ─► validate_draft (ids, numbers ⊆ facts, coverage, 2-3 sentences)
           ─► assemble_brief (counts + confidence from facts) ─► MarketBrief + Markdown
```

Because the LLM never produces a figure that is not already in a fact, and the validator
checks every number in its prose against the facts, each number in the final brief can be
traced to the statistics and from there to the posting list in `brief.sources`. Each insight
carries that trail explicitly: `fact_id`, `basis` (calculation reference), `supporting_postings`
and `example_posting_ids`.

**Evidence status.** `build_run_notes` sets `run_notes.evidence_status` from the data source
and the query log: `mock_demonstration_data` for the mock source; otherwise `live_postings`
if any live postings were analysed, `jobs_api_failed` if every executed call errored, and
`no_postings_found` if calls succeeded but nothing relevant came back. The Markdown banner and
the Streamlit header follow this field.

## 9. Failure handling summary

| Failure | Behaviour |
|---|---|
| Ambiguous or vague answers | Second round; then defaults recorded as assumptions |
| No usable location after two rounds | `DEFAULT_COUNTRY_CODE` (or the country of a stated currency), recorded |
| Adzuna timeout / 5xx / 429 | Retried with backoff; then a ToolMessage error, a warning, and the run continues |
| Adzuna 401/403 | Not retried; clear message about credentials |
| Malformed results | Skipped and counted; malformed payloads raise and are reported per call |
| Too few postings | Broaden up to twice; then continue and disclose the limited sample |
| No postings | Brief with a single low-confidence insight explaining why |
| LLM error / invalid structured output | One retry with feedback, then the rule-based fallback; warning in run notes |
| Brief with invented numbers or bad structure | Sent back once with the errors, then template |
| Crash mid-run | Run marked `interrupted` on restart; `POST /runs/{id}/continue` resumes from the checkpoint |
| Missing env vars for an explicit mode | Startup fails with the variable name (`ConfigurationError`) |
| Invalid LLM key / unknown model / no quota | Circuit breaker opens after the first such error; deterministic path for the rest of the run; warning names the cause |
| Network or proxy blocks the LLM | Classified as unreachable (not as a key problem); breaker opens after 3 failures |
| Model repeats a search | Rejected in `execute_job_search` without an API call |
| Empty or failed live search | `evidence_status` = `no_postings_found` / `jobs_api_failed`, with a banner |
