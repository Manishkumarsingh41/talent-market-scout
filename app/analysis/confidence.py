"""Confidence thresholds for insights.

High   - strong, consistent evidence across many postings; safe to share.
Medium - partial or mixed evidence; share with a caveat.
Low    - thin evidence; directional only.

The thresholds are deliberately simple so they can be explained in one sentence each.
"""

from __future__ import annotations

from app.schemas.brief import Confidence

VOLUME_HIGH = 50  # relevant postings behind a demand claim
VOLUME_MEDIUM = 15
SHARE_SUPPORT_HIGH = 25  # postings behind a skill/employer claim...
SHARE_BASE_HIGH = 50  # ...out of at least this many analysed postings
SHARE_SUPPORT_MEDIUM = 8
SALARY_HIGH = 30  # postings with published pay
SALARY_MEDIUM = 10
SALARY_MAX_SPREAD_HIGH = 0.8  # (P75 - P25) / median


def confidence_for_volume(postings: int) -> Confidence:
    if postings >= VOLUME_HIGH:
        return "High"
    if postings >= VOLUME_MEDIUM:
        return "Medium"
    return "Low"


def confidence_for_share(support: int, base: int) -> Confidence:
    if support >= SHARE_SUPPORT_HIGH and base >= SHARE_BASE_HIGH:
        return "High"
    if support >= SHARE_SUPPORT_MEDIUM and base >= VOLUME_MEDIUM:
        return "Medium"
    return "Low"


def confidence_for_salary(
    sample: int, p25: float | None, median: float | None, p75: float | None
) -> Confidence:
    if sample < SALARY_MEDIUM or median in (None, 0) or p25 is None or p75 is None:
        return "Low"
    spread = (p75 - p25) / median
    if sample >= SALARY_HIGH and spread <= SALARY_MAX_SPREAD_HIGH:
        return "High"
    return "Medium"


def cap_for_limited_sample(confidence: Confidence, limited_sample: bool) -> Confidence:
    """A sample below the minimum target never yields a High tag."""
    if limited_sample and confidence == "High":
        return "Medium"
    return confidence
