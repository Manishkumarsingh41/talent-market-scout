# Sample run: Data Analyst, Bangalore (MOCK DEMONSTRATION DATA)

- **Input request:** `Data Analyst, Bangalore`
- **Data source and mode:** MOCK DEMONSTRATION DATA (synthetic postings; not market evidence)
- **Reasoning:** offline (rule-based reasoner, no LLM calls)
- **Thread id:** `ccb7c105580f419d9cbcc99f3fb4ebcd`
- **Generated:** 2026-12-12T10:48:38+00:00

> **MOCK DEMONSTRATION DATA.** This run executed the real application end to end, but against the mock job source because Adzuna and Gemini were not reachable where it was generated. Counts, employers and salaries are synthetic and are not job-market evidence. Re-run `python scripts/run_samples.py` with keys in `.env` for live results.

## Human-in-the-loop: questions asked and answers

None. The request was clear, so the graph went straight from `check_request_clarity` to `plan_search` without pausing.

## Execution trace

1. `intake_request` - Parsed request: role 'Data Analyst', location 'Bangalore'
2. `check_request_clarity` - Request is clear
3. `plan_search` - Search plan: Data Analyst, Business Intelligence Analyst, Reporting Analyst in Bangalore, India, last 30 days
4. `fetch_job_postings` - Requested 3 job search call(s)
5. `execute_job_search` - Ran 3 search call(s): 98 postings returned
6. `fetch_job_postings` - Requested 2 job search call(s)
7. `execute_job_search` - Ran 2 search call(s): 100 postings returned
8. `fetch_job_postings` - Requested 2 job search call(s)
9. `execute_job_search` - Ran 2 search call(s): 84 postings returned
10. `fetch_job_postings` - Retrieval finished
11. `deduplicate_postings` - 265 relevant postings (17 duplicates and 0 off-target titles removed)
12. `analyse_batch` - Analysed batch 3: 50 postings (lexicon)
13. `analyse_batch` - Analysed batch 1: 50 postings (lexicon)
14. `analyse_batch` - Analysed batch 2: 50 postings (lexicon)
15. `analyse_batch` - Analysed batch 6: 15 postings (lexicon)
16. `analyse_batch` - Analysed batch 4: 50 postings (lexicon)
17. `analyse_batch` - Analysed batch 5: 50 postings (lexicon)
18. `merge_analysis` - Merged batch results and computed demand, pay and skill statistics
19. `generate_market_brief` - Drafted the brief (template, attempt 1)
20. `validate_output` - Brief validated against the computed facts

## Outcome

- Hiring outlook: **Competitive** - 265 matching ads across 16 employers means candidates have options, so pay and ad quality will decide who hires.
- Jobs API calls: 7 made, 0 failed
- Postings: 282 fetched, 17 duplicates removed, 0 off-target, 265 analysed in 6 parallel batches
- Search attempts: 1

Files: [brief.md](brief.md) and [brief.json](brief.json) (full brief with run notes and all source postings), [postings_evidence.csv](postings_evidence.csv) (every analysed posting with its extracted skills and annualised pay), [run_log.json](run_log.json) (plan, every API call, dedupe counts, batch reports).
