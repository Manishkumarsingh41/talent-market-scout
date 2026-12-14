from datetime import UTC, datetime

import pytest

from app.agents.reasoner import lexicon_annotations
from app.analysis.outlook import classify_outlook
from app.analysis.stats import build_market_stats
from app.schemas.brief import BriefDraft, InsightDraft
from app.schemas.postings import SalaryInfo
from app.schemas.request import HiringRequest
from app.schemas.search import SearchPlan
from app.services.brief_builder import (
    allowed_numbers,
    assemble_brief,
    build_facts,
    build_run_notes,
    template_draft,
    validate_draft,
)
from app.services.markdown import render_markdown
from tests.fixtures.fakes import NOW, make_posting

PLAN = SearchPlan(
    country_code="in",
    location="Bangalore",
    location_label="Bangalore, India",
    title_variants=["Data Analyst"],
    currency="INR",
)
REQUEST = HiringRequest(
    raw_text="Data Analyst, Bangalore", role="Data Analyst", location="Bangalore", country_code="in"
)


@pytest.fixture
def scenario():
    postings = [
        make_posting(
            i,
            company=f"Co {i % 9}",
            days_old=i % 20,
            description="SQL, Excel and Power BI. Python a plus.",
            salary=SalaryInfo(
                min_amount=800_000 + i * 5000, max_amount=1_000_000 + i * 5000, currency="INR"
            )
            if i % 2
            else None,
        )
        for i in range(60)
    ]
    stats = build_market_stats(
        postings=postings,
        annotations=lexicon_annotations(postings),
        batch_reports=[],
        now=NOW,
        window_days=30,
        total_available=300,
        market_currency="INR",
        requested_currency=None,
        fx_rates={},
        broadening_used=0,
        retrieval_errors=0,
        min_relevant=30,
    )
    facts = build_facts(
        stats, PLAN, duplicates_removed=4, search_attempts=1, min_relevant=30, data_source="adzuna"
    )
    decision = classify_outlook(stats.signals, 30)
    return postings, stats, facts, decision


def allowed(facts, decision):
    return allowed_numbers(facts, [decision.reason])


def test_facts_cover_all_three_dimensions(scenario):
    _, _, facts, _ = scenario
    assert {f.dimension for f in facts} >= {"demand", "compensation", "skills"}
    assert facts[0].supporting_postings == 60


def test_template_draft_passes_validation(scenario):
    _, stats, facts, decision = scenario
    draft = template_draft(facts, stats, REQUEST, PLAN, decision, "adzuna")
    assert validate_draft(draft, facts, allowed(facts, decision), ["Data Analyst"]) == []


def _draft(facts, **overrides):
    base = dict(
        summary="Demand is solid. Pay is in line. SQL leads.",
        insights=[
            InsightDraft(fact_id=f.id, finding=f.statement, explanation="Why it matters.")
            for f in facts[:6]
        ],
        recommended_title="Data Analyst",
        outlook_reason="Many employers are hiring.",
    )
    return BriefDraft(**{**base, **overrides})


def test_validation_catches_invented_numbers(scenario):
    _, _, facts, decision = scenario
    draft = _draft(facts, summary="Demand is solid with 987 openings. Pay is fine.")
    errors = validate_draft(draft, facts, allowed(facts, decision), ["Data Analyst"])
    assert any("987" in e for e in errors)


def test_validation_catches_bad_structure(scenario):
    _, _, facts, decision = scenario
    bad_ids = _draft(
        facts, insights=[InsightDraft(fact_id="F99", finding="x x x x x", explanation="y y y y y")]
    )
    errors = validate_draft(bad_ids, facts, allowed(facts, decision), ["Data Analyst"])
    assert any("unknown fact ids" in e for e in errors)
    assert any("at least" in e for e in errors)
    demand_only = _draft(
        facts,
        insights=[
            InsightDraft(fact_id=f.id, finding=f.statement, explanation="ok ok")
            for f in facts
            if f.dimension == "demand"
        ],
    )
    errors = validate_draft(demand_only, facts, allowed(facts, decision), ["Data Analyst"])
    assert any("compensation" in e for e in errors)
    long_summary = _draft(facts, summary="One. Two. Three. Four.")
    assert validate_draft(long_summary, facts, allowed(facts, decision), ["Data Analyst"])
    wrong_title = _draft(facts, recommended_title="Chief Happiness Officer")
    assert any(
        "recommended_title" in e
        for e in validate_draft(wrong_title, facts, allowed(facts, decision), ["Data Analyst"])
    )


def test_assembled_brief_takes_counts_from_facts_not_from_the_draft(scenario):
    postings, stats, facts, decision = scenario
    draft = _draft(facts)
    notes = build_run_notes(
        data_source="mock",
        llm_mode="offline",
        clarifications=[],
        fetched=70,
        duplicates_removed=4,
        irrelevant=6,
        analysed=60,
        search_attempts=1,
        plan=PLAN,
        query_log=[],
        assumptions=[],
        warnings=[],
        limited_sample=False,
        generated_at=datetime(2026, 12, 12, tzinfo=UTC),
    )
    brief = assemble_brief(
        draft=draft,
        facts=facts,
        stats=stats,
        decision=decision,
        request=REQUEST,
        plan=PLAN,
        run_notes=notes,
        postings=postings,
    )
    by_id = {f.id: f for f in facts}
    for insight in brief.insights:
        assert insight.supporting_postings == by_id[insight.fact_id].supporting_postings
        assert insight.confidence == by_id[insight.fact_id].confidence
        assert insight.supporting_postings <= 60
    assert brief.recommendations.salary_band.low == stats.compensation.p25
    assert len(brief.sources) == 60
    markdown = render_markdown(brief)
    assert "MOCK DEMONSTRATION DATA" in markdown and "## Run notes" in markdown
    assert all(i.basis for i in brief.insights)
    assert (
        brief.recommendations.top_skills_detail[0].postings == stats.skills.top_skills[0].postings
    )
    assert "Data Analyst" in brief.recommendations.title_basis


def test_limited_sample_adds_low_confidence_fact():
    postings = [make_posting(i) for i in range(5)]
    stats = build_market_stats(
        postings=postings,
        annotations=lexicon_annotations(postings),
        batch_reports=[],
        now=NOW,
        window_days=30,
        total_available=5,
        market_currency="INR",
        requested_currency=None,
        fx_rates={},
        broadening_used=2,
        retrieval_errors=0,
        min_relevant=30,
    )
    facts = build_facts(
        stats, PLAN, duplicates_removed=0, search_attempts=3, min_relevant=30, data_source="adzuna"
    )
    sample = [f for f in facts if f.dimension == "sample"]
    assert sample and sample[0].confidence == "Low"
    assert all(f.confidence != "High" for f in facts)
