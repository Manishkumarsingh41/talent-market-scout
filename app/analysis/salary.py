"""Salary normalisation and statistics.

Rules (also documented in the README):
* Only employer-published pay is used. Adzuna's estimated salaries
  (`salary_is_predicted = 1`) are counted separately and excluded.
* Every figure is converted to an annual amount: hourly x 2080, daily x 260,
  weekly x 52, monthly x 12.
* The pay period comes from explicit wording near the amount ("per hour", "p.a.",
  "LPA" ...). If there is none, it is inferred from the size of the amount using
  per-currency thresholds; inferred periods are counted and reported.
* A posting's representative value is the midpoint of its range. Median and the
  middle 50% (P25-P75) are computed over those midpoints; min/max use range ends.
* With 10+ salaries, values beyond 3x IQR from the quartiles are excluded as
  probable unit errors and reported.
* Figures stay in the market's currency unless the user asked for another one
  and an FX rate for that pair is configured.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Mapping, Sequence

from app.schemas.analysis import CompensationStats, SalaryPoint
from app.schemas.postings import JobPosting, SalaryInfo, SalaryPeriod

ANNUAL_FACTORS: dict[str, int] = {
    "annual": 1,
    "monthly": 12,
    "weekly": 52,
    "daily": 260,
    "hourly": 2080,
}

_NUM = r"\d[\d,.]*\s*(?:k|K|L|lakhs?|lacs?)?"
_PERIOD_PATTERNS: list[tuple[SalaryPeriod, re.Pattern[str]]] = [
    (
        "hourly",
        re.compile(rf"({_NUM}\s*(?:/|per|an|a)\s*(?:hour|hr)\b|hourly (?:rate|pay|wage))", re.I),
    ),
    ("daily", re.compile(rf"({_NUM}\s*(?:/|per|a)\s*day\b|\bday rate\b|\bdaily rate\b)", re.I)),
    ("weekly", re.compile(rf"({_NUM}\s*(?:/|per|a)\s*(?:week|wk)\b|weekly (?:pay|wage))", re.I)),
    (
        "monthly",
        re.compile(
            rf"({_NUM}\s*(?:/|per|a)\s*(?:month|mo)\b|\bper month\b|monthly (?:salary|stipend|pay)"
            r"|\bp\.m\.)",
            re.I,
        ),
    ),
    (
        "annual",
        re.compile(
            rf"({_NUM}\s*(?:/|per|a)\s*(?:annum|year|yr)\b|\bper annum\b|\bp\.a\.|\bLPA\b|"
            r"\bCTC\b|annual (?:salary|pay|compensation)|lakhs? per annum)",
            re.I,
        ),
    ),
]

# Amounts below these limits are read as hourly / daily / monthly when the text is silent.
# (hourly_below, daily_below or None, monthly_below)
_THRESHOLDS: dict[str, tuple[float, float | None, float]] = {
    "USD": (200, None, 12_000),
    "CAD": (200, None, 15_000),
    "AUD": (200, None, 15_000),
    "NZD": (200, None, 15_000),
    "SGD": (200, None, 20_000),
    "GBP": (150, 1_500, 10_000),
    "EUR": (150, 1_500, 12_000),
    "CHF": (200, 2_000, 20_000),
    "INR": (1_500, None, 100_000),
    "BRL": (300, None, 40_000),
    "MXN": (800, None, 120_000),
    "PLN": (300, None, 40_000),
    "ZAR": (800, None, 150_000),
}

_SYMBOLS = {"USD": "$", "GBP": "£", "EUR": "€", "INR": "₹"}


def detect_period_from_text(text: str) -> SalaryPeriod | None:
    for period, pattern in _PERIOD_PATTERNS:
        if pattern.search(text):
            return period
    return None


def infer_period_from_amount(amount: float, currency: str) -> SalaryPeriod:
    hourly_below, daily_below, monthly_below = _THRESHOLDS.get(currency, (200, None, 12_000))
    if amount < hourly_below:
        return "hourly"
    if daily_below is not None and amount < daily_below:
        return "daily"
    if amount < monthly_below:
        return "monthly"
    return "annual"


def normalize_salary(posting_id: str, salary: SalaryInfo, text: str) -> SalaryPoint | None:
    """Annualise one posting's advertised pay. Returns None when no amount is published."""
    amounts = [a for a in (salary.min_amount, salary.max_amount) if a]
    if not amounts:
        return None
    low, high = min(amounts), max(amounts)
    period: SalaryPeriod | None = salary.period if salary.period != "unknown" else None
    inferred = False
    if period is None:
        period = detect_period_from_text(text)
    if period is None:
        period = infer_period_from_amount((low + high) / 2, salary.currency)
        inferred = True
    factor = ANNUAL_FACTORS[period]
    return SalaryPoint(
        posting_id=posting_id,
        annual_min=round(low * factor, 2),
        annual_max=round(high * factor, 2),
        annual_mid=round((low + high) / 2 * factor, 2),
        source_period=period,
        period_inferred=inferred,
    )


def fx_rate(source: str, target: str, rates: Mapping[str, float]) -> float | None:
    if source == target:
        return 1.0
    if f"{source}_{target}" in rates:
        return rates[f"{source}_{target}"]
    if f"{target}_{source}" in rates:
        return 1 / rates[f"{target}_{source}"]
    return None


def _quartiles(values: Sequence[float]) -> tuple[float, float, float]:
    if len(values) == 1:
        return values[0], values[0], values[0]
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3


def compute_compensation(
    postings: Sequence[JobPosting],
    market_currency: str,
    requested_currency: str | None,
    fx_rates: Mapping[str, float],
) -> CompensationStats:
    notes: list[str] = []
    target = market_currency
    if requested_currency and requested_currency != market_currency:
        if fx_rate(market_currency, requested_currency, fx_rates) is not None:
            target = requested_currency
        else:
            notes.append(
                f"Requested currency {requested_currency} but no {market_currency}->"
                f"{requested_currency} rate is configured (FX_RATES); figures are in "
                f"{market_currency}."
            )

    predicted = 0
    skipped_currency = 0
    points: list[SalaryPoint] = []
    for posting in postings:
        salary = posting.salary
        if salary is None or not (salary.min_amount or salary.max_amount):
            continue
        if salary.is_predicted:
            predicted += 1
            continue
        point = normalize_salary(
            posting.posting_id, salary, f"{posting.title} {posting.description}"
        )
        if point is None:
            continue
        rate = fx_rate(salary.currency, target, fx_rates)
        if rate is None:
            skipped_currency += 1
            continue
        if rate != 1.0:
            point = point.model_copy(
                update={
                    "annual_min": round(point.annual_min * rate, 2),
                    "annual_max": round(point.annual_max * rate, 2),
                    "annual_mid": round(point.annual_mid * rate, 2),
                }
            )
        points.append(point)

    disclosed = len(points)
    outliers = 0
    if len(points) >= 10:
        q1, _, q3 = _quartiles(sorted(p.annual_mid for p in points))
        iqr = q3 - q1
        low_fence, high_fence = q1 - 3 * iqr, q3 + 3 * iqr
        kept = [p for p in points if low_fence <= p.annual_mid <= high_fence]
        outliers = len(points) - len(kept)
        points = kept

    inferred = sum(p.period_inferred for p in points)
    notes.append("Annualised as hourly x 2,080, daily x 260, weekly x 52, monthly x 12.")
    if inferred:
        notes.append(
            f"{inferred} salaries had no stated pay period; it was inferred from the "
            "amount (e.g. small values read as hourly)."
        )
    if predicted:
        notes.append(
            f"{predicted} postings only carried an estimated (predicted) salary rather "
            "than employer-published pay; excluded."
        )
    if outliers:
        notes.append(f"{outliers} salaries outside 3x IQR were excluded as probable unit errors.")
    if skipped_currency:
        notes.append(f"{skipped_currency} salaries in another currency could not be converted.")
    if target != market_currency:
        rate = fx_rate(market_currency, target, fx_rates)
        notes.append(f"Converted {market_currency} to {target} at the configured rate {rate:.6g}.")

    total = len(postings)
    if not points:
        return CompensationStats(
            currency=target,
            sample_size=0,
            disclosure_rate=round(disclosed / total, 4) if total else 0.0,
            predicted_excluded=predicted,
            outliers_excluded=outliers,
            period_inferred_count=0,
            minimum=None,
            maximum=None,
            median=None,
            p25=None,
            p75=None,
            notes=notes,
            points=[],
        )

    mids = sorted(p.annual_mid for p in points)
    p25, median, p75 = _quartiles(mids)
    return CompensationStats(
        currency=target,
        sample_size=len(points),
        disclosure_rate=round(disclosed / total, 4) if total else 0.0,
        predicted_excluded=predicted,
        outliers_excluded=outliers,
        period_inferred_count=inferred,
        minimum=round(min(p.annual_min for p in points), 2),
        maximum=round(max(p.annual_max for p in points), 2),
        median=round(median, 2),
        p25=round(p25, 2),
        p75=round(p75, 2),
        notes=notes,
        points=points,
    )


def format_money(amount: float, currency: str) -> str:
    """Compact human format used in facts and Markdown: ₹8.5L, $95k, £1.2M, PLN 120k."""
    symbol = _SYMBOLS.get(currency)
    prefix = symbol if symbol else f"{currency} "
    if currency == "INR":
        if amount >= 1e7:
            return f"₹{amount / 1e7:.1f}Cr"
        if amount >= 1e5:
            return f"₹{amount / 1e5:.1f}L"
        return f"₹{amount:,.0f}"
    if amount >= 1e6:
        return f"{prefix}{amount / 1e6:.1f}M"
    if amount >= 1e4:
        return f"{prefix}{amount / 1e3:.0f}k"
    return f"{prefix}{amount:,.0f}"
