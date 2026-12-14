# Talent market brief: Data Analyst, Bangalore, India

> **MOCK DEMONSTRATION DATA.** This brief was generated from the built-in mock job source, not from live Adzuna postings. Employers, salaries and counts are synthetic and must not be shared as job-market evidence.

**Hiring outlook: Competitive** (High confidence) - 265 matching ads across 16 employers means candidates have options, so pay and ad quality will decide who hires.

## Summary

Using demo (mock) data, 265 relevant Data Analyst postings were found in Bangalore, India over the last 30 days, from 16 employers. Median advertised pay is ₹11.6L per year (₹9.6L to ₹14.0L for the middle 50%), and 51% of postings publish pay. Employers most often ask for SQL, Excel and Python.

## Insights

1. **265 relevant postings from the last 30 days remained after removing 17 duplicates; the demo jobs source reported 234 matching ads for 'Data Analyst'.**
   - Confidence: High | Supporting postings: 265 | Dimension: demand
   - Shows how much live demand there is for this profile in Bangalore, India.
   - Evidence: fact F1; calculation: Count of fetched postings left after removing duplicate ids and re-posts and dropping titles that do not match a searched title variant; the API total is the 'count' field of the main title's search (not deduplicated). Example postings: mock:4502440733, mock:4500186871, mock:4501981921
2. **Median advertised pay is ₹11.6L per year, with the middle 50% between ₹9.6L and ₹14.0L (134 postings with published pay).**
   - Confidence: High | Supporting postings: 134 | Dimension: compensation
   - A band inside this range is in line with what competing employers advertise.
   - Evidence: fact F2; calculation: Median and 25th/75th percentiles of annualised pay midpoints (INR) over postings with employer-published pay; estimated salaries and 3x-IQR outliers excluded (see compensation notes). Example postings: mock:4502440733, mock:4002635776, mock:4001814559
3. **51% of postings publish pay (134 of 265); 25 more show only an estimated salary.**
   - Confidence: High | Supporting postings: 265 | Dimension: compensation
   - Most competitors publish pay, so an ad without a band will look weaker.
   - Evidence: fact F3; calculation: Postings with an employer-published salary divided by relevant postings. Example postings: mock:4502440733, mock:4002635776, mock:4001814559
4. **The most requested skills are SQL (190 postings), Excel (151 postings), Python (123 postings), Power BI (102 postings), Tableau (88 postings).**
   - Confidence: High | Supporting postings: 190 | Dimension: skills
   - These should lead the job description and the screening criteria.
   - Evidence: fact F4; calculation: Number of postings that mention each skill, counted once per posting, with spelling variants merged. Example postings: mock:4502440733, mock:4500186871, mock:4501981921
5. **SQL appears in 72% of postings (190 of 265).**
   - Confidence: High | Supporting postings: 190 | Dimension: skills
   - SQL is effectively a baseline requirement for this role.
   - Evidence: fact F5; calculation: Postings mentioning SQL divided by relevant postings. Example postings: mock:4502440733, mock:4500186871, mock:4501981921
6. **16 employers are hiring; the most active are Kaveri Analytics (79), Nilgiri Systems (47), Saffron Retail Labs (22).**
   - Confidence: High | Supporting postings: 265 | Dimension: demand
   - These are the employers the client competes with for the same candidates.
   - Evidence: fact F6; calculation: Distinct non-empty employer names among relevant postings, with postings per employer. Example postings: mock:4502440733, mock:4001814559, mock:4000144420
7. **39% of dated postings were published in the last 7 days (median age 9.6 days).**
   - Confidence: High | Supporting postings: 265 | Dimension: demand
   - Fresh ads mean employers are hiring now rather than leaving old ads up.
   - Evidence: fact F7; calculation: Share of postings with a creation date at most 7 days before the run; median of posting ages in days. Example postings: mock:4502440733, mock:4500186871, mock:4501981921
8. **The most common advertised title is 'Data Analyst' (101 postings, 38%).**
   - Confidence: High | Supporting postings: 101 | Dimension: demand
   - Using the title candidates already search for improves ad visibility.
   - Evidence: fact F8; calculation: Most frequent exact job title among relevant postings. Example postings: mock:4501981921, mock:4002635776, mock:4000824382

## Recommendations

- **Job title to advertise:** Data Analyst
  - Advertised as 'Data Analyst' in 101 of 265 relevant postings.
- **Salary band:** ₹9.6L - ₹14.0L per year (INR). Middle 50% of 134 postings with published pay, annualised.
- **Lead the job description with:** SQL (190 postings), Excel (151 postings), Python (123 postings), Power BI (102 postings), Tableau (88 postings)

## Run notes

- **Data source and mode:** MOCK DEMONSTRATION DATA (synthetic postings)
- **Reasoning model:** offline (rule-based reasoner, no LLM calls)
- **Jobs API calls:** 7 made, 0 failed
- **Postings:** 282 fetched (including duplicates), 17 duplicates removed, 0 irrelevant titles filtered, **265 analysed**
- **Search attempts:** 1
- **Questions asked:** none (the request was clear)
- **Assumptions:**
  - No seniority was given, so postings at all levels are included.
  - Annualised as hourly x 2,080, daily x 260, weekly x 52, monthly x 12.
  - 67 salaries had no stated pay period; it was inferred from the amount (e.g. small values read as hourly).
  - 25 postings only carried an estimated (predicted) salary rather than employer-published pay; excluded.
  - Hiring outlook classified by the 'many_employers' rule (thresholds in app/analysis/outlook.py); job ads only show demand, not candidate supply.
- **Queries:**
  - Attempt 1: 'Data Analyst' in Bangalore (pages 1-5, last 30 days) - 234 matching ads
  - Attempt 1: 'Business Intelligence Analyst' in Bangalore (page 1, last 30 days) - 27 matching ads
  - Attempt 1: 'Reporting Analyst' in Bangalore (page 1, last 30 days) - 21 matching ads
- **Generated at:** 2026-12-12T10:48:38+00:00

## Posting evidence (newest 15 of 265 analysed postings; full list in the JSON report)

| Posting id | Title | Company | Posted | Annualised pay (midpoint) | Link |
|---|---|---|---|---|---|
| mock:4502440733 | Junior Data Analyst | Kaveri Analytics | 2026-12-12 | ₹9.2L | [open](https://example.invalid/mock-job/4502440733) |
| mock:4500186871 | Senior Data Analyst | Nilgiri Systems | 2026-12-12 | - | [open](https://example.invalid/mock-job/4500186871) |
| mock:4501981921 | Data Analyst | Konark Software | 2026-12-12 | - | [open](https://example.invalid/mock-job/4501981921) |
| mock:4002635776 | Data Analyst | Nilgiri Systems | 2026-12-12 | ₹11.4L | [open](https://example.invalid/mock-job/4002635776) |
| mock:4001701347 | Senior Data Analyst | Vindhya Consulting | 2026-12-12 | - | [open](https://example.invalid/mock-job/4001701347) |
| mock:4001814559 | Reporting Analyst | Kaveri Analytics | 2026-12-12 | ₹12.2L | [open](https://example.invalid/mock-job/4001814559) |
| mock:4000871687 | Reporting Analyst | Vindhya Consulting | 2026-12-12 | - | [open](https://example.invalid/mock-job/4000871687) |
| mock:4000824382 | Data Analyst | Deccan Data Works | 2026-12-12 | - | [open](https://example.invalid/mock-job/4000824382) |
| mock:4002681599 | Data Analyst | Coromandel Foods | 2026-12-12 | ₹14.8L | [open](https://example.invalid/mock-job/4002681599) |
| mock:4000144420 | Senior Data Analyst | Kaveri Analytics | 2026-12-12 | - | [open](https://example.invalid/mock-job/4000144420) |
| mock:4000894377 | Data Analyst | Ganga HealthTech | 2026-12-12 | - | [open](https://example.invalid/mock-job/4000894377) |
| mock:4001159380 | Data Analyst | Coromandel Foods | 2026-12-12 | ₹15.5L | [open](https://example.invalid/mock-job/4001159380) |
| mock:4002568491 | Data Analyst | Aravalli Mobility | 2026-12-11 | ₹11.3L | [open](https://example.invalid/mock-job/4002568491) |
| mock:4002046080 | Data Analyst | Indus Fintech | 2026-12-11 | - | [open](https://example.invalid/mock-job/4002046080) |
| mock:4001756551 | Data Analyst | Tapti Payments | 2026-12-11 | ₹13.1L | [open](https://example.invalid/mock-job/4001756551) |
