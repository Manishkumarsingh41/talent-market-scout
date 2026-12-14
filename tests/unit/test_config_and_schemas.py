import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import ConfigurationError
from app.graph.checkpoint import build_serializer
from app.graph.state import merge_annotations
from app.schemas import all_models
from app.schemas.analysis import PostingAnnotation
from app.schemas.brief import HiringOutlook, Insight, SalaryBand
from app.schemas.request import HiringRequest, RunOptions
from app.schemas.search import SearchPlan


def _settings(**kwargs) -> Settings:
    base = dict(_env_file=None, adzuna_app_id=None, adzuna_app_key=None, google_api_key=None)
    return Settings(**{**base, **kwargs})


def test_auto_modes_fall_back_to_mock_and_offline_without_credentials():
    settings = _settings(jobs_mode="auto", llm_provider="auto")
    assert settings.resolved_jobs_mode == "mock"
    assert settings.resolved_llm_provider == "offline"


def test_auto_modes_use_live_services_when_credentials_exist():
    settings = _settings(adzuna_app_id="id", adzuna_app_key="key", google_api_key="g")
    assert settings.resolved_jobs_mode == "live"
    assert settings.resolved_llm_provider == "google_genai"


@pytest.mark.parametrize(
    "kwargs, missing",
    [
        ({"jobs_mode": "live"}, "ADZUNA_APP_ID"),
        ({"llm_provider": "google_genai"}, "GOOGLE_API_KEY"),
        ({"llm_provider": "openai"}, "OPENAI_API_KEY"),
    ],
)
def test_explicit_modes_without_credentials_fail_with_a_clear_message(kwargs, missing):
    with pytest.raises(ConfigurationError, match=missing):
        _settings(**kwargs).validate_runtime()


def test_api_auth_requires_a_token_when_enabled():
    with pytest.raises(ConfigurationError, match="API_ACCESS_TOKEN"):
        _settings(require_api_auth=True).validate_runtime()


def test_public_summary_never_contains_secrets():
    settings = _settings(
        adzuna_app_id="my-id", adzuna_app_key="super-secret-key", google_api_key="google-secret"
    )
    text = str(settings.public_summary())
    assert "super-secret-key" not in text and "google-secret" not in text


def test_fx_rates_are_validated():
    assert _settings(fx_rates={"inr_usd": 0.012}).fx_rates == {"INR_USD": 0.012}
    with pytest.raises(ValidationError):
        _settings(fx_rates={"INRUSD": 0.012})


def test_hiring_request_normalises_fields():
    request = HiringRequest(
        raw_text="  Data   Analyst ",
        role=" Data  Analyst ",
        location="Bangalore",
        currency="inr",
        country_code=" IN ",
    )
    assert request.role == "Data Analyst"
    assert request.currency == "INR" and request.country_code == "in"
    with pytest.raises(ValidationError):
        HiringRequest(raw_text="x", role="Analyst", location="X", currency="rupees")


def test_run_options_bounds():
    with pytest.raises(ValidationError):
        RunOptions(target_postings=5)


def test_search_plan_deduplicates_titles():
    plan = SearchPlan(
        country_code="IN",
        location_label="Bangalore, India",
        currency="INR",
        title_variants=["Data Analyst", "data  analyst", "BI Analyst"],
    )
    assert plan.title_variants == ["Data Analyst", "BI Analyst"]
    assert plan.country_code == "in"


def test_brief_models_reject_invalid_values():
    with pytest.raises(ValidationError):
        HiringOutlook(label="Easy", reason="Lots of candidates.", confidence="High")
    with pytest.raises(ValidationError):
        HiringOutlook(label="Competitive", reason="line one\nline two", confidence="High")
    with pytest.raises(ValidationError):
        SalaryBand(currency="INR", low=10, high=5, basis="x")
    with pytest.raises(ValidationError):
        Insight(
            dimension="demand",
            finding="A finding",
            confidence="Certain",
            supporting_postings=3,
            explanation="Because.",
            fact_id="F1",
        )
    with pytest.raises(ValidationError):
        Insight(
            dimension="demand",
            finding="A finding",
            confidence="High",
            supporting_postings=-1,
            explanation="Because.",
            fact_id="F1",
        )


def test_merge_annotations_is_keyed_by_posting_id():
    a = {"p1": PostingAnnotation(posting_id="p1", skills=["SQL"], method="lexicon")}
    b = {
        "p1": PostingAnnotation(posting_id="p1", skills=["SQL"], method="llm"),
        "p2": PostingAnnotation(posting_id="p2", skills=[], method="lexicon"),
    }
    merged = merge_annotations(a, b)
    assert sorted(merged) == ["p1", "p2"]


def test_serializer_round_trips_state_models():
    serde = build_serializer()
    request = HiringRequest(
        raw_text="Data Analyst, Bangalore", role="Data Analyst", location="Bangalore"
    )
    restored = serde.loads_typed(serde.dumps_typed(request))
    assert restored == request
    names = {m.__name__ for m in all_models()}
    assert {"HiringRequest", "SearchPlan", "JobPosting", "MarketStats", "MarketBrief"} <= names
