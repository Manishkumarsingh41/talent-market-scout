"""Facts, deterministic drafts, brief assembly and validation.

Flow: MarketStats -> facts (numbers formatted once, here) -> draft (LLM or template)
-> validation (fact ids exist, every number in the prose appears in a fact, required
dimensions covered) -> MarketBrief with counts and confidence attached from facts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import datetime

from app.analysis.confidence import (
    cap_for_limited_sample,
    confidence_for_salary,
    confidence_for_share,
    confidence_for_volume,
)
from app.analysis.dedupe import core_tokens, title_seniority
from app.analysis.outlook import OutlookDecision
from app.analysis.salary import format_money
from app.schemas.analysis import MarketStats
from app.schemas.brief import (
    BriefDraft,
    Fact,
    HiringOutlook,
    Insight,
    InsightDraft,
    MarketBrief,
    QuestionAnswer,
    Recommendations,
    RecommendedSkill,
    RunNotes,
    SalaryBand,
    SourcePosting,
)
from app.schemas.postings import JobPosting
from app.schemas.request import HiringRequest
from app.schemas.search import SearchPlan

MIN_SALARY_SAMPLE_FOR_BAND = 5
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹$£€'\"(])")


def _pct(value: float) -> str:
    return f"{round(value * 100)}%"


def build_facts(
    stats: MarketStats,
    plan: SearchPlan,
    *,
    duplicates_removed: int,
    search_attempts: int,
    min_relevant: int,
    data_source: str,
) -> list[Fact]:
    """Turn statistics into citable facts. Each fact records the posting count behind it,
    a confidence tag, a calculation reference (`basis`) and example posting ids."""
    facts: list[Fact] = []
    demand, pay, skills = stats.demand, stats.compensation, stats.skills
    n = demand.relevant_postings
    ids = stats.analysed_posting_ids

    def add(
        dimension: str,
        statement: str,
        support: int,
        confidence: str,
        explanation: str,
        basis: str,
        examples: Sequence[str] = (),
    ) -> None:
        facts.append(
            Fact(
                id=f"F{len(facts) + 1}",
                dimension=dimension,
                statement=statement,
                supporting_postings=support,
                confidence=cap_for_limited_sample(confidence, stats.limited_sample),  # type: ignore[arg-type]
                explanation=explanation,
                basis=basis,
                example_posting_ids=list(examples)[:5],
            )
        )

    source_name = "Adzuna" if data_source == "adzuna" else "the demo jobs source"
    volume = (
        f"{n} relevant postings from the last {plan.max_days_old} days remained after "
        f"removing {duplicates_removed} duplicates"
    )
    if demand.total_available is not None:
        volume += (
            f"; {source_name} reported {demand.total_available} matching ads for "
            f"'{plan.title_variants[0]}'"
        )
    add(
        "demand",
        volume + ".",
        n,
        confidence_for_volume(n),
        f"Shows how much live demand there is for this profile in {plan.location_label}.",
        "Count of fetched postings left after removing duplicate ids and re-posts and "
        "dropping titles that do not match a searched title variant; the API total is the "
        "'count' field of the main title's search (not deduplicated).",
        ids[:3],
    )

    if stats.limited_sample:
        add(
            "sample",
            f"Only {n} relevant postings were found after {search_attempts} search "
            f"attempts, below the target of {min_relevant}.",
            n,
            "Low",
            "Treat the figures in this brief as directional, not as a picture of the whole market.",
            "Relevant postings compared with MIN_RELEVANT_POSTINGS after the broadening retries.",
        )
    if n == 0:
        return facts

    # Facts are created in the order a reader needs them; the template uses the first 8.
    disclosed = pay.sample_size + pay.outliers_excluded
    if pay.sample_size and pay.median is not None and pay.p25 is not None and pay.p75 is not None:
        add(
            "compensation",
            f"Median advertised pay is {format_money(pay.median, pay.currency)} "
            f"per year, with the middle 50% between {format_money(pay.p25, pay.currency)} and "
            f"{format_money(pay.p75, pay.currency)} ({pay.sample_size} postings with published "
            "pay).",
            pay.sample_size,
            confidence_for_salary(pay.sample_size, pay.p25, pay.median, pay.p75),
            "A band inside this range is in line with what competing employers advertise.",
            f"Median and 25th/75th percentiles of annualised pay midpoints ({pay.currency}) over "
            "postings with employer-published pay; estimated salaries and 3x-IQR outliers "
            "excluded (see compensation notes).",
            [p.posting_id for p in pay.points[:3]],
        )
    estimated = (
        f"; {pay.predicted_excluded} more show only an estimated salary"
        if pay.predicted_excluded
        else ""
    )
    add(
        "compensation",
        f"{_pct(pay.disclosure_rate)} of postings publish pay ({disclosed} of {n}){estimated}.",
        n,
        confidence_for_volume(n),
        "Most competitors publish pay, so an ad without a band will look weaker."
        if pay.disclosure_rate >= 0.5
        else "Publishing a salary band can make the ad stand out, since most competitors do not.",
        "Postings with an employer-published salary divided by relevant postings.",
        [p.posting_id for p in pay.points[:3]],
    )

    if skills.top_skills:
        top5 = skills.top_skills[:5]
        add(
            "skills",
            "The most requested skills are "
            + ", ".join(f"{k.skill} ({k.postings} postings)" for k in top5)
            + ".",
            top5[0].postings,
            confidence_for_share(top5[0].postings, n),
            "These should lead the job description and the screening criteria.",
            "Number of postings that mention each skill, counted once per posting, with "
            "spelling variants merged.",
            top5[0].example_posting_ids,
        )
        lead = skills.top_skills[0]
        add(
            "skills",
            f"{lead.skill} appears in {_pct(lead.share)} of postings ({lead.postings} of {n}).",
            lead.postings,
            confidence_for_share(lead.postings, n),
            f"{lead.skill} is effectively a baseline requirement for this role.",
            f"Postings mentioning {lead.skill} divided by relevant postings.",
            lead.example_posting_ids,
        )

    if demand.top_employers:
        named = n - demand.employer_unknown
        top = ", ".join(f"{e.label} ({e.postings})" for e in demand.top_employers[:3])
        add(
            "demand",
            f"{demand.distinct_employers} employers are hiring; the most active are {top}.",
            named,
            confidence_for_volume(named),
            "These are the employers the client competes with for the same candidates.",
            "Distinct non-empty employer names among relevant postings, with postings per "
            "employer.",
            demand.top_employers[0].example_posting_ids,
        )
    dated = n - demand.undated
    if dated and demand.median_age_days is not None:
        add(
            "demand",
            f"{_pct(demand.posted_last_7_days / dated)} of dated postings were "
            f"published in the last 7 days (median age {demand.median_age_days:g} days).",
            dated,
            confidence_for_volume(dated),
            "Fresh ads mean employers are hiring now rather than leaving old ads up.",
            "Share of postings with a creation date at most 7 days before the run; median of "
            "posting ages in days.",
            ids[:3],
        )
    if demand.top_titles:
        title = demand.top_titles[0]
        add(
            "demand",
            f"The most common advertised title is '{title.label}' ({title.postings} "
            f"postings, {_pct(title.share)}).",
            title.postings,
            confidence_for_share(title.postings, n),
            "Using the title candidates already search for improves ad visibility.",
            "Most frequent exact job title among relevant postings.",
            title.example_posting_ids,
        )
    tier_two = skills.top_skills[5:9]
    if tier_two:
        add(
            "skills",
            "Also frequently requested: "
            + ", ".join(f"{k.skill} ({k.postings})" for k in tier_two)
            + ".",
            tier_two[0].postings,
            confidence_for_share(tier_two[0].postings, n),
            "Good nice-to-have skills that widen the candidate pool if made optional.",
            "Number of postings that mention each skill (ranks 6-9).",
            tier_two[0].example_posting_ids,
        )
    return facts


def recommend_title(stats: MarketStats, request: HiringRequest) -> str:
    wanted = core_tokens(request.role)
    candidate = request.role
    for item in stats.demand.top_titles:
        if wanted <= core_tokens(item.label) and title_seniority(item.label) is None:
            candidate = item.label
            break
    if request.seniority not in ("any", "mid") and title_seniority(candidate) is None:
        candidate = f"{request.seniority.title()} {candidate}"
    return candidate


def title_basis(title: str, stats: MarketStats, request: HiringRequest) -> str:
    """Explain where the recommended title comes from, with its posting count if counted."""
    wanted = core_tokens(title)
    for item in stats.demand.top_titles:
        if core_tokens(item.label) == wanted:
            return (
                f"Advertised as '{item.label}' in {item.postings} of "
                f"{stats.demand.relevant_postings} relevant postings."
            )
    if stats.demand.top_titles:
        top = stats.demand.top_titles[0]
        return (
            f"Closest to the requested role '{request.role}'; the most common advertised "
            f"title was '{top.label}' ({top.postings} postings)."
        )
    return f"No postings to compare; using the requested role '{request.role}'."


def template_draft(
    facts: Sequence[Fact],
    stats: MarketStats,
    request: HiringRequest,
    plan: SearchPlan,
    decision: OutlookDecision,
    data_source: str,
) -> BriefDraft:
    """Deterministic brief used offline and as the fallback when LLM output fails validation."""
    demand, pay, skills = stats.demand, stats.compensation, stats.skills
    n = demand.relevant_postings
    lead_in = "Using demo (mock) data, " if data_source == "mock" else ""
    if n == 0:
        reason = (
            "The jobs API returned errors, so there is no market evidence in this brief."
            if stats.signals.retrieval_errors
            else "The search was broadened without results, which suggests a niche role or "
            "a very small local market."
        )
        summary = f"{lead_in}no relevant {request.role} postings were found in {plan.location_label}. {reason}"
    else:
        sentences = [
            f"{lead_in}{n} relevant {request.role} postings were found in "
            f"{plan.location_label} over the last {plan.max_days_old} days, from "
            f"{demand.distinct_employers} employers."
        ]
        if pay.sample_size and pay.median is not None:
            sentences.append(
                f"Median advertised pay is {format_money(pay.median, pay.currency)} per year "
                f"({format_money(pay.p25 or 0, pay.currency)} to "
                f"{format_money(pay.p75 or 0, pay.currency)} for the middle 50%), and "
                f"{_pct(pay.disclosure_rate)} of postings publish pay."
            )
        else:
            sentences.append(
                f"Only {_pct(pay.disclosure_rate)} of postings publish usable pay, "
                "so no reliable salary range could be computed."
            )
        if stats.limited_sample:
            sentences.append("The sample is small, so treat these figures as directional.")
        elif skills.top_skills:
            names = [k.skill for k in skills.top_skills[:3]]
            joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
            sentences.append(f"Employers most often ask for {joined}.")
        summary = " ".join(sentences)
    summary = summary[0].upper() + summary[1:]

    insights = [
        InsightDraft(fact_id=f.id, finding=f.statement, explanation=f.explanation)
        for f in facts[:8]
    ]
    return BriefDraft(
        summary=summary,
        insights=insights,
        recommended_title=recommend_title(stats, request),
        outlook_reason=decision.reason,
    )


def numbers_in(text: str) -> set[float]:
    values: set[float] = set()
    for token in _NUMBER.findall(text):
        try:
            values.add(float(token.replace(",", "").rstrip(".")))
        except ValueError:
            continue
    return values


def allowed_numbers(facts: Iterable[Fact], extra_text: Iterable[str]) -> set[float]:
    allowed = {float(i) for i in range(0, 11)}
    for fact in facts:
        allowed |= numbers_in(fact.statement)
    for text in extra_text:
        allowed |= numbers_in(text)
    return allowed


def validate_draft(
    draft: BriefDraft, facts: Sequence[Fact], allowed: set[float], title_pool: Iterable[str]
) -> list[str]:
    errors: list[str] = []
    by_id = {f.id: f for f in facts}
    used = [i.fact_id for i in draft.insights]
    unknown = [fid for fid in used if fid not in by_id]
    if unknown:
        errors.append(f"insights reference unknown fact ids: {unknown}")
    if len(set(used)) != len(used):
        errors.append("each fact may be used by at most one insight")
    needed = min(3, len(facts))
    if len(draft.insights) < needed:
        errors.append(f"at least {needed} insights are required")
    if len(draft.insights) > 8:
        errors.append("at most 8 insights are allowed")
    covered = {by_id[fid].dimension for fid in used if fid in by_id}
    for dimension in ("demand", "compensation", "skills", "sample"):
        if any(f.dimension == dimension for f in facts) and dimension not in covered:
            errors.append(f"no insight covers the '{dimension}' facts")
    sentences = [s for s in _SENTENCE_SPLIT.split(draft.summary.strip()) if s]
    if not 1 <= len(sentences) <= 3:
        errors.append(f"summary must be 2-3 sentences (got {len(sentences)})")
    if "\n" in draft.outlook_reason.strip() or len(draft.outlook_reason) > 260:
        errors.append("outlook_reason must be one line under 260 characters")
    texts = [
        draft.summary,
        draft.outlook_reason,
        *(i.finding for i in draft.insights),
        *(i.explanation for i in draft.insights),
    ]
    invented = sorted({n for text in texts for n in numbers_in(text)} - allowed)
    if invented:
        shown = ", ".join(f"{v:g}" for v in invented[:8])
        errors.append(f"numbers not present in the facts: {shown}")
    pool_tokens = set().union(*(core_tokens(t) for t in title_pool))
    if not core_tokens(draft.recommended_title) & pool_tokens:
        errors.append("recommended_title does not match the role or any advertised title")
    return errors


def assemble_brief(
    *,
    draft: BriefDraft,
    facts: Sequence[Fact],
    stats: MarketStats,
    decision: OutlookDecision,
    request: HiringRequest,
    plan: SearchPlan,
    run_notes: RunNotes,
    postings: Sequence[JobPosting],
) -> MarketBrief:
    by_id = {f.id: f for f in facts}
    insights = [
        Insight(
            dimension=by_id[d.fact_id].dimension,
            finding=d.finding.strip(),
            confidence=by_id[d.fact_id].confidence,
            supporting_postings=by_id[d.fact_id].supporting_postings,
            explanation=d.explanation.strip(),
            fact_id=d.fact_id,
            basis=by_id[d.fact_id].basis,
            example_posting_ids=by_id[d.fact_id].example_posting_ids,
        )
        for d in draft.insights
    ]
    pay = stats.compensation
    band = None
    note = None
    if (
        pay.sample_size >= MIN_SALARY_SAMPLE_FOR_BAND
        and pay.p25 is not None
        and pay.p75 is not None
    ):
        band = SalaryBand(
            currency=pay.currency,
            low=pay.p25,
            high=pay.p75,
            basis=f"Middle 50% of {pay.sample_size} postings with published pay, annualised.",
        )
    else:
        note = (
            f"Only {pay.sample_size} postings publish usable pay, too few to recommend a "
            "band; benchmark with the client's internal data."
        )
    mids = {p.posting_id: p.annual_mid for p in pay.points}
    return MarketBrief(
        role=request.role,
        location=plan.location_label,
        headline=f"{request.headline()} — talent market brief",
        summary=draft.summary.strip(),
        insights=insights,
        recommendations=Recommendations(
            job_title=draft.recommended_title.strip(),
            title_basis=title_basis(draft.recommended_title, stats, request),
            salary_band=band,
            salary_note=note,
            top_skills=[k.skill for k in stats.skills.top_skills[:5]],
            top_skills_detail=[
                RecommendedSkill(skill=k.skill, postings=k.postings, share=k.share)
                for k in stats.skills.top_skills[:5]
            ],
        ),
        hiring_outlook=HiringOutlook(
            label=decision.label, reason=draft.outlook_reason, confidence=decision.confidence
        ),
        run_notes=run_notes,
        sources=[
            SourcePosting(
                posting_id=p.posting_id,
                title=p.title,
                company=p.company,
                location=p.location,
                url=p.url,
                created_at=p.created_at,
                annual_salary_mid=mids.get(p.posting_id),
                salary_currency=pay.currency if p.posting_id in mids else None,
            )
            for p in postings
        ],
    )


def evidence_status(data_source: str, analysed: int, api_calls: int, api_errors: int) -> str:
    """Classify what the brief rests on. Only live postings count as market evidence."""
    if data_source == "mock":
        return "mock_demonstration_data"
    if analysed:
        return "live_postings"
    if api_calls and api_errors == api_calls:
        return "jobs_api_failed"
    return "no_postings_found"


def build_run_notes(
    *,
    data_source: str,
    llm_mode: str,
    clarifications: Sequence,
    fetched: int,
    duplicates_removed: int,
    irrelevant: int,
    analysed: int,
    search_attempts: int,
    plan: SearchPlan,
    query_log: Sequence,
    assumptions: Sequence[str],
    warnings: Sequence[str],
    limited_sample: bool,
    generated_at: datetime,
) -> RunNotes:
    grouped: dict[tuple[int, str, str | None], list] = {}
    for record in query_log:
        grouped.setdefault((record.attempt, record.title, record.location), []).append(record)
    queries = []
    for (attempt, title, location), records in grouped.items():
        pages = sorted(r.page for r in records)
        ok = [r for r in records if r.status in ("ok", "empty")]
        total = max((r.total_available or 0) for r in ok) if ok else None
        errors = [r.error for r in records if r.status in ("error", "rejected") and r.error]
        page_text = f"page {pages[0]}" if len(pages) == 1 else f"pages {pages[0]}-{pages[-1]}"
        line = (
            f"Attempt {attempt + 1}: '{title}' in {location or 'whole country'} "
            f"({page_text}, last {records[-1].max_days_old} days)"
        )
        line += f" - {total} matching ads" if total is not None else ""
        line += f" - errors: {'; '.join(sorted(set(errors)))}" if errors else ""
        queries.append(line)
    executed = [r for r in query_log if r.status in ("ok", "empty", "error")]
    errors = sum(r.status == "error" for r in executed)
    return RunNotes(
        data_source=data_source,  # type: ignore[arg-type]
        is_demo_data=data_source == "mock",
        evidence_status=evidence_status(data_source, analysed, len(executed), errors),
        api_calls=len(executed),
        api_errors=errors,
        llm_mode=llm_mode,
        questions_asked=[
            QuestionAnswer(question=c.question, answer=c.answer) for c in clarifications
        ],
        postings_fetched=fetched,
        duplicates_removed=duplicates_removed,
        irrelevant_filtered=irrelevant,
        postings_analysed=analysed,
        search_attempts=search_attempts,
        broadening_steps=list(plan.broadening_steps),
        queries=queries,
        assumptions=list(dict.fromkeys(assumptions)),
        warnings=list(dict.fromkeys(warnings)),
        limited_sample=limited_sample,
        generated_at=generated_at,
    )
