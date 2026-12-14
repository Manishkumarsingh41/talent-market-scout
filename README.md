# Talent Market Scout

Talent Market Scout helps hiring teams research a role in a specific location. It searches
job listings and produces a brief covering demand, advertised pay, commonly requested skills,
and hiring outlook. Figures are calculated from the postings included in the report, and each
insight shows its evidence count and confidence level.

> **Verification status (14 December 2026).** `python main.py check` verified Adzuna,
> Gemini structured output and Gemini tool calling. The two examples in `samples/live/`
> use real Adzuna postings; Gemini quota was exhausted during parts of those runs, so the
> affected analysis and brief-writing steps used the documented rule-based/template fallbacks.
> The existing `samples/sample_*` folders remain **MOCK DEMONSTRATION DATA**. The full suite
> passed (163 tests) on Python 3.11, and Ruff passed.

---

## 1. Project overview

| | |
|---|---|
| Input | A free-text hiring request (role, location, optional seniority, work mode, currency) |
| Output | A `MarketBrief` as JSON (Pydantic) and Markdown: summary, insights, recommendations, hiring outlook, run notes, source postings |
| Agent | LangGraph `StateGraph` with typed state, two `interrupt()` pauses, a `MemorySaver`/SQLite checkpointer, conditional routing, `Send`-based parallel batch analysis |
| Data | Adzuna Jobs API through a LangChain `@tool` bound to the model; a labelled mock source when no key is set |
| LLM | Gemini by default (`langchain-google-genai`), any `init_chat_model` provider, or a deterministic offline reasoner |
| Interfaces | FastAPI backend, Streamlit dashboard, CLI |

## 2. Problem statement

Joveo customer success managers need to explain how competitive a role is in a market, what
pay employers advertise, and which skills appear in job listings. Gathering that information
manually takes time, and conclusions can be hard to trace to individual ads. Talent Market
Scout automates the initial research and asks for clarification when a request leaves important
details open, such as what kind of engineer is needed or whether "Texas" means a city or the
whole state.

## 3. Features

- **Clarifying pause** with 1-3 targeted questions when the role or location is ambiguous;
  clear requests skip it. Vague answers ("not sure") get a second round, after which the agent
  proceeds and records exactly what it assumed.
- **Optional plan-review pause**: approve or edit title variants, location, window and target
  before any API call.
- **Tool calling**: the model receives the plan and decides which `search_jobs` calls (titles,
  pages) to make; calls are validated (country must match the plan, per-run call budget,
  max calls per turn) before they run.
- **Retry loop**: if fewer than `MIN_RELEVANT_POSTINGS` relevant postings are found, the plan
  is broadened (adjacent titles and a longer window, then a wider location) at most twice;
  the brief then says the sample is limited.
- **Adzuna client**: timeouts, bounded retries with `Retry-After` support for HTTP 429,
  5xx handling, malformed-result skipping, credential redaction in every error and log.
- **Deduplication and relevance filtering**: same source id, then re-posts (same title,
  employer, location and ad text), then titles that do not match the searched role or that
  conflict with a requested seniority.
- **Batch analysis** for large samples: postings are split into batches (`BATCH_SIZE`, default
  50) and analysed in parallel with LangGraph's `Send` API; results are keyed by posting id,
  so merging cannot double count, and the merge step checks every posting was annotated.
- **Compensation normalisation** to one currency and an annual period (hourly/daily/weekly/
  monthly handled; estimated salaries excluded; outliers reported).
- **Skill extraction** counted once per posting with spelling variants merged
  (`Postgres` → `PostgreSQL`); LLM-extracted skills that the posting text does not mention are
  dropped.
- **Structured, validated brief**: the LLM writes prose around pre-computed facts and must cite
  them by id; a validator rejects invented numbers, unknown fact ids, missing dimensions and
  overlong summaries, asks the model once to fix them, and otherwise falls back to a
  deterministic template.
- **Evidence status on every brief**: `live_postings`, `mock_demonstration_data`,
  `no_postings_found` or `jobs_api_failed`, with a matching banner, so mock data or an empty or
  failed search is never presented as market evidence.
- **Traceable insights**: each insight carries its supporting-posting count, a confidence tag,
  the fact it cites, a calculation reference (`basis`) and example posting ids; recommendations
  show the counts behind the suggested title and skills.
- **LLM resilience**: one retry on malformed structured output, rule-based fallbacks, and a
  circuit breaker that stops calling the model after a bad key, missing model or repeated
  outage (the run finishes quickly on the offline path and says why).
- **Live verification command**: `python main.py check` makes one real call to Adzuna, one
  Gemini structured-output call and one Gemini tool-calling call, and reports
  VERIFIED / FAILED / SKIPPED.
- **User preferences**: a LangGraph `Store` remembers a user's stated currency
  across runs.
- **Run history** in SQLite; paused runs survive an API restart (SQLite checkpointer), and runs
  interrupted by a crash can be continued from their last checkpoint.

## 4. Architecture

A modular monolith. Business logic is plain Python with no web or UI imports; LangGraph owns
control flow; FastAPI and Streamlit are thin layers on top.

```
Streamlit UI ──HTTP──► FastAPI (app/api) ──► RunManager (background threads, SQLite run table)
                                                   │
                                                   ▼
                                  LangGraph StateGraph (app/graph)
                     ┌────────────────────┼───────────────────────┐
              app/agents             app/tools                 app/analysis + app/services
   rules + LLM reasoner,      Adzuna client, mock source,   dedupe, salary, skills, stats,
   prompts, tool caller       `search_jobs` @tool           confidence, outlook, brief, Markdown
                     └──── checkpointer (MemorySaver / SqliteSaver) + Store (preferences)
```

Design choices worth calling out:

- **Rules first, LLM where it adds something.** The clarity gate for the two cases the brief
  names (generic title, unclear location scope/country) is deterministic, so "Data Analyst,
  Bangalore" can never be held up by an over-cautious model. The LLM parses long free-text
  requests, interprets free-text answers, flags unfamiliar vague titles, suggests title
  variants, chooses tool calls, extracts skills and writes the brief.
- **Numbers never come from the LLM.** Counts, medians, percentiles and shares are computed in
  `app/analysis`. The LLM only sees formatted facts and must reference them by id;
  `supporting_postings` and confidence are attached from the fact table afterwards.
- **Every LLM call has a fallback.** `invoke_structured` retries once with the validation error
  fed back, then raises; each caller falls back to its rule-based equivalent and records a
  warning in the run notes. A shared circuit breaker opens immediately on a rejected key,
  unknown model or exhausted quota (and after 3 consecutive provider errors otherwise), so a
  broken LLM setup costs one failed call, not dozens. The run always finishes.

Details: [docs/architecture.md](docs/architecture.md).

## 5. LangGraph workflow

```mermaid
graph TD
    START([start]) --> intake_request
    intake_request --> check_request_clarity
    check_request_clarity -. needs clarification .-> clarify_request
    clarify_request -- "interrupt() / Command(resume)" --> check_request_clarity
    check_request_clarity -. clear, or rounds used up .-> plan_search
    plan_search -. require_plan_approval .-> review_search_plan
    plan_search -. otherwise .-> fetch_job_postings
    review_search_plan -- "interrupt() / Command(resume)" --> fetch_job_postings
    fetch_job_postings -. model made tool calls .-> execute_job_search
    execute_job_search --> fetch_job_postings
    fetch_job_postings -. model stopped / budget used .-> deduplicate_postings
    deduplicate_postings -. too few and retries left .-> broaden_search
    broaden_search --> fetch_job_postings
    deduplicate_postings -. "Send() x N batches" .-> analyse_batch
    deduplicate_postings -. no postings .-> merge_analysis
    analyse_batch --> merge_analysis
    merge_analysis --> generate_market_brief
    generate_market_brief --> validate_output
    validate_output -. invalid LLM draft, attempt left .-> generate_market_brief
    validate_output -. valid or template fallback .-> END([end])
```

The exact compiled graph (from `python main.py graph`) is in [docs/graph.mmd](docs/graph.mmd).

| Node | What it does |
|---|---|
| `intake_request` | Parses free text (rules, LLM for long requests), resolves the location to an Adzuna country, applies a remembered currency |
| `check_request_clarity` | Builds 0-3 questions; sets `clarity.needs_clarification` (decision 1) |
| `clarify_request` | `interrupt()` with the questions; on resume, applies the answers to the request |
| `plan_search` | Title variants (rules + LLM), location, window, target |
| `review_search_plan` | Optional second `interrupt()`: approve or edit the plan |
| `fetch_job_postings` | Asks the tool caller (model with `search_jobs` bound) for the next calls |
| `execute_job_search` | Validates and runs the calls; logs one `QueryRecord` per call |
| `deduplicate_postings` | Dedupe + relevance filter; sets `dedupe_summary.enough` (decision 2) |
| `broaden_search` | Applies the next broadening step (max 2) |
| `analyse_batch` | One per batch, in parallel via `Send`: skill extraction |
| `merge_analysis` | Reconciles batch results with posting ids; computes all statistics |
| `generate_market_brief` | Builds facts and the outlook; LLM (or template) drafts the brief |
| `validate_output` | Checks the draft against the facts; retry once, else template; saves preferences |

## 6. State schema

`ScoutState` (`app/graph/state.py`) is a `TypedDict`. Fields marked *(reducer)* accumulate
across nodes; the rest are overwritten by the node that returns them.

| Field | Type | Purpose |
|---|---|---|
| `request_text`, `request_fields` | `str`, `dict` | Raw input from the user/API |
| `user_id` | `str` | Namespace for remembered preferences in the Store |
| `options` | `RunOptions` | Plan approval switch, target size, window |
| `request` | `HiringRequest` | Parsed request; updated by clarification |
| `clarity` | `ClarityAssessment` | `needs_clarification`, issues, questions (≤3) |
| `clarification_round` | `int` | Pauses taken (max `MAX_CLARIFICATION_ROUNDS`) |
| `clarifications` *(reducer)* | `list[ClarificationExchange]` | Every question, answer and whether it resolved |
| `assumptions`, `warnings` *(reducer)* | `list[str]` | What was assumed for the user; degraded paths |
| `plan` | `SearchPlan` | Current plan; replaced when broadened |
| `search_attempt` | `int` | 0 = first fetch, 1-2 = broadening retries |
| `tool_round`, `retrieval_done` | `int`, `bool` | Bounds the model/tool loop within an attempt |
| `retrieval_messages` | `list[AnyMessage]` | The tool-calling conversation for the current attempt |
| `raw_postings`, `query_log` *(reducer)* | `list[JobPosting]`, `list[QueryRecord]` | Everything fetched (with duplicates); one record per API call |
| `postings`, `dedupe_summary` | `list[JobPosting]`, `DedupeSummary` | Unique relevant postings; counts driving decision 2 |
| `posting_annotations` *(reducer: dict merge)* | `dict[str, PostingAnnotation]` | Skills per posting id from the batches |
| `batch_reports` *(reducer)* | `list[BatchReport]` | Per-batch method and fallbacks |
| `stats` | `MarketStats` | All computed numbers |
| `facts`, `brief_draft`, `brief_source`, `brief_attempts`, `validation_errors` | | Brief generation and its validation loop |
| `brief`, `markdown` | `MarketBrief`, `str` | Final output |
| `data_source`, `llm_mode` | `str` | Shown in run notes so mock/offline runs are never mistaken for live ones |

Checkpoints are serialised with an explicit allowlist of the project's Pydantic models
(`app/graph/checkpoint.py`), so state can only be deserialised into known types.

## 7. Human-in-the-loop implementation

- `clarify_request` calls `interrupt(payload)`. The graph stops, the checkpointer saves the
  state under the run's `thread_id`, and the API marks the run `awaiting_input`.
- Payload:
  `{"type": "clarification", "round": 1, "max_rounds": 2, "issues": [...], "questions": [{"id": "role", "field": "role", "question": "...", "options": ["Software Engineer", ...]}]}`
- The user's answers are sent back with `Command(resume={"answers": {"role": "...", "location": "..."}})`
  on the **same** `thread_id`. LangGraph re-runs `clarify_request` from the top, `interrupt()`
  returns the answers, and they are merged into `request` and logged in `clarifications`.
  Everything before `interrupt()` is deterministic, so the re-run is safe.
- The edge goes back to `check_request_clarity`, so answers are re-checked. A still-ambiguous
  request gets one more round; after `MAX_CLARIFICATION_ROUNDS` the agent proceeds and records
  the assumption (e.g. "searched all of Texas because no city was chosen").
- `review_search_plan` works the same way with
  `{"action": "approve"}` or `{"action": "edit", "plan": {"title_variants": [...], "max_days_old": 14}}`.
- Wrong or stale thread ids: the API returns 404 for an unknown id, 409 when the run is not
  paused, 422 when the resume body does not match the pause type. With the SQLite
  checkpointer a paused run can be resumed after an API restart.

## 8. Jobs API integration

- Endpoint: `GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` with `app_id`,
  `app_key`, `results_per_page=50`, `max_days_old`, `sort_by=date`, `title_only` (precise) or
  `what` (broad) and `where`.
- `app/tools/adzuna_client.py`: validated `JobQuery`; 15 s timeout; up to 3 retries for
  timeouts, network errors, 429 (honouring `Retry-After`, capped at 10 s) and 5xx; no retry on
  401/403/4xx; Adzuna error bodies (`{"exception": "AUTH_FAIL", ...}`) are surfaced in the
  message; non-JSON or shape errors raise `JobsAPIResponseError`; individual malformed results
  are skipped and counted. Every call is logged at INFO (title, location, page, result count,
  latency) with credentials scrubbed.
- Tool-call guards in `execute_job_search`: the tool name and country must match the plan, at
  most 8 calls per turn and `MAX_API_CALLS_PER_RUN` per run, and an exact repeat of a search
  already made in the same attempt is rejected without spending an API call.
- Normalisation: HTML highlighting stripped, ISO dates parsed, salary kept as advertised with
  Adzuna's `salary_is_predicted` flag, source URL and id preserved (`posting_id = "adzuna:<id>"`).
- `app/tools/job_search_tool.py`: the client wrapped as `@tool("search_jobs",
  response_format="content_and_artifact")`. The model sees a one-line summary per call
  ("page 1: 50 postings; 1,240 matching ads; more pages available"); the postings travel as
  the tool artifact and go into state, not into the prompt.
- **Mock mode** (`app/tools/mock_jobs.py`): used automatically when no Adzuna key is set. It
  emits Adzuna-shaped payloads that go through the same normaliser, uses fictional employers
  and `https://example.invalid/...` URLs, and every brief built from it carries a
  MOCK DEMONSTRATION DATA banner, `is_demo_data: true` and
  `evidence_status: "mock_demonstration_data"`.
- **Live vs mock vs empty vs failed.** `run_notes.evidence_status` is `live_postings` when live
  postings were analysed (partial API failures are listed in `api_errors` and warnings),
  `no_postings_found` when the API answered but nothing relevant came back, and
  `jobs_api_failed` when every call failed.

## 9. Market analysis methodology

**Relevance.** A posting counts if its title contains every core word of at least one searched
title variant (seniority words ignored, simple synonyms such as `dev → developer`). If the
request names a seniority, titles two or more levels away are excluded.

**Demand.** Relevant postings after dedupe; postings in the last 7/30 days and median age;
distinct employers and the top 8; most common titles. Adzuna's reported total for the main
title is shown separately as "matching ads" because it is not deduplicated.

**Compensation.**
1. Only employer-published pay is used; Adzuna estimates are excluded and counted.
2. Period: explicit wording near the amount ("per hour", "p.a.", "LPA", "per month") wins;
   otherwise it is inferred from the amount with per-currency thresholds (e.g. INR < 1,500 →
   hourly, < 1,00,000 → monthly). Inferred periods are counted in the run notes.
3. Annualised: hourly × 2,080, daily × 260, weekly × 52, monthly × 12.
4. Each posting contributes the midpoint of its range; median and P25-P75 are computed over
   midpoints, min/max over range ends. With ≥10 salaries, values beyond 3 × IQR are excluded.
5. Figures stay in the market currency (INR for India, USD for the US, ...). If the user asks
   for another currency it is converted only when `FX_RATES` has that pair; otherwise the
   brief says it was not converted.

**Skills.** The LLM extracts skills per posting; each is canonicalised against a ~110-entry
lexicon (merging `Postgres`/`postgresql`/`PostgreSQL`), dropped if the posting text does not
mention it, and unioned with deterministic lexicon matches. Skills are counted once per
posting and ranked by posting count. Offline, the lexicon alone is used.

**Confidence tags** (`app/analysis/confidence.py`):

| Claim type | High | Medium | Low |
|---|---|---|---|
| Volume (postings behind a demand claim) | ≥ 50 | 15-49 | < 15 |
| Share (skill/title) | ≥ 25 supporting of ≥ 50 analysed | ≥ 8 supporting | otherwise |
| Salary | ≥ 30 published salaries and (P75-P25)/median ≤ 0.8 | ≥ 10 | < 10 |

A sample below `MIN_RELEVANT_POSTINGS` never produces a High tag.

**Evidence on every insight.** Each insight in the JSON brief has `supporting_postings`,
`confidence`, `fact_id` (the computed fact it cites), `basis` (how the figure was calculated,
e.g. "Median and 25th/75th percentiles of annualised pay midpoints over postings with
employer-published pay...") and `example_posting_ids`, which resolve to URLs in `sources`.
Recommendations include `title_basis` ("Advertised as 'Data Analyst' in 101 of 265 relevant
postings") and `top_skills_detail` with posting counts.

**Hiring outlook** (`app/analysis/outlook.py`), demand-side only:

| Rule | Label |
|---|---|
| No postings because the API failed | Competitive (neutral placeholder, Low confidence) |
| No postings, or fewer than the minimum after broadening | Hard to fill (niche/thin market) |
| ≥ 1,000 matching ads*, ≥ 60 employers and ≥ 40% posted in the last 7 days | Hard to fill (demand outpacing supply) |
| ≥ 150 matching ads* or ≥ 25 employers | Competitive |
| Otherwise | Favourable |

\* "Matching ads" is the larger of Adzuna's reported total for the main title and the
deduplicated relevant count.

The label is computed in code so the same evidence always gives the same answer; the LLM
only rewrites the one-line reason. The rule used is written to the run notes.

**Batch processing.** Postings are split into batches of `BATCH_SIZE` and fanned out with
`Send("analyse_batch", {...})`; LangGraph runs them in parallel (bounded by
`LLM_MAX_CONCURRENCY`). Only skill extraction needs the model; all statistics are computed once
over the full deduplicated set in `merge_analysis`, after checking that every posting id has
exactly one annotation (missing ones are backfilled with the lexicon and reported).

## 10. Technology stack

Python 3.11+, LangGraph 1.3 (StateGraph, `interrupt`, `Command`, `Send`, checkpointers,
Store), LangChain 1.x (`@tool`, `init_chat_model`, structured output), `langchain-google-genai`
(Gemini), Pydantic v2 / pydantic-settings, httpx, FastAPI + Uvicorn, Streamlit + Altair,
SQLite (run history, checkpoints, preferences), pytest, ruff, Docker.

## 11. Repository structure

```
talent-market-scout/
├── app/
│   ├── agents/      # request rules, planning, LLM reasoner + fallbacks, tool caller, prompts
│   ├── analysis/    # geo, dedupe, salary, skills, stats, confidence, outlook, batching
│   ├── api/         # FastAPI app factory, routes, request/response models
│   ├── core/        # settings, errors, logging with secret redaction
│   ├── database/    # SQLite run history
│   ├── graph/       # state, nodes/, routing, builder, checkpointer, dependencies
│   ├── schemas/     # Pydantic models (request, search, postings, analysis, brief)
│   ├── services/    # brief builder + validator, Markdown, run manager, runner, live checks
│   ├── tools/       # Adzuna client, mock source, search_jobs @tool
│   └── cli.py
├── frontend/        # Streamlit: Home.py, pages/, components/
├── tests/           # unit/, integration/, fixtures/
├── samples/         # two sample runs (see samples/README.md)
├── docs/            # architecture.md, technical_writeup.md, demo_walkthrough.md, graph.mmd
├── scripts/         # run_samples.py and container startup helpers
├── .streamlit/config.toml   # no usage telemetry; binds to localhost
├── .env.example  .gitignore  .dockerignore  Dockerfile  docker-compose.yml
├── requirements.txt  requirements-dev.txt  pyproject.toml
└── main.py
```

## 12. Installation

```bash
git clone <your-repo-url> talent-market-scout && cd talent-market-scout
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt                     # or requirements.txt without test tools
cp .env.example .env                                    # then add keys (optional)
```

## 13. Environment configuration

Application settings can be supplied as environment variables or in `.env`; see
`.env.example` for local settings. Render-only sign-in variables are listed below.

| Variable | Default | Meaning |
|---|---|---|
| `GOOGLE_API_KEY` | - | Gemini key. Without it, `LLM_PROVIDER=auto` uses the offline reasoner |
| `LLM_PROVIDER` / `LLM_MODEL` | `auto` / `gemini-3.6-flash` | `google_genai`, `openai`, `anthropic` or `offline` |
| `LLM_TEMPERATURE` / `LLM_THINKING_LEVEL` | `1.0` / `low` | Google recommends 1.0 for Gemini 3; thinking level applies to Gemini 3 models |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | - | Free key from developer.adzuna.com. Without them, `JOBS_MODE=auto` uses mock data |
| `JOBS_MODE` | `auto` | Force `live` (fails fast without keys) or `mock` |
| `MIN_RELEVANT_POSTINGS` | 30 | Below this, the search is broadened |
| `TARGET_POSTINGS` | 250 | How many postings retrieval aims for |
| `MAX_API_CALLS_PER_RUN` | 30 | Hard cap on Adzuna calls per run |
| `REQUIRE_API_AUTH` / `API_ACCESS_TOKEN` | `false` / - | Protect API routes with a bearer token when enabled |
| `MAX_RUNS_PER_HOUR` | 12 | Maximum number of new runs per API process in one hour |
| `BATCH_SIZE` | 50 | Postings per analysis batch |
| `FX_RATES` | - | e.g. `{"INR_USD": 0.012}` for requested-currency conversion |
| `CHECKPOINT_BACKEND` | `sqlite` | `memory` for MemorySaver |
| `DATA_DIR` | `data` | Where SQLite files live |

Secrets are `SecretStr` values; they are never logged, returned by `/health`, or included in
error messages (Adzuna credentials are scrubbed from URLs). Empty values in `.env` fall back to
the defaults.

## 14. API configuration and live verification

**Adzuna.** Register at <https://developer.adzuna.com/>, create an application, and copy its
*Application ID* and *Application Key* into `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. The free tier
has daily/minute call limits; `MAX_API_CALLS_PER_RUN` (default 30) caps one run, and 429
responses are retried with backoff and then reported, not hidden.

**Gemini.** Create a key at <https://aistudio.google.com/apikey> and set `GOOGLE_API_KEY`. The
default model is `gemini-3.6-flash`: Google's model page (checked October 2026) lists
`gemini-2.5-flash` as legacy and access-limited for new projects. If your key cannot use the
default, set `LLM_MODEL` to a model your key lists (for example `gemini-3.5-flash-lite`). Other
providers work through `init_chat_model` (`LLM_PROVIDER=openai|anthropic` plus the matching
LangChain package and key).

**Verify before trusting a live run:**

```bash
python main.py check
```

It makes one real Adzuna search (Data Analyst, Bangalore, 5 results), one Gemini
structured-output call and one Gemini tool-calling call, and prints `VERIFIED`, `FAILED`
(with the reason: rejected key, unknown model, quota, network/proxy...) or `SKIPPED` (no key)
for each. The exit code is non-zero if anything failed. Then regenerate the samples from live
data with `python scripts/run_samples.py`; the files will say `LIVE Adzuna postings`.

## 15. How to run the application

```bash
# Backend (http://localhost:8000, OpenAPI docs at /docs)
python main.py api

# Frontend (http://localhost:8501), in a second terminal
python main.py ui

# Check live Adzuna / Gemini access (real calls)
python main.py check

# Terminal only - asks clarifying questions interactively
python main.py run "Engineer, Texas"
python main.py run "Data Analyst, Bangalore" --review-plan --out out/
python main.py run "Engineer, Texas" --answers '{"answers": {"role": "Civil Engineer", "location": "Houston"}}'

# Docker (API + UI)
docker compose up --build
```

## Render deployment

The repository includes a Render Blueprint in `render.yaml`. It creates a private API
service with a persistent SQLite disk and a public Streamlit service. The UI requires Google
sign-in, the API accepts requests only from the UI's bearer token, and the API limits new runs
to six per hour with at most eight Adzuna calls per run. These are shared limits for the
single API instance, not per-user quotas. Approved users share run history.

1. In Render, create a Blueprint from this GitHub repository and deploy the `main` branch.
   The API service uses a paid plan so its disk and private-network endpoint persist; the UI
   uses the free web-service plan, which may sleep when idle. The startup scripts prepare
   runtime files and drop to the unprivileged `scout` user before serving.
2. Before signing in, configure Google's OAuth consent screen and create a web client. In
   testing mode, add each approved account as a Google test user. Add the UI's Render URL plus
   `/oauth2callback` as an authorized redirect URI. The client ID and secret are separate
   from `GOOGLE_API_KEY`.
3. Enter the prompted values in Render's Environment settings: Adzuna application ID/key,
   Gemini API key, Google OAuth client ID/secret, and the comma-separated
   `UI_ALLOWED_EMAILS` allowlist. Add only the email addresses you want to grant access.
   Render generates the API token and Streamlit cookie secret. Never put these values in
   GitHub or this chat.
4. If Render assigns a different URL than the one registered with Google, update the OAuth
   redirect URI to `https://<ui-service>.onrender.com/oauth2callback`. The app uses
   `RENDER_EXTERNAL_URL` by default; for a custom domain, set `STREAMLIT_REDIRECT_URI` to
   that domain's HTTPS callback URL in the UI service settings.
5. Test the UI sign-in, a mock-free live search, clarification/resume, plan approval, and
   report downloads. Confirm the brief says `live_postings`; a successful deployment alone
   does not verify Adzuna or Gemini.

Share only the Streamlit UI URL. The API runs as a private service. Every approved account can
see the shared run history, so use this setup for a controlled assessment demo, not sensitive
client data.

API walkthrough:

```bash
curl -X POST localhost:8000/runs -H 'content-type: application/json' \
     -d '{"request_text": "Engineer, Texas"}'                 # -> {"thread_id": "...", "status": "running"}
curl localhost:8000/runs/<thread_id>                          # status "awaiting_input" + questions
curl -X POST localhost:8000/runs/<thread_id>/resume -H 'content-type: application/json' \
     -d '{"answers": {"role": "Software Engineer", "location": "All of Texas"}}'
curl localhost:8000/runs/<thread_id>/report.md                # once status is "completed"
```

## 16. How to execute tests

```bash
python -m pytest     # 163 passed in the last local run (Python 3.11; offline tests)
python -m ruff check .
```

- `tests/unit` - config, schemas, request parsing and clarity rules, planning and broadening,
  Adzuna client (retries, 429, timeouts, malformed payloads, redaction), dedupe, salary
  normalisation, skills, confidence and outlook rules, batching, brief validation.
- `tests/integration` - full graph runs: clear request with >200 postings in parallel batches;
  pause/resume; vague answers; malformed resume values; restart with the SQLite checkpointer;
  plan review; retry limit with disclosure; rate limits and partial API failures; remembered
  preferences; the LLM paths via a scripted tool-calling chat model (tool selection, invalid
  structured output, provider errors, out-of-plan tool calls, hallucinated numbers corrected on
  retry); the live Adzuna adapter over mocked HTTP; and the FastAPI endpoints.
- Added in the final audit: niche role in a small location (mock source, two broadenings),
  empty results (`no_postings_found`), total API failure (`jobs_api_failed`), two pauses in
  one run with every earlier state field preserved, 230 postings through the LLM path in five
  parallel batches, duplicate tool calls rejected, an invalid LLM key detected once by the
  circuit breaker, provider-error classification, Adzuna error payloads and log redaction,
  concurrent API runs, plan edits that report only changed fields, and the live-check command
  (with fakes).

## 17. Sample outputs

| Sample | Request | Pause | Files |
|---|---|---|---|
| A (MOCK) | `Data Analyst, Bangalore` | none (clear request) | [samples/sample_a_data_analyst_bangalore](samples/sample_a_data_analyst_bangalore) |
| B (MOCK) | `Engineer, Texas` | 2 questions (role type, state vs city) | [samples/sample_b_engineer_texas](samples/sample_b_engineer_texas) |
| A (LIVE Adzuna) | `Data Analyst, Bangalore` | none (clear request) | [samples/live/sample_a_data_analyst_bangalore](samples/live/sample_a_data_analyst_bangalore) |
| B (LIVE Adzuna) | `Engineer, Texas` | 2 questions (role type, state vs city) | [samples/live/sample_b_engineer_texas](samples/live/sample_b_engineer_texas) |

Each folder has `request.json` (input, answers, data source and mode), `transcript.md`
(questions asked and answers, execution trace), `brief.json` and `brief.md` (the brief with
run notes and source postings), `postings_evidence.csv` (every analysed posting with its
extracted skills and annualised pay) and `run_log.json` (plan, every API call, dedupe counts,
batch reports). The root-level examples are **MOCK DEMONSTRATION DATA**: their counts,
employers and salaries are synthetic and not market evidence. The live examples were generated
on 14 December 2026 from Adzuna postings. Their reports identify the live source, posting and
deduplication counts, and evidence status. During these runs Gemini quota was exhausted; the
reports record which title, tool-selection, skill-extraction and brief-writing steps used
rule-based or template fallbacks. Run `python scripts/run_samples.py` to create a fresh pair in
`samples/live/`; existing mock folders are preserved.

## 18. Known limitations

- **Provider availability and quotas can change.** Adzuna and the three Gemini checks passed
  on 14 December 2026, but later Gemini calls in the sample runs hit the provider quota.
  Reports explicitly identify fallback methods; a successful check does not guarantee future
  quota or model availability.
- **Model availability changes.** Gemini model names are retired over time; the default was
  chosen from Google's model page in October 2026. Override with `LLM_MODEL` if needed.
- **The outlook is a demand-side proxy.** Job ads say nothing about candidate supply, and the
  thresholds are reasoned defaults, not calibrated against time-to-fill data.
- **Adzuna's total is not deduplicated** and can include loose matches; it is reported as
  "matching ads", separate from the deduplicated relevant count.
- **Pay period inference can be wrong** when an ad states no period: for example an INR monthly
  salary above ₹1,00,000 is read as annual. Explicit wording overrides inference, and the number
  of inferred periods is reported.
- **Relevance is title based.** Unusual titles that do not contain the searched words are
  missed; there is no semantic matching.
- **Skill extraction** is English-only and the grounding check can drop correct skills the
  model paraphrased.
- **The gazetteer is small.** Unrecognised cities trigger a country question rather than a
  guess. Adzuna has no remote/hybrid filter, so work mode is recorded but not filtered.
- **Mock data is synthetic.** It uses a small set of fictional employers, so employer
  concentration in the samples is artificial.
- **Single-process service** with background threads and no authentication; suitable for a
  demo or internal tool, not multi-tenant use. Docker files are included but the image could
  not be built in the build environment (Docker Hub blocked); only `docker compose config`
  was validated. No deployed instance is provided.

## 19. Future improvements

- Run an evaluation set of role/location pairs against live Adzuna and compare with manual
  counts; tune prompts and thresholds from the results.
- Calibrate the hiring outlook with Joveo's own campaign outcomes (time-to-fill, cost per
  applicant) and add supply-side signals.
- Embedding-based title matching and clustering for relevance and title recommendations.
- Per-posting LLM classification of pay period, validated against the amount.
- Cache API results per query and day to save quota; add a second job source with cross-source
  dedupe.
- Server-sent events instead of polling for progress; authentication and Postgres for
  multi-user deployments.
