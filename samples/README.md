# Sample runs

The checked-in folders `sample_a_data_analyst_bangalore/` and `sample_b_engineer_texas/`
are preserved mock demonstrations. New runs from `python scripts/run_samples.py` go to
`samples/live/` by default, so generating live examples never overwrites the mock examples.
Both use the real application end to end: the same compiled LangGraph graph, interrupt/resume,
retrieval loop, batch analysis and brief validation used by the API.

**Data provenance of checked-in folders: MOCK DEMONSTRATION DATA (mock job source + offline
reasoner).** The environment where those examples were generated had no network access to
Adzuna or Gemini. They use the built-in mock job source (synthetic, Adzuna-shaped postings
with fictional employers and `example.invalid` URLs) and the offline reasoner. Counts,
employers and salaries are **not market evidence**. Each brief says this in its banner,
`run_notes.is_demo_data`, `run_notes.evidence_status = "mock_demonstration_data"`, and
`request.json`'s `data_mode`.

To create separate examples from live data, set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` and
`GOOGLE_API_KEY` in `.env`, confirm access with `python main.py check`, then run
`python scripts/run_samples.py`. Live output is written to `samples/live/` and each result
records its own data source and evidence status. If the run falls back or the API returns no
results, the output records that status instead of claiming live postings.

| Folder | Request | Clarifying pause | Scripted answers |
|---|---|---|---|
| `sample_a_data_analyst_bangalore/` | Data Analyst, Bangalore | No: the request is clear | - |
| `sample_b_engineer_texas/` | Engineer, Texas | Yes: role type and state vs city | Software Engineer; All of Texas |

Files in each folder:

- `request.json` - input, scripted answers, data source and mode, reasoning mode, thread id
- `transcript.md` - the questions the agent asked, the answers, and the node-by-node trace
- `brief.json` - the final `MarketBrief` (Pydantic): summary, insights (each with supporting
  postings, confidence, fact id, calculation basis and example posting ids),
  recommendations, hiring outlook, run notes and all analysed source postings
- `brief.md` - the readable brief, including run notes and a posting-evidence table
- `postings_evidence.csv` - every analysed posting: advertised pay, annualised pay and the
  period used, extracted skills, URL
- `run_log.json` - final search plan, every API call, dedupe counts, batch reports, warnings
