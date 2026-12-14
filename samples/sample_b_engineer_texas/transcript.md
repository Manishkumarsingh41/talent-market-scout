# Sample run: Engineer, Texas (MOCK DEMONSTRATION DATA)

- **Input request:** `Engineer, Texas`
- **Data source and mode:** MOCK DEMONSTRATION DATA (synthetic postings; not market evidence)
- **Reasoning:** offline (rule-based reasoner, no LLM calls)
- **Thread id:** `b9f80abe66e442fdad1beedafdd156b6`
- **Generated:** 2026-12-12T10:48:38+00:00

> **MOCK DEMONSTRATION DATA.** This run executed the real application end to end, but against the mock job source because Adzuna and Gemini were not reachable where it was generated. Counts, employers and salaries are synthetic and are not job-market evidence. Re-run `python scripts/run_samples.py` with keys in `.env` for live results.

## Human-in-the-loop: questions asked and answers

### Pause 1: `clarification` (round 1)

- Issue: 'Engineer' covers several different professions.
- Issue: 'Texas' could mean the whole region or one city in it.
- **Q (role):** 'Engineer' can mean quite different jobs. Which kind of engineer are you hiring?
  - Options offered: Software Engineer, Civil Engineer, Mechanical Engineer, Electrical Engineer
  - **Answer:** Software Engineer
- **Q (location):** Should the search cover all of Texas, or a specific city?
  - Options offered: All of Texas, Austin, Dallas, Houston
  - **Answer:** All of Texas

Resumed on the same thread with `Command(resume={"answers": {"role": "Software Engineer", "location": "All of Texas"}})`.

## Execution trace

1. `intake_request` - Parsed request: role 'Engineer', location 'Texas'
2. `check_request_clarity` - Request needs clarification (2 question(s))
3. `clarify_request` - Applied answers: 2 of 2 resolved
4. `check_request_clarity` - Request is clear
5. `plan_search` - Search plan: Software Engineer, Software Developer, Backend Engineer in Texas, United States, last 30 days
6. `fetch_job_postings` - Requested 3 job search call(s)
7. `execute_job_search` - Ran 3 search call(s): 150 postings returned
8. `fetch_job_postings` - Requested 2 job search call(s)
9. `execute_job_search` - Ran 2 search call(s): 100 postings returned
10. `fetch_job_postings` - Retrieval finished
11. `deduplicate_postings` - 237 relevant postings (13 duplicates and 0 off-target titles removed)
12. `analyse_batch` - Analysed batch 2: 50 postings (lexicon)
13. `analyse_batch` - Analysed batch 4: 50 postings (lexicon)
14. `analyse_batch` - Analysed batch 1: 50 postings (lexicon)
15. `analyse_batch` - Analysed batch 3: 50 postings (lexicon)
16. `analyse_batch` - Analysed batch 5: 37 postings (lexicon)
17. `merge_analysis` - Merged batch results and computed demand, pay and skill statistics
18. `generate_market_brief` - Drafted the brief (template, attempt 1)
19. `validate_output` - Brief validated against the computed facts

## Outcome

- Hiring outlook: **Competitive** - 364 matching ads across 16 employers means candidates have options, so pay and ad quality will decide who hires.
- Jobs API calls: 5 made, 0 failed
- Postings: 250 fetched, 13 duplicates removed, 0 off-target, 237 analysed in 5 parallel batches
- Search attempts: 1

Files: [brief.md](brief.md) and [brief.json](brief.json) (full brief with run notes and all source postings), [postings_evidence.csv](postings_evidence.csv) (every analysed posting with its extracted skills and annualised pay), [run_log.json](run_log.json) (plan, every API call, dedupe counts, batch reports).
