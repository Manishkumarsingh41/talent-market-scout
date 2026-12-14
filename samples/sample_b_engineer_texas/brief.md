# Talent market brief: Software Engineer, Texas, United States

> **MOCK DEMONSTRATION DATA.** This brief was generated from the built-in mock job source, not from live Adzuna postings. Employers, salaries and counts are synthetic and must not be shared as job-market evidence.

**Hiring outlook: Competitive** (High confidence) - 364 matching ads across 16 employers means candidates have options, so pay and ad quality will decide who hires.

## Summary

Using demo (mock) data, 237 relevant Software Engineer postings were found in Texas, United States over the last 30 days, from 16 employers. Median advertised pay is $165k per year ($116k to $191k for the middle 50%), and 49% of postings publish pay. Employers most often ask for Python, AWS and JavaScript.

## Insights

1. **237 relevant postings from the last 30 days remained after removing 13 duplicates; the demo jobs source reported 364 matching ads for 'Software Engineer'.**
   - Confidence: High | Supporting postings: 237 | Dimension: demand
   - Shows how much live demand there is for this profile in Texas, United States.
   - Evidence: fact F1; calculation: Count of fetched postings left after removing duplicate ids and re-posts and dropping titles that do not match a searched title variant; the API total is the 'count' field of the main title's search (not deduplicated). Example postings: mock:4503135931, mock:4500255874, mock:4505742116
2. **Median advertised pay is $165k per year, with the middle 50% between $116k and $191k (115 postings with published pay).**
   - Confidence: High | Supporting postings: 115 | Dimension: compensation
   - A band inside this range is in line with what competing employers advertise.
   - Evidence: fact F2; calculation: Median and 25th/75th percentiles of annualised pay midpoints (USD) over postings with employer-published pay; estimated salaries and 3x-IQR outliers excluded (see compensation notes). Example postings: mock:4503135931, mock:4505742116, mock:4001291894
3. **49% of postings publish pay (115 of 237); 30 more show only an estimated salary.**
   - Confidence: High | Supporting postings: 237 | Dimension: compensation
   - Publishing a salary band can make the ad stand out, since most competitors do not.
   - Evidence: fact F3; calculation: Postings with an employer-published salary divided by relevant postings. Example postings: mock:4503135931, mock:4505742116, mock:4001291894
4. **The most requested skills are Python (117 postings), AWS (95 postings), JavaScript (87 postings), Java (86 postings), Docker (67 postings).**
   - Confidence: High | Supporting postings: 117 | Dimension: skills
   - These should lead the job description and the screening criteria.
   - Evidence: fact F4; calculation: Number of postings that mention each skill, counted once per posting, with spelling variants merged. Example postings: mock:4503135931, mock:4001291894, mock:4005611267
5. **Python appears in 49% of postings (117 of 237).**
   - Confidence: High | Supporting postings: 117 | Dimension: skills
   - Python is effectively a baseline requirement for this role.
   - Evidence: fact F5; calculation: Postings mentioning Python divided by relevant postings. Example postings: mock:4503135931, mock:4001291894, mock:4005611267
6. **16 employers are hiring; the most active are Lone Star Data Co (64), Bluebonnet Systems (42), Pecan Street Labs (27).**
   - Confidence: High | Supporting postings: 237 | Dimension: demand
   - These are the employers the client competes with for the same candidates.
   - Evidence: fact F6; calculation: Distinct non-empty employer names among relevant postings, with postings per employer. Example postings: mock:4005611267, mock:4006336938, mock:4002108979
7. **70% of dated postings were published in the last 7 days (median age 4.9 days).**
   - Confidence: High | Supporting postings: 237 | Dimension: demand
   - Fresh ads mean employers are hiring now rather than leaving old ads up.
   - Evidence: fact F7; calculation: Share of postings with a creation date at most 7 days before the run; median of posting ages in days. Example postings: mock:4503135931, mock:4500255874, mock:4505742116
8. **The most common advertised title is 'Software Engineer' (79 postings, 33%).**
   - Confidence: High | Supporting postings: 79 | Dimension: demand
   - Using the title candidates already search for improves ad visibility.
   - Evidence: fact F8; calculation: Most frequent exact job title among relevant postings. Example postings: mock:4503135931, mock:4500255874, mock:4505742116

## Recommendations

- **Job title to advertise:** Software Engineer
  - Advertised as 'Software Engineer' in 79 of 237 relevant postings.
- **Salary band:** $116k - $191k per year (USD). Middle 50% of 115 postings with published pay, annualised.
- **Lead the job description with:** Python (117 postings), AWS (95 postings), JavaScript (87 postings), Java (86 postings), Docker (67 postings)

## Run notes

- **Data source and mode:** MOCK DEMONSTRATION DATA (synthetic postings)
- **Reasoning model:** offline (rule-based reasoner, no LLM calls)
- **Jobs API calls:** 5 made, 0 failed
- **Postings:** 250 fetched (including duplicates), 13 duplicates removed, 0 irrelevant titles filtered, **237 analysed**
- **Search attempts:** 1
- **Questions asked:**
  - Q: 'Engineer' can mean quite different jobs. Which kind of engineer are you hiring? - A: Software Engineer
  - Q: Should the search cover all of Texas, or a specific city? - A: All of Texas
- **Assumptions:**
  - No seniority was given, so postings at all levels are included.
  - Annualised as hourly x 2,080, daily x 260, weekly x 52, monthly x 12.
  - 45 salaries had no stated pay period; it was inferred from the amount (e.g. small values read as hourly).
  - 30 postings only carried an estimated (predicted) salary rather than employer-published pay; excluded.
  - Hiring outlook classified by the 'many_employers' rule (thresholds in app/analysis/outlook.py); job ads only show demand, not candidate supply.
- **Queries:**
  - Attempt 1: 'Software Engineer' in Texas (pages 1-3, last 30 days) - 364 matching ads
  - Attempt 1: 'Software Developer' in Texas (page 1, last 30 days) - 62 matching ads
  - Attempt 1: 'Backend Engineer' in Texas (page 1, last 30 days) - 62 matching ads
- **Generated at:** 2026-12-12T10:48:38+00:00

## Posting evidence (newest 15 of 237 analysed postings; full list in the JSON report)

| Posting id | Title | Company | Posted | Annualised pay (midpoint) | Link |
|---|---|---|---|---|---|
| mock:4503135931 | Software Engineer | Pioneer Grid | 2026-12-12 | $179k | [open](https://example.invalid/mock-job/4503135931) |
| mock:4500255874 | Software Engineer | Bluebonnet Systems | 2026-12-12 | - | [open](https://example.invalid/mock-job/4500255874) |
| mock:4505742116 | Software Engineer | Mesa Ridge Works | 2026-12-12 | $165k | [open](https://example.invalid/mock-job/4505742116) |
| mock:4506195407 | Backend Engineer | Bluebonnet Systems | 2026-12-12 | - | [open](https://example.invalid/mock-job/4506195407) |
| mock:4001133880 | Software Engineer | Bluebonnet Systems | 2026-12-12 | - | [open](https://example.invalid/mock-job/4001133880) |
| mock:4001291894 | Backend Engineer | Red River Health | 2026-12-12 | $181k | [open](https://example.invalid/mock-job/4001291894) |
| mock:4005611267 | Software Developer | Lone Star Data Co | 2026-12-12 | - | [open](https://example.invalid/mock-job/4005611267) |
| mock:4006336938 | Software Developer | Lone Star Data Co | 2026-12-12 | $160k | [open](https://example.invalid/mock-job/4006336938) |
| mock:4001158232 | Software Developer | Prairie Logistics | 2026-12-12 | - | [open](https://example.invalid/mock-job/4001158232) |
| mock:4002108979 | Senior Software Engineer | Lone Star Data Co | 2026-12-12 | - | [open](https://example.invalid/mock-job/4002108979) |
| mock:4001050472 | Senior Software Engineer | Hill Country Retail | 2026-12-12 | - | [open](https://example.invalid/mock-job/4001050472) |
| mock:4004217742 | Junior Software Engineer | Gulf Coast Infra | 2026-12-12 | - | [open](https://example.invalid/mock-job/4004217742) |
| mock:4004298759 | Software Engineer | Alamo Software | 2026-12-11 | $187k | [open](https://example.invalid/mock-job/4004298759) |
| mock:4001945803 | Software Engineer | Pecan Street Labs | 2026-12-11 | $147k | [open](https://example.invalid/mock-job/4001945803) |
| mock:4005772678 | Software Engineer | Bluebonnet Systems | 2026-12-11 | $185k | [open](https://example.invalid/mock-job/4005772678) |
