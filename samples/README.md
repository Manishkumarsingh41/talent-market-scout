# Sample runs

Both samples were produced by executing the real application end to end with
`python scripts/run_samples.py`: the same compiled LangGraph graph, interrupt/resume,
retrieval loop, batch analysis and brief validation used by the API.

**Data provenance: MOCK DEMONSTRATION DATA (mock job source + offline reasoner).** The environment where these were generated had no
network access to Adzuna or Gemini. The runs therefore used the built-in mock job source
(synthetic, Adzuna-shaped postings with fictional employers and `example.invalid` URLs) and
the offline rule-based reasoner. Counts, employers and salaries are **not market evidence**.
Each brief says this in its banner, in `run_notes.is_demo_data` and in
`run_notes.evidence_status = "mock_demonstration_data"`, and `request.json` has a
`data_mode` field saying the same.

To regenerate them from live data, put `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` and
`GOOGLE_API_KEY` in `.env`, confirm access with `python main.py check`, and run
`python scripts/run_samples.py` again. Live files will say `LIVE Adzuna postings`.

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
