# Talent Market Scout: technical write-up

## Architecture

The workflow is a LangGraph `StateGraph` with a typed `ScoutState` and thirteen nodes. Its
routing decisions are explicit conditional edges: *is the request clear?*
(`check_request_clarity` → `clarify_request` or `plan_search`) and *are there enough postings?*
(`deduplicate_postings` → `broaden_search`, at most twice, or a `Send` fan-out to
`analyse_batch`). Two smaller loops are also explicit in the graph rather than hidden in a
function: the model/tool loop (`fetch_job_postings` ↔ `execute_job_search`) and the brief
validation loop (`validate_output` → `generate_market_brief`, once). Statistics are computed
once, over the full deduplicated set, in `merge_analysis`; batches only do the part that needs
the model (skill extraction), and their results are keyed by posting id so merging cannot
double count.

## Human-in-the-loop

`clarify_request` calls `interrupt()` with 1-3 questions (with suggested options) when the
title is generic ("Engineer"), the location scope is unclear ("Texas": whole state or a city?)
or the country cannot be determined. The checkpointer (MemorySaver in tests, SQLite in the API)
stores the state under the run's `thread_id`; the API resumes that thread with
`Command(resume={"answers": ...})`. The node re-runs from the top, `interrupt()` returns the
answers, and the edge loops back to the clarity check, so a vague answer gets one more round
and then recorded assumptions rather than an endless loop. An optional second pause lets the
user approve or edit the search plan before any API call. Paused runs survive an API restart
because the checkpoints are on disk, and tests check that every earlier state field is intact
after each resume.

## Engineering decisions

- **Metrics are calculated in Python.** The model receives formatted facts with ids and cites
  them in the brief. A validator checks that its prose uses supported facts and figures.
  Counts, confidence tags and calculation references are attached from the fact table.
- **Rules handle common cases.** The two clarity cases the brief names are decided by
  deterministic rules, so a clear request is never held up by a cautious model. The model
  parses long requests, interprets free-text answers, judges unfamiliar titles, suggests title
  variants, chooses tool calls, extracts skills and writes prose.
- **LLM calls have a fallback path.** Schema-bound output, one retry with the validation error
  fed back, a rule-based fallback, and a shared circuit breaker that stops after a rejected
  key, unknown model or repeated outage. The run always finishes and says why it degraded.
- **The outlook is rule-based** so the same evidence always gives the same label.
- **Evidence source is recorded.** Every brief carries `evidence_status` (live, mock, no postings, API
  failed) and a banner; mock data can never be mistaken for market evidence.
- **Small, explicit tool surface.** The jobs API is one `@tool` returning a short summary to
  the model and the postings as an artifact into state; calls are validated (plan country,
  budget, no duplicates) before they cost API quota.

## Failure modes (what it gets wrong)

- **Title-based relevance** misses ads with unconventional titles.
- **Pay period inference** is a heuristic when the ad states no period; a large monthly figure
  can be read as annual. The number of inferred periods is reported.
- **The outlook only sees demand.** Its thresholds are reasoned defaults, not calibrated
  against time-to-fill or candidate supply.
- **Adzuna's total count** is not deduplicated, so it is shown separately.
- **The skill grounding check** drops skills the model paraphrased (recall traded for
  traceability).
- **Verified live on 14 December 2026.** `python main.py check` verified Adzuna, Gemini structured output and Gemini tool calling with real calls. The two runs in `samples/live/` use real Adzuna postings: Data Analyst in Bangalore with 217 analysed postings, and Engineer in Texas with 236, including the clarification pause and answers. Gemini quota was exhausted during parts of sample generation, so the affected steps used the documented rule based and template fallbacks, which the reports disclose. The older `samples/sample_*` folders remain labelled MOCK DEMONSTRATION DATA. Live prompt and threshold tuning may still improve relevance on new role and location pairs.


## Future improvements

1. Run an evaluation set of role/location pairs live and compare with manual research; tune
   prompts, relevance rules and thresholds from the results.
2. Calibrate the outlook with Joveo's own outcomes (time-to-fill, cost per applicant) and add
   supply-side signals.
3. Embedding-based title relevance and title recommendation.
4. Cache API results per query/day; add a second job source with cross-source dedupe.
5. Stream progress over SSE; authentication and Postgres for a shared deployment.
