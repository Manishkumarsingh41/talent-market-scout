# Talent market brief: Software Engineer, Texas, United States

**Hiring outlook: Hard to fill** (High confidence) - 1287 matching ads from 113 employers, with 90% posted in the last 7 days, indicate strong recent employer demand; job ads do not measure candidate supply.

## Summary

236 relevant Software Engineer postings were found in Texas, United States over the last 30 days, from 113 employers. Median advertised pay is $152k per year ($135k to $174k for the middle 50%), and 26% of postings publish pay. Employers most often ask for LLMs, Java and Python.

## Insights

1. **236 relevant postings from the last 30 days remained after removing 29 duplicates; Adzuna reported 1287 matching ads for 'Software Engineer'.**
   - Confidence: High | Supporting postings: 236 | Dimension: demand
   - Shows how much live demand there is for this profile in Texas, United States.
   - Evidence: fact F1; calculation: Count of fetched postings left after removing duplicate ids and re-posts and dropping titles that do not match a searched title variant; the API total is the 'count' field of the main title's search (not deduplicated). Example postings: adzuna:6003214725, adzuna:6003097843, adzuna:6003009992
2. **Median advertised pay is $152k per year, with the middle 50% between $135k and $174k (58 postings with published pay).**
   - Confidence: High | Supporting postings: 58 | Dimension: compensation
   - A band inside this range is in line with what competing employers advertise.
   - Evidence: fact F2; calculation: Median and 25th/75th percentiles of annualised pay midpoints (USD) over postings with employer-published pay; estimated salaries and 3x-IQR outliers excluded (see compensation notes). Example postings: adzuna:6003009081, adzuna:6003009110, adzuna:6003009112
3. **26% of postings publish pay (62 of 236); 174 more show only an estimated salary.**
   - Confidence: High | Supporting postings: 236 | Dimension: compensation
   - Publishing a salary band can make the ad stand out, since most competitors do not.
   - Evidence: fact F3; calculation: Postings with an employer-published salary divided by relevant postings. Example postings: adzuna:6003009081, adzuna:6003009110, adzuna:6003009112
4. **The most requested skills are LLMs (27 postings), Java (18 postings), Python (15 postings), Agile (10 postings), REST APIs (10 postings).**
   - Confidence: High | Supporting postings: 27 | Dimension: skills
   - These should lead the job description and the screening criteria.
   - Evidence: fact F4; calculation: Number of postings that mention each skill, counted once per posting, with spelling variants merged. Example postings: adzuna:6002983005, adzuna:6002709265, adzuna:6002709256
5. **LLMs appears in 11% of postings (27 of 236).**
   - Confidence: High | Supporting postings: 27 | Dimension: skills
   - LLMs is effectively a baseline requirement for this role.
   - Evidence: fact F5; calculation: Postings mentioning LLMs divided by relevant postings. Example postings: adzuna:6002983005, adzuna:6002709265, adzuna:6002709256
6. **113 employers are hiring; the most active are Deloitte (31), Oracle (17), Maximus (8).**
   - Confidence: High | Supporting postings: 236 | Dimension: demand
   - These are the employers the client competes with for the same candidates.
   - Evidence: fact F6; calculation: Distinct non-empty employer names among relevant postings, with postings per employer. Example postings: adzuna:6002709251, adzuna:6002709265, adzuna:6002709254
7. **90% of dated postings were published in the last 7 days (median age 1.8 days).**
   - Confidence: High | Supporting postings: 236 | Dimension: demand
   - Fresh ads mean employers are hiring now rather than leaving old ads up.
   - Evidence: fact F7; calculation: Share of postings with a creation date at most 7 days before the run; median of posting ages in days. Example postings: adzuna:6003214725, adzuna:6003097843, adzuna:6003009992
8. **The most common advertised title is 'AI Coding Tools Expert Contributor - Software Developers & Engineers (Remote, Freelance)' (7 postings, 3%).**
   - Confidence: Low | Supporting postings: 7 | Dimension: demand
   - Using the title candidates already search for improves ad visibility.
   - Evidence: fact F8; calculation: Most frequent exact job title among relevant postings. Example postings: adzuna:5999235839, adzuna:5999235716, adzuna:5999235713

## Recommendations

- **Job title to advertise:** AI Coding Tools Expert Contributor - Software Developers & Engineers (Remote, Freelance)
  - Advertised as 'AI Coding Tools Expert Contributor - Software Developers & Engineers (Remote, Freelance)' in 7 of 236 relevant postings.
- **Salary band:** $135k - $174k per year (USD). Middle 50% of 58 postings with published pay, annualised.
- **Lead the job description with:** LLMs (27 postings), Java (18 postings), Python (15 postings), Agile (10 postings), REST APIs (10 postings)

## Run notes

- **Data source and mode:** Live Adzuna postings
- **Reasoning model:** google_genai:gemini-3.6-flash
- **Jobs API calls:** 6 made, 0 failed
- **Postings:** 285 fetched (including duplicates), 29 duplicates removed, 20 irrelevant titles filtered, **236 analysed**
- **Search attempts:** 1
- **Questions asked:**
  - Q: 'Engineer' can mean quite different jobs. Which kind of engineer are you hiring? - A: Software Engineer
  - Q: Should the search cover all of Texas, or a specific city? - A: All of Texas
- **Assumptions:**
  - No seniority was given, so postings at all levels are included.
  - Annualised as hourly x 2,080, daily x 260, weekly x 52, monthly x 12.
  - 57 salaries had no stated pay period; it was inferred from the amount (e.g. small values read as hourly).
  - 174 postings only carried an estimated (predicted) salary rather than employer-published pay; excluded.
  - 4 salaries outside 3x IQR were excluded as probable unit errors.
  - Hiring outlook classified by the 'high_demand' rule (thresholds in app/analysis/outlook.py); job ads only show demand, not candidate supply.
- **Warnings:**
  - Title variants came from rules only: the API quota is exhausted [GoogleRateLimitError]
  - Tool selection fell back to rules (LLM unavailable: the API quota is exhausted [GoogleRateLimitError]).
  - Skill extraction used the lexicon for 50 postings: LLM unavailable: the API quota is exhausted [GoogleRateLimitError]
  - Skill extraction used the lexicon for 36 postings: LLM unavailable: the API quota is exhausted [GoogleRateLimitError]
  - Brief writing fell back to the template: LLM unavailable: the API quota is exhausted [GoogleRateLimitError]
- **Queries:**
  - Attempt 1: 'Software Engineer' in Texas (pages 1-3, last 30 days) - 1287 matching ads
  - Attempt 1: 'Software Developer' in Texas (pages 1-2, last 30 days) - 234 matching ads
  - Attempt 1: 'Backend Engineer' in Texas (page 1, last 30 days) - 35 matching ads
- **Generated at:** 2026-12-14T06:54:29+00:00

## Posting evidence (newest 15 of 236 analysed postings; full list in the JSON report)

| Posting id | Title | Company | Posted | Annualised pay (midpoint) | Link |
|---|---|---|---|---|---|
| adzuna:6003214725 | Software Engineer (part-time work from home) - AI Trainer | DataAnnotation | 2026-12-13 | - | [open](https://www.adzuna.com/land/ad/6003214725?se=doAdL4v38RGj6o5JssM-ew&utm_medium=api&v=93838272490F1CEC9F89CBC749C96356273DF21F) |
| adzuna:6003097843 | Contract Senior .NET Software Developer | Simplex | 2026-12-13 | - | [open](https://www.adzuna.com/land/ad/6003097843?se=bibtL4v38RGYS8TDRkzZRw&utm_medium=api&v=58FBD72A867B03102ACE4DDD4F5E154265CAA180) |
| adzuna:6003009992 | Lead Software Engineer - Java - Equities | JPMorgan Chase Bank, N.A. | 2026-12-13 | - | [open](https://www.adzuna.com/details/6003009992?utm_medium=api) |
| adzuna:6003009081 | Associate Engineer, Software Engineering | Maximus | 2026-12-13 | $90k | [open](https://www.adzuna.com/details/6003009081?utm_medium=api) |
| adzuna:6003009110 | Associate Engineer, Software Engineering | Maximus | 2026-12-13 | $90k | [open](https://www.adzuna.com/details/6003009110?utm_medium=api) |
| adzuna:6003009112 | Associate Engineer, Software Engineering | Maximus | 2026-12-13 | $90k | [open](https://www.adzuna.com/details/6003009112?utm_medium=api) |
| adzuna:6003009101 | Associate Engineer, Software Engineering | Maximus | 2026-12-13 | $90k | [open](https://www.adzuna.com/details/6003009101?utm_medium=api) |
| adzuna:6003006375 | Software Engineer III - Python/Java/Django | JPMorgan Chase Bank, N.A. | 2026-12-13 | - | [open](https://www.adzuna.com/details/6003006375?utm_medium=api) |
| adzuna:6003006326 | Lead Software Engineer - Python/Django | JPMorgan Chase Bank, N.A. | 2026-12-13 | - | [open](https://www.adzuna.com/details/6003006326?utm_medium=api) |
| adzuna:6003005976 | Engineer II, Software | Schneider Electric | 2026-12-13 | - | [open](https://www.adzuna.com/details/6003005976?utm_medium=api) |
| adzuna:6003005635 | Building Automation Engineer II, Software | Schneider Electric | 2026-12-13 | - | [open](https://www.adzuna.com/details/6003005635?utm_medium=api) |
| adzuna:6002990213 | Full Stack Software Engineer – Python, React & AWS | Pinnacle Technical Resources | 2026-12-13 | $140k | [open](https://www.adzuna.com/details/6002990213?utm_medium=api) |
| adzuna:6002990143 | Senior Full Stack Software Engineer – Java/Spring Boot & Angular/React | Pinnacle Technical Resources | 2026-12-13 | $109k | [open](https://www.adzuna.com/details/6002990143?utm_medium=api) |
| adzuna:6002985144 | Senior CRM Software Engineer – Siebel / Dynamics 365 | Pinnacle Technical Resources | 2026-12-13 | $140k | [open](https://www.adzuna.com/details/6002985144?utm_medium=api) |
| adzuna:6002984682 | Software Engineer-Other - Advanced | Pinnacle Technical Resources | 2026-12-13 | $161k | [open](https://www.adzuna.com/details/6002984682?utm_medium=api) |
