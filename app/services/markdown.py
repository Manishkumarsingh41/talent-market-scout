"""Readable Markdown rendering of a MarketBrief."""

from __future__ import annotations

from app.analysis.salary import format_money
from app.schemas.brief import MarketBrief

MAX_SOURCES_IN_MARKDOWN = 15

STATUS_BANNERS = {
    "mock_demonstration_data": (
        "> **MOCK DEMONSTRATION DATA.** This brief was generated from the built-in mock job "
        "source, not from live Adzuna postings. Employers, salaries and counts are synthetic "
        "and must not be shared as job-market evidence."
    ),
    "no_postings_found": (
        "> **No matching postings were found.** The jobs API answered, but no relevant "
        "postings came back even after broadening the search. There is no market evidence in "
        "this brief beyond that absence."
    ),
    "jobs_api_failed": (
        "> **The jobs API failed for every request** (see warnings). This brief contains no "
        "market evidence; re-run once the API is reachable."
    ),
}
EVIDENCE_LABELS = {
    "live_postings": "Live Adzuna postings",
    "mock_demonstration_data": "MOCK DEMONSTRATION DATA (synthetic postings)",
    "no_postings_found": "Live Adzuna API - no relevant postings found",
    "jobs_api_failed": "Live Adzuna API - all requests failed",
}


def _cell(text: str | None) -> str:
    return (text or "-").replace("|", "/").replace("\n", " ")


def render_markdown(brief: MarketBrief) -> str:
    notes = brief.run_notes
    lines: list[str] = [f"# Talent market brief: {brief.role}, {brief.location}", ""]
    if notes.evidence_status in STATUS_BANNERS:
        lines += [STATUS_BANNERS[notes.evidence_status], ""]
    outlook = brief.hiring_outlook
    lines += [
        f"**Hiring outlook: {outlook.label}** ({outlook.confidence} confidence) - {outlook.reason}",
        "",
        "## Summary",
        "",
        brief.summary,
        "",
        "## Insights",
        "",
    ]
    for index, insight in enumerate(brief.insights, start=1):
        examples = ", ".join(insight.example_posting_ids[:3]) or "-"
        lines += [
            f"{index}. **{insight.finding}**",
            f"   - Confidence: {insight.confidence} | Supporting postings: "
            f"{insight.supporting_postings} | Dimension: {insight.dimension}",
            f"   - {insight.explanation}",
            f"   - Evidence: fact {insight.fact_id}; calculation: {insight.basis} "
            f"Example postings: {examples}",
        ]
    rec = brief.recommendations
    lines += ["", "## Recommendations", "", f"- **Job title to advertise:** {rec.job_title}"]
    if rec.title_basis:
        lines.append(f"  - {rec.title_basis}")
    if rec.salary_band:
        band = rec.salary_band
        lines.append(
            f"- **Salary band:** {format_money(band.low, band.currency)} - "
            f"{format_money(band.high, band.currency)} per year ({band.currency}). {band.basis}"
        )
    else:
        lines.append(f"- **Salary band:** not recommended. {rec.salary_note or ''}".rstrip())
    if rec.top_skills_detail:
        lines.append(
            "- **Lead the job description with:** "
            + ", ".join(f"{s.skill} ({s.postings} postings)" for s in rec.top_skills_detail)
        )

    lines += [
        "",
        "## Run notes",
        "",
        f"- **Data source and mode:** {EVIDENCE_LABELS[notes.evidence_status]}",
        f"- **Reasoning model:** {notes.llm_mode}",
        f"- **Jobs API calls:** {notes.api_calls} made, {notes.api_errors} failed",
        f"- **Postings:** {notes.postings_fetched} fetched (including duplicates), "
        f"{notes.duplicates_removed} duplicates removed, {notes.irrelevant_filtered} "
        f"irrelevant titles filtered, **{notes.postings_analysed} analysed**",
        f"- **Search attempts:** {notes.search_attempts}"
        + (" (sample below target - findings are directional)" if notes.limited_sample else ""),
    ]
    if notes.questions_asked:
        lines.append("- **Questions asked:**")
        lines += [f"  - Q: {qa.question} - A: {qa.answer}" for qa in notes.questions_asked]
    else:
        lines.append("- **Questions asked:** none (the request was clear)")
    for title, items in (
        ("Broadening steps", notes.broadening_steps),
        ("Assumptions", notes.assumptions),
        ("Warnings", notes.warnings),
        ("Queries", notes.queries),
    ):
        if items:
            lines.append(f"- **{title}:**")
            lines += [f"  - {item}" for item in items]
    lines.append(f"- **Generated at:** {notes.generated_at.isoformat(timespec='seconds')}")

    if brief.sources:
        shown = brief.sources[:MAX_SOURCES_IN_MARKDOWN]
        lines += [
            "",
            f"## Posting evidence (newest {len(shown)} of {len(brief.sources)} analysed "
            "postings; full list in the JSON report)",
            "",
            "| Posting id | Title | Company | Posted | Annualised pay (midpoint) | Link |",
            "|---|---|---|---|---|---|",
        ]
        for posting in shown:
            posted = posting.created_at.date().isoformat() if posting.created_at else "-"
            pay = (
                format_money(posting.annual_salary_mid, posting.salary_currency)
                if posting.annual_salary_mid is not None and posting.salary_currency
                else "-"
            )
            lines.append(
                f"| {posting.posting_id} | {_cell(posting.title)} | {_cell(posting.company)} | "
                f"{posted} | {pay} | [open]({posting.url}) |"
            )
    return "\n".join(lines) + "\n"
