"""Confidence tags, hiring outlook rules, batching and demand statistics."""

import pytest

from app.analysis.batching import make_batches, reconcile_ids
from app.analysis.confidence import (
    cap_for_limited_sample,
    confidence_for_salary,
    confidence_for_share,
    confidence_for_volume,
)
from app.analysis.outlook import classify_outlook
from app.analysis.stats import compute_demand
from app.schemas.analysis import OutlookSignals
from tests.fixtures.fakes import NOW, make_posting


@pytest.mark.parametrize(
    "n, tag", [(0, "Low"), (14, "Low"), (15, "Medium"), (49, "Medium"), (50, "High")]
)
def test_volume_confidence(n, tag):
    assert confidence_for_volume(n) == tag


def test_share_and_salary_confidence():
    assert confidence_for_share(30, 200) == "High"
    assert confidence_for_share(30, 40) == "Medium"
    assert confidence_for_share(3, 200) == "Low"
    assert confidence_for_salary(40, 900, 1000, 1100) == "High"
    assert confidence_for_salary(40, 500, 1000, 1500) == "Medium"  # wide spread
    assert confidence_for_salary(5, 900, 1000, 1100) == "Low"
    assert cap_for_limited_sample("High", True) == "Medium"
    assert cap_for_limited_sample("Low", True) == "Low"


def signals(**kwargs) -> OutlookSignals:
    base = dict(
        relevant_postings=120,
        total_available=400,
        distinct_employers=30,
        fresh_share_7d=0.3,
        broadening_used=0,
        retrieval_errors=0,
    )
    return OutlookSignals(**{**base, **kwargs})


@pytest.mark.parametrize(
    "kwargs, label, rule",
    [
        ({}, "Competitive", "many_employers"),
        (
            {"total_available": 1500, "distinct_employers": 80, "fresh_share_7d": 0.5},
            "Hard to fill",
            "high_demand",
        ),
        (
            {"total_available": 60, "distinct_employers": 10, "relevant_postings": 60},
            "Favourable",
            "moderate_demand",
        ),
        (
            {"relevant_postings": 8, "broadening_used": 2, "total_available": 8},
            "Hard to fill",
            "thin_market",
        ),
        ({"relevant_postings": 0, "retrieval_errors": 3}, "Competitive", "no_data_api_errors"),
        (
            {"relevant_postings": 0, "broadening_used": 2},
            "Hard to fill",
            "no_postings_after_broadening",
        ),
    ],
)
def test_outlook_rules(kwargs, label, rule):
    decision = classify_outlook(signals(**kwargs), min_relevant=30)
    assert (decision.label, decision.rule) == (label, rule)
    assert "\n" not in decision.reason


def test_high_demand_reason_does_not_claim_candidate_supply():
    decision = classify_outlook(
        signals(total_available=1500, distinct_employers=80, fresh_share_7d=0.5),
        min_relevant=30,
    )
    assert "strong recent employer demand" in decision.reason
    assert "do not measure candidate supply" in decision.reason


def test_batches_cover_every_posting_exactly_once():
    items = list(range(230))
    batches = make_batches(items, 50)
    assert [len(b) for b in batches] == [50, 50, 50, 50, 30]
    assert sorted(x for b in batches for x in b) == items
    with pytest.raises(ValueError):
        make_batches(items, 0)


def test_reconcile_ids_reports_missing_and_unexpected():
    missing, unexpected = reconcile_ids(["a", "b", "c"], {"a": 1, "c": 1, "z": 1})
    assert missing == ["b"] and unexpected == ["z"]


def test_demand_statistics():
    postings = [
        make_posting(1, company="Acme", days_old=1),
        make_posting(2, company="Acme", days_old=10),
        make_posting(3, company="Beta", days_old=40),
        make_posting(4, company="").model_copy(update={"created_at": None}),
    ]
    demand = compute_demand(postings, NOW, 30, total_available=99)
    assert demand.relevant_postings == 4 and demand.undated == 1
    assert demand.posted_last_7_days == 1 and demand.posted_last_30_days == 2
    assert demand.distinct_employers == 2 and demand.employer_unknown == 1
    assert demand.top_employers[0].label == "Acme" and demand.top_employers[0].postings == 2
    assert demand.median_age_days == 10.0
