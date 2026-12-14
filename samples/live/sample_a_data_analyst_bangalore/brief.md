# Talent market brief: Data Analyst, Bangalore, India

**Hiring outlook: Competitive** (High confidence) - 217 matching ads across 124 employers means candidates have options, so pay and ad quality will decide who hires.

## Summary

217 relevant Data Analyst postings were found in Bangalore, India over the last 30 days, from 124 employers. Median advertised pay is ₹19.2L per year (₹12.6L to ₹20.4L for the middle 50%), and 6% of postings publish pay. Employers most often ask for SAP, Analytics and Agile.

## Insights

1. **217 relevant postings from the last 30 days remained after removing 16 duplicates; Adzuna reported 61 matching ads for 'Data Analyst'.**
   - Confidence: High | Supporting postings: 217 | Dimension: demand
   - Shows how much live demand there is for this profile in Bangalore, India.
   - Evidence: fact F1; calculation: Count of fetched postings left after removing duplicate ids and re-posts and dropping titles that do not match a searched title variant; the API total is the 'count' field of the main title's search (not deduplicated). Example postings: adzuna:6003162394, adzuna:6003160819, adzuna:6003160832
2. **Median advertised pay is ₹19.2L per year, with the middle 50% between ₹12.6L and ₹20.4L (12 postings with published pay).**
   - Confidence: Medium | Supporting postings: 12 | Dimension: compensation
   - A band inside this range is in line with what competing employers advertise.
   - Evidence: fact F2; calculation: Median and 25th/75th percentiles of annualised pay midpoints (INR) over postings with employer-published pay; estimated salaries and 3x-IQR outliers excluded (see compensation notes). Example postings: adzuna:5998961181, adzuna:5997996462, adzuna:5997996266
3. **6% of postings publish pay (12 of 217).**
   - Confidence: High | Supporting postings: 217 | Dimension: compensation
   - Publishing a salary band can make the ad stand out, since most competitors do not.
   - Evidence: fact F3; calculation: Postings with an employer-published salary divided by relevant postings. Example postings: adzuna:5998961181, adzuna:5997996462, adzuna:5997996266
4. **The most requested skills are SAP (16 postings), Analytics (12 postings), Agile (8 postings), SQL (8 postings), Data Visualization (7 postings).**
   - Confidence: Medium | Supporting postings: 16 | Dimension: skills
   - These should lead the job description and the screening criteria.
   - Evidence: fact F4; calculation: Number of postings that mention each skill, counted once per posting, with spelling variants merged. Example postings: adzuna:6003162394, adzuna:6003160819, adzuna:6003160832
5. **SAP appears in 7% of postings (16 of 217).**
   - Confidence: Medium | Supporting postings: 16 | Dimension: skills
   - SAP is effectively a baseline requirement for this role.
   - Evidence: fact F5; calculation: Postings mentioning SAP divided by relevant postings. Example postings: adzuna:6003162394, adzuna:6003160819, adzuna:6003160832
6. **124 employers are hiring; the most active are Schneider Electric (12), JPMorganChase (6), Kroger Capability Center (6).**
   - Confidence: High | Supporting postings: 217 | Dimension: demand
   - These are the employers the client competes with for the same candidates.
   - Evidence: fact F6; calculation: Distinct non-empty employer names among relevant postings, with postings per employer. Example postings: adzuna:6003162394, adzuna:6003160819, adzuna:6003160832
7. **36% of dated postings were published in the last 7 days (median age 9.8 days).**
   - Confidence: High | Supporting postings: 217 | Dimension: demand
   - Fresh ads mean employers are hiring now rather than leaving old ads up.
   - Evidence: fact F7; calculation: Share of postings with a creation date at most 7 days before the run; median of posting ages in days. Example postings: adzuna:6003162394, adzuna:6003160819, adzuna:6003160832
8. **The most common advertised title is 'Data Analyst' (14 postings, 6%).**
   - Confidence: Medium | Supporting postings: 14 | Dimension: demand
   - Using the title candidates already search for improves ad visibility.
   - Evidence: fact F8; calculation: Most frequent exact job title among relevant postings. Example postings: adzuna:6002220974, adzuna:6002218969, adzuna:6001461608

## Recommendations

- **Job title to advertise:** Data Analyst
  - Advertised as 'Data Analyst' in 14 of 217 relevant postings.
- **Salary band:** ₹12.6L - ₹20.4L per year (INR). Middle 50% of 12 postings with published pay, annualised.
- **Lead the job description with:** SAP (16 postings), Analytics (12 postings), Agile (8 postings), SQL (8 postings), Data Visualization (7 postings)

## Run notes

- **Data source and mode:** Live Adzuna postings
- **Reasoning model:** google_genai:gemini-3.6-flash
- **Jobs API calls:** 7 made, 0 failed
- **Postings:** 238 fetched (including duplicates), 16 duplicates removed, 5 irrelevant titles filtered, **217 analysed**
- **Search attempts:** 1
- **Questions asked:** none (the request was clear)
- **Assumptions:**
  - No seniority was given, so postings at all levels are included.
  - Annualised as hourly x 2,080, daily x 260, weekly x 52, monthly x 12.
  - 12 salaries had no stated pay period; it was inferred from the amount (e.g. small values read as hourly).
  - Hiring outlook classified by the 'many_employers' rule (thresholds in app/analysis/outlook.py); job ads only show demand, not candidate supply.
- **Warnings:**
  - Skill extraction used the lexicon for 17 postings: the API quota is exhausted [GoogleRateLimitError]
  - Brief writing fell back to the template: LLM unavailable: the API quota is exhausted [GoogleRateLimitError]
- **Queries:**
  - Attempt 1: 'Data Analyst' in Bangalore (pages 1-2, last 30 days) - 61 matching ads
  - Attempt 1: 'Business Intelligence Analyst' in Bangalore (page 1, last 30 days) - 3 matching ads
  - Attempt 1: 'Reporting Analyst' in Bangalore (page 1, last 30 days) - 33 matching ads
  - Attempt 1: 'Business Analyst' in Bangalore (pages 1-3, last 30 days) - 141 matching ads
- **Generated at:** 2026-12-14T06:54:15+00:00

## Posting evidence (newest 15 of 217 analysed postings; full list in the JSON report)

| Posting id | Title | Company | Posted | Annualised pay (midpoint) | Link |
|---|---|---|---|---|---|
| adzuna:6003162394 | Lead, ERP Business Analyst- SAP CO | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003162394?utm_medium=api) |
| adzuna:6003160819 | Expert, ERP Business Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160819?utm_medium=api) |
| adzuna:6003160832 | Lead, ERP Business Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160832?utm_medium=api) |
| adzuna:6003160748 | Senior Business Process Analyst II | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160748?utm_medium=api) |
| adzuna:6003160774 | Senior Manager - Business Process Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160774?utm_medium=api) |
| adzuna:6003160815 | Senior Business Process Analyst I | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160815?utm_medium=api) |
| adzuna:6003160745 | Lead, ERP Business Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160745?utm_medium=api) |
| adzuna:6003160554 | Expert, ERP Business Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160554?utm_medium=api) |
| adzuna:6003160433 | Senior, Business Analyst | Schneider Electric | 2026-12-14 | - | [open](https://www.adzuna.in/details/6003160433?utm_medium=api) |
| adzuna:6002732249 | Accounting and Reporting Analyst ( General Accounting) | ABB | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002732249?utm_medium=api) |
| adzuna:6002708589 | Business Analyst 1-Ops | Oracle | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002708589?utm_medium=api) |
| adzuna:6002496034 | Business Analyst Support, IES Titan | ASSPL - Karnataka | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002496034?utm_medium=api) |
| adzuna:6002221261 | Senior IT Business Analyst | Zimmer Biomet | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002221261?utm_medium=api) |
| adzuna:6002220974 | Data Analyst | Target | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002220974?utm_medium=api) |
| adzuna:6002220781 | Senior Analyst, EDT Data Operations | Stryker | 2026-12-13 | - | [open](https://www.adzuna.in/details/6002220781?utm_medium=api) |
