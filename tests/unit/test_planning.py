import pytest

from app.agents.planning import broaden_plan, draft_plan, merge_titles, rule_title_suggestions
from app.schemas.request import HiringRequest
from app.schemas.search import TitleSuggestions


def city_request() -> HiringRequest:
    return HiringRequest(
        raw_text="Data Analyst, Bangalore",
        role="Data Analyst",
        location="Bangalore",
        country_code="in",
        region="Karnataka",
        location_scope="city",
        location_confirmed=True,
    )


def test_rule_suggestions_for_known_role():
    suggestion = rule_title_suggestions("Data Analyst")
    assert suggestion.primary_titles[0] == "Data Analyst"
    assert "Business Intelligence Analyst" in suggestion.primary_titles


def test_merge_titles_keeps_role_first_dedupes_and_caps():
    llm = TitleSuggestions(
        primary_titles=[
            "data analyst",
            "Analyst, Data",
            "BI Analyst",
            "Reporting Analyst",
            "Insights Analyst",
        ],
        fallback_titles=["BI Analyst", "Product Analyst", "x" * 70],
    )
    primary, fallback = merge_titles("Data Analyst", llm)
    assert primary[0] == "Data Analyst"
    assert len(primary) <= 4 and len({p.lower() for p in primary}) == len(primary)
    assert "BI Analyst" not in fallback  # already a primary title
    assert all(len(t) <= 60 for t in fallback)


def test_draft_plan_for_city_and_country():
    plan = draft_plan(city_request(), ["Data Analyst"], ["MIS Analyst"], 30, 250)
    assert plan.location == "Bangalore" and plan.currency == "INR"
    country = city_request().model_copy(update={"location": "India", "location_scope": "country"})
    assert draft_plan(country, ["Data Analyst"], [], 30, 250).location is None


def test_draft_plan_requires_country():
    with pytest.raises(ValueError):
        draft_plan(city_request().model_copy(update={"country_code": None}), ["X"], [], 30, 50)


def test_broadening_ladder():
    plan = draft_plan(city_request(), ["Data Analyst"], ["MIS Analyst"], 30, 250)
    first, steps1 = broaden_plan(plan, 1, "Karnataka")
    assert first.max_days_old == 60 and "MIS Analyst" in first.title_variants
    assert first.location == "Bangalore"
    second, _ = broaden_plan(first, 2, "Karnataka")
    assert second.location == "Karnataka" and second.max_days_old == 120
    assert len(second.broadening_steps) == 2
    from_region, _ = broaden_plan(second, 2, "Karnataka")
    assert from_region.location is None and from_region.location_label == "India"
