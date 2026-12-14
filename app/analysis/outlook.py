"""Rule-based hiring outlook.

Job ads only describe the demand side of the market, so the classification is a
demand-pressure proxy. It is computed in code so the same evidence always gives the
same label; the LLM only rewrites the one-line reason.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.analysis.confidence import confidence_for_volume
from app.schemas.analysis import OutlookSignals
from app.schemas.brief import Confidence, OutlookLabel

HIGH_DEMAND_ADS = 1000
HIGH_DEMAND_EMPLOYERS = 60
HIGH_DEMAND_FRESH_SHARE = 0.4
COMPETITIVE_ADS = 150
COMPETITIVE_EMPLOYERS = 25


@dataclass(frozen=True)
class OutlookDecision:
    label: OutlookLabel
    reason: str
    confidence: Confidence
    rule: str


def classify_outlook(signals: OutlookSignals, min_relevant: int) -> OutlookDecision:
    n = signals.relevant_postings
    employers = signals.distinct_employers
    # The API total covers only the main title; the deduplicated count can be larger when
    # adjacent titles were searched, so use whichever is bigger.
    volume = max(signals.total_available or 0, n)
    fresh_pct = round((signals.fresh_share_7d or 0) * 100)
    volume_confidence = confidence_for_volume(n)

    if n == 0:
        if signals.retrieval_errors:
            return OutlookDecision(
                "Competitive",
                "No postings could be retrieved because the jobs API failed, so this neutral "
                "label is a placeholder, not evidence.",
                "Low",
                "no_data_api_errors",
            )
        return OutlookDecision(
            "Hard to fill",
            "No matching postings were found even after broadening, which suggests a niche "
            "role with a very small local market.",
            "Low",
            "no_postings_after_broadening",
        )
    if n < min_relevant and signals.broadening_used:
        return OutlookDecision(
            "Hard to fill",
            f"Only {n} relevant postings surfaced even after broadening the search, which "
            "points to a niche, thinly supplied market.",
            "Low",
            "thin_market",
        )
    if (
        volume >= HIGH_DEMAND_ADS
        and employers >= HIGH_DEMAND_EMPLOYERS
        and (signals.fresh_share_7d or 0) >= HIGH_DEMAND_FRESH_SHARE
    ):
        return OutlookDecision(
            "Hard to fill",
            f"{volume} matching ads from {employers} employers, with {fresh_pct}% posted in the "
            "last 7 days, indicate strong recent employer demand; job ads do not measure "
            "candidate supply.",
            volume_confidence,
            "high_demand",
        )
    if volume >= COMPETITIVE_ADS or employers >= COMPETITIVE_EMPLOYERS:
        return OutlookDecision(
            "Competitive",
            f"{volume} matching ads across {employers} employers means candidates have options, "
            "so pay and ad quality will decide who hires.",
            volume_confidence,
            "many_employers",
        )
    return OutlookDecision(
        "Favourable",
        f"Moderate demand ({volume} matching ads from {employers} employers) means standard "
        "pay should attract enough applicants.",
        volume_confidence,
        "moderate_demand",
    )
