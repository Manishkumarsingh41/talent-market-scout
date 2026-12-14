import pytest

from app.analysis.salary import (
    compute_compensation,
    detect_period_from_text,
    format_money,
    infer_period_from_amount,
    normalize_salary,
)
from app.schemas.postings import SalaryInfo
from tests.fixtures.fakes import make_posting


def pay(low, high=None, currency="INR", predicted=False):
    return SalaryInfo(min_amount=low, max_amount=high, currency=currency, is_predicted=predicted)


@pytest.mark.parametrize(
    "text, period",
    [
        ("Salary 40,000 per month", "monthly"),
        ("$45/hr plus benefits", "hourly"),
        ("12 LPA fixed", "annual"),
        ("£450 per day inside IR35", "daily"),
        ("We publish monthly reports", None),
    ],
)
def test_period_detection_from_text(text, period):
    assert detect_period_from_text(text) == period


@pytest.mark.parametrize(
    "amount, currency, period",
    [
        (50_000, "INR", "monthly"),
        (900_000, "INR", "annual"),
        (45, "USD", "hourly"),
        (95_000, "USD", "annual"),
        (500, "GBP", "daily"),
        (4_000, "EUR", "monthly"),
    ],
)
def test_period_inference_from_amount(amount, currency, period):
    assert infer_period_from_amount(amount, currency) == period


def test_normalisation_to_annual():
    monthly = normalize_salary("p", pay(50_000, 60_000), "Salary per month")
    assert (monthly.annual_min, monthly.annual_max, monthly.annual_mid) == (
        600_000,
        720_000,
        660_000,
    )
    hourly = normalize_salary("p", pay(40, 50, "USD"), "")
    assert hourly.source_period == "hourly" and hourly.period_inferred
    assert hourly.annual_mid == 45 * 2080
    single = normalize_salary("p", pay(1_200_000), "")
    assert single.annual_min == single.annual_max == 1_200_000
    assert normalize_salary("p", pay(None), "") is None


def test_compensation_stats_exclude_predicted_and_missing():
    postings = [
        make_posting(1, salary=pay(800_000, 1_000_000)),
        make_posting(2, salary=pay(1_000_000, 1_200_000)),
        make_posting(3, salary=pay(1_200_000, 1_400_000)),
        make_posting(4, salary=pay(2_000_000, 2_000_000, predicted=True)),
        make_posting(5),
    ]
    stats = compute_compensation(postings, "INR", None, {})
    assert stats.sample_size == 3 and stats.predicted_excluded == 1
    assert stats.disclosure_rate == pytest.approx(0.6)
    assert stats.median == 1_100_000
    assert (stats.p25, stats.p75) == (1_000_000, 1_200_000)
    assert (stats.minimum, stats.maximum) == (800_000, 1_400_000)


def test_mixed_periods_are_comparable():
    postings = [
        make_posting(1, salary=pay(1_200_000), description="CTC per annum"),
        make_posting(2, salary=pay(100_000), description="per month"),
        make_posting(3, salary=pay(600), description="per hour"),
    ]
    stats = compute_compensation(postings, "INR", None, {})
    assert sorted(p.annual_mid for p in stats.points) == [1_200_000, 1_200_000, 600 * 2080]


def test_outliers_are_excluded_with_enough_data():
    postings = [make_posting(i, salary=pay(1_000_000 + i * 10_000)) for i in range(12)]
    postings.append(make_posting(99, salary=pay(90_000_000)))
    stats = compute_compensation(postings, "INR", None, {})
    assert stats.outliers_excluded == 1 and stats.maximum < 90_000_000


def test_currency_conversion_needs_a_configured_rate():
    postings = [make_posting(1, salary=pay(1_000_000))]
    converted = compute_compensation(postings, "INR", "USD", {"INR_USD": 0.012})
    assert converted.currency == "USD" and converted.median == pytest.approx(12_000)
    unconverted = compute_compensation(postings, "INR", "USD", {})
    assert unconverted.currency == "INR"
    assert any("no INR->USD rate" in note for note in unconverted.notes)


def test_no_salaries_gives_empty_stats():
    stats = compute_compensation([make_posting(1)], "USD", None, {})
    assert stats.sample_size == 0 and stats.median is None and stats.disclosure_rate == 0


def test_format_money():
    assert format_money(1_160_000, "INR") == "₹11.6L"
    assert format_money(95_400, "USD") == "$95k"
    assert format_money(1_250_000, "GBP") == "£1.2M"
    assert format_money(52_000, "PLN") == "PLN 52k"
