# Sample run: Data Analyst, Bangalore

- **Input request:** `Data Analyst, Bangalore`
- **Data source and mode:** LIVE Adzuna postings
- **Reasoning:** google_genai:gemini-3.6-flash
- **Thread id:** `b8d85473fc49422b85ffb515e7f10c76`
- **Generated:** 2026-12-14T06:54:15+00:00

## Human-in-the-loop: questions asked and answers

None. The request was clear, so the graph went straight from `check_request_clarity` to `plan_search` without pausing.

## Execution trace

1. `intake_request` - Parsed request: role 'Data Analyst', location 'Bangalore'
2. `check_request_clarity` - Request is clear
3. `plan_search` - Search plan: Data Analyst, Business Intelligence Analyst, Reporting Analyst, Business Analyst in Bangalore, India, last 30 days
4. `fetch_job_postings` - Requested 4 job search call(s)
5. `execute_job_search` - Ran 4 search call(s): 136 postings returned
6. `fetch_job_postings` - Requested 2 job search call(s)
7. `execute_job_search` - Ran 2 search call(s): 61 postings returned
8. `fetch_job_postings` - Requested 1 job search call(s)
9. `execute_job_search` - Ran 1 search call(s): 41 postings returned
10. `fetch_job_postings` - Retrieval finished
11. `deduplicate_postings` - 217 relevant postings (16 duplicates and 5 off-target titles removed)
12. `analyse_batch` - Analysed batch 4: 50 postings (llm)
13. `analyse_batch` - Analysed batch 2: 50 postings (llm)
14. `analyse_batch` - Analysed batch 1: 50 postings (llm)
15. `analyse_batch` - Analysed batch 5: 17 postings (lexicon)
16. `analyse_batch` - Analysed batch 3: 50 postings (llm)
17. `merge_analysis` - Merged batch results and computed demand, pay and skill statistics
18. `generate_market_brief` - Drafted the brief (template, attempt 1)
19. `validate_output` - Brief validated against the computed facts

## Outcome

- Hiring outlook: **Competitive** - 217 matching ads across 124 employers means candidates have options, so pay and ad quality will decide who hires.
- Jobs API calls: 7 made, 0 failed
- Postings: 238 fetched, 16 duplicates removed, 5 off-target, 217 analysed in 5 parallel batches
- Search attempts: 1

Files: [brief.md](brief.md) and [brief.json](brief.json) (full brief with run notes and all source postings), [postings_evidence.csv](postings_evidence.csv) (every analysed posting with its extracted skills and annualised pay), [run_log.json](run_log.json) (plan, every API call, dedupe counts, batch reports).
