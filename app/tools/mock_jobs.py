"""Deterministic synthetic job source for demos and tests.

DEMO DATA ONLY. Nothing here describes a real employer or a real market. The
generator exists so the full agent (clarification, retries, batching, salary
normalisation, dedupe) can be exercised without Adzuna credentials. It emits
Adzuna-shaped payloads that go through the same normaliser as live results, and
every posting is tagged `source="mock"` with an `example.invalid` URL. Briefs built
from it carry a demo-data banner.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.analysis.dedupe import core_tokens
from app.analysis.geo import country_name, currency_for, resolve_location
from app.schemas.postings import SearchResult
from app.tools.adzuna_client import JobQuery, normalize_search_payload

POOL_HORIZON_DAYS = 120


@dataclass(frozen=True)
class _Family:
    category: str
    titles: list[tuple[str, int]]
    skills: list[tuple[list[str], float]]  # spellings, probability
    annual_range_usd: tuple[int, int]
    base_volume: int
    duties: list[str]


_FAMILIES: dict[str, _Family] = {
    "data_analyst": _Family(
        category="IT Jobs",
        titles=[
            ("Data Analyst", 40),
            ("Senior Data Analyst", 14),
            ("Junior Data Analyst", 8),
            ("Business Intelligence Analyst", 10),
            ("Reporting Analyst", 7),
            ("Data Analyst - Marketing", 5),
            ("Product Data Analyst", 5),
            ("Data Analytics Associate", 5),
            ("Lead Data Analyst", 3),
            ("Data Analyst Intern", 3),
        ],
        skills=[
            (["SQL"], 0.72),
            (["Excel", "MS Excel", "Advanced Excel"], 0.55),
            (["Python"], 0.46),
            (["Power BI", "PowerBI"], 0.36),
            (["Tableau"], 0.3),
            (["statistics", "statistical analysis"], 0.26),
            (["communication skills", "excellent communication"], 0.3),
            (["data visualization", "dashboards"], 0.25),
            (["Postgres", "PostgreSQL"], 0.11),
            (["R"], 0.12),
            (["stakeholder management"], 0.15),
            (["Google Analytics"], 0.08),
            (["ETL"], 0.1),
            (["Snowflake"], 0.05),
        ],
        annual_range_usd=(60_000, 115_000),
        base_volume=360,
        duties=[
            "turn raw data into reports for business teams",
            "own weekly KPI reporting",
            "analyse customer behaviour and funnels",
        ],
    ),
    "software": _Family(
        category="IT Jobs",
        titles=[
            ("Software Engineer", 34),
            ("Senior Software Engineer", 18),
            ("Software Developer", 10),
            ("Backend Engineer", 9),
            ("Full Stack Developer", 8),
            ("Frontend Engineer", 6),
            ("Staff Software Engineer", 4),
            ("Junior Software Engineer", 6),
            ("DevOps Engineer", 5),
        ],
        skills=[
            (["Python"], 0.42),
            (["Java"], 0.33),
            (["JavaScript", "JS"], 0.35),
            (["TypeScript"], 0.25),
            (["React", "React.js", "ReactJS"], 0.27),
            (["Node.js", "NodeJS"], 0.18),
            (["AWS", "Amazon Web Services"], 0.4),
            (["Docker"], 0.3),
            (["Kubernetes", "k8s"], 0.24),
            (["SQL"], 0.3),
            (["PostgreSQL", "Postgres"], 0.2),
            (["Git"], 0.22),
            (["CI/CD"], 0.25),
            (["microservices"], 0.2),
            (["REST APIs", "RESTful"], 0.24),
            (["Golang"], 0.08),
        ],
        annual_range_usd=(85_000, 185_000),
        base_volume=520,
        duties=[
            "build and run backend services",
            "ship product features end to end",
            "improve reliability of our platform",
        ],
    ),
    "civil": _Family(
        category="Engineering Jobs",
        titles=[
            ("Civil Engineer", 40),
            ("Senior Civil Engineer", 15),
            ("Site Engineer - Civil", 12),
            ("Structural Engineer", 15),
            ("Project Engineer - Civil", 10),
            ("Graduate Civil Engineer", 8),
        ],
        skills=[
            (["AutoCAD"], 0.55),
            (["Civil 3D"], 0.3),
            (["Revit"], 0.18),
            (["STAAD Pro", "STAAD.Pro"], 0.2),
            (["structural analysis"], 0.25),
            (["surveying"], 0.2),
            (["cost estimation", "quantity takeoff"], 0.22),
            (["Primavera P6", "Primavera"], 0.15),
            (["MS Project"], 0.15),
            (["project management"], 0.25),
            (["OSHA"], 0.12),
        ],
        annual_range_usd=(65_000, 125_000),
        base_volume=200,
        duties=[
            "design roads and drainage",
            "supervise site works",
            "prepare drawings and estimates",
        ],
    ),
    "mechanical": _Family(
        category="Engineering Jobs",
        titles=[
            ("Mechanical Engineer", 40),
            ("Senior Mechanical Engineer", 15),
            ("Mechanical Design Engineer", 15),
            ("Manufacturing Engineer", 15),
            ("HVAC Engineer", 10),
            ("Graduate Mechanical Engineer", 5),
        ],
        skills=[
            (["SolidWorks"], 0.5),
            (["AutoCAD"], 0.3),
            (["CATIA"], 0.15),
            (["ANSYS", "FEA"], 0.2),
            (["GD&T"], 0.25),
            (["MATLAB"], 0.15),
            (["lean manufacturing", "kaizen"], 0.15),
            (["Six Sigma"], 0.15),
            (["HVAC"], 0.15),
            (["quality control"], 0.2),
        ],
        annual_range_usd=(65_000, 130_000),
        base_volume=220,
        duties=[
            "design mechanical assemblies",
            "improve production lines",
            "run tolerance and stress analysis",
        ],
    ),
    "electrical": _Family(
        category="Engineering Jobs",
        titles=[
            ("Electrical Engineer", 40),
            ("Senior Electrical Engineer", 15),
            ("Electronics Engineer", 15),
            ("Embedded Systems Engineer", 15),
            ("Controls Engineer", 15),
        ],
        skills=[
            (["PLC"], 0.35),
            (["SCADA"], 0.2),
            (["AutoCAD"], 0.25),
            (["MATLAB"], 0.18),
            (["circuit design"], 0.25),
            (["PCB design", "Altium"], 0.2),
            (["embedded C", "firmware"], 0.22),
            (["C++"], 0.15),
        ],
        annual_range_usd=(70_000, 135_000),
        base_volume=180,
        duties=[
            "design control panels",
            "develop embedded firmware",
            "commission electrical systems",
        ],
    ),
}

_ENGINEER_MIX = ("software", "civil", "mechanical", "electrical")
_GENERIC_SKILLS: list[tuple[list[str], float]] = [
    (["communication skills"], 0.4),
    (["project management"], 0.25),
    (["Excel"], 0.3),
    (["stakeholder management"], 0.2),
    (["problem solving"], 0.25),
    (["Agile"], 0.1),
]
# Rough local purchasing scale relative to USD salaries, for plausible-looking demo pay.
_PAY_SCALE = {
    "USD": 1.0,
    "INR": 12.0,
    "GBP": 0.62,
    "EUR": 0.75,
    "CAD": 1.1,
    "AUD": 1.2,
    "SGD": 1.0,
    "NZD": 1.2,
    "CHF": 0.95,
    "PLN": 2.0,
    "BRL": 2.5,
    "MXN": 8.0,
    "ZAR": 6.0,
}
_COMPANIES = {
    "in": [
        "Kaveri Analytics",
        "Nilgiri Systems",
        "Saffron Retail Labs",
        "Indus Fintech",
        "Deccan Data Works",
        "Malabar Logistics",
        "Ganga HealthTech",
        "Konark Software",
        "Vindhya Consulting",
        "Sahyadri Insights",
        "Tapti Payments",
        "Coromandel Foods",
        "Aravalli Mobility",
        "Godavari Energy",
        "Brahmaputra Media",
        "Narmada Infra",
    ],
    "us": [
        "Lone Star Data Co",
        "Bluebonnet Systems",
        "Pecan Street Labs",
        "Mesa Ridge Works",
        "Gulf Coast Infra",
        "Pioneer Grid",
        "Alamo Software",
        "Red River Health",
        "Big Bend Analytics",
        "Prairie Logistics",
        "Brazos Robotics",
        "Caprock Energy",
        "Hill Country Retail",
        "Trinity Fintech",
        "Guadalupe Media",
        "Llano Aerospace",
    ],
}
_DEFAULT_COMPANIES = [
    "Example Northwind Ltd",
    "Example Harbor Group",
    "Example Summit Co",
    "Example Meadow Labs",
    "Example Atlas Partners",
    "Example Pine Systems",
    "Example Cedar Works",
    "Example Lumen Retail",
]
_SMALL_PLACES = {"shimla", "mysore", "nagpur", "bhubaneswar", "el paso"}


def _family_for(title: str) -> str:
    tokens = core_tokens(title)
    if (
        {"data", "analyst"} <= tokens
        or "intelligence" in tokens
        or {"reporting", "analyst"} <= tokens
    ):
        return "data_analyst"
    if tokens & {
        "software",
        "developer",
        "backend",
        "frontend",
        "full",
        "stack",
        "devops",
        "web",
        "programmer",
    }:
        return "software"
    if tokens & {"civil", "structural"} or {"site", "engineer"} <= tokens:
        return "civil"
    if tokens & {"mechanical", "manufacturing", "hvac"}:
        return "mechanical"
    if tokens & {"electrical", "electronics", "embedded", "controls"}:
        return "electrical"
    if tokens == {"engineer"}:
        return "engineer_mix"
    return "generic"


def _rng(*parts: str) -> random.Random:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


class MockJobsClient:
    """Synthetic Adzuna stand-in. See module docstring: never real market evidence."""

    source: Literal["adzuna", "mock"] = "mock"

    def __init__(self, now: Callable[[], datetime] | None = None) -> None:
        self._now = now or (lambda: datetime.now(UTC))
        self._pools: dict[tuple[str, str, str], list[dict[str, Any]]] = {}

    def search(self, query: JobQuery) -> SearchResult:
        now = self._now()
        family = _family_for(query.title)
        pool = self._pool(family, query.location, query.country_code, query.title, now)
        wanted = core_tokens(query.title)
        cutoff = now - timedelta(days=query.max_days_old)

        def matches(item: dict[str, Any]) -> bool:
            if datetime.fromisoformat(item["created"].replace("Z", "+00:00")) < cutoff:
                return False
            haystack = core_tokens(item["title"])
            if not query.title_only:
                haystack = haystack | core_tokens(item["description"])
            return wanted <= haystack

        matching = [item for item in pool if matches(item)]
        start = (query.page - 1) * query.results_per_page
        page_items = matching[start : start + query.results_per_page]
        payload = {
            "count": len(matching),
            "results": page_items,
            "__CLASS__": "Adzuna::API::Response::JobSearchResults",
        }
        return normalize_search_payload(payload, query, source="mock")

    def _pool(
        self, family: str, location: str | None, country: str, title: str, now: datetime
    ) -> list[dict[str, Any]]:
        loc_key = (location or "").strip().lower()
        key = (family if family != "generic" else f"generic:{title.lower()}", loc_key, country)
        if key not in self._pools:
            self._pools[key] = self._generate(family, location, country, title, now)
        return self._pools[key]

    def _scale(self, location: str | None, country: str) -> tuple[float, str]:
        if not location:
            return 3.0, country_name(country) or country.upper()
        resolved = resolve_location(f"{location}, {country_name(country) or ''}")
        label = resolved.label if resolved.kind != "unknown" else location
        if resolved.kind == "region":
            return 1.6, label
        if resolved.kind == "city" and location.strip().lower() not in _SMALL_PLACES:
            known = resolve_location(location).kind == "city"
            return (1.0 if known else 0.25), label
        return 0.3, label

    def _generate(
        self, family_name: str, location: str | None, country: str, title: str, now: datetime
    ) -> list[dict[str, Any]]:
        rng = _rng(family_name, (location or "").lower(), country, title.lower())
        scale, label = self._scale(location, country)
        currency = currency_for(country) or "USD"
        companies = _COMPANIES.get(country, _DEFAULT_COMPANIES)
        if family_name == "engineer_mix":
            families = [_FAMILIES[f] for f in _ENGINEER_MIX]
            size = int(sum(f.base_volume for f in families) * 0.5 * scale)
        elif family_name == "generic":
            clean = " ".join(title.split()).title()
            families = [
                _Family(
                    "General Jobs",
                    [(clean, 70), (f"Senior {clean}", 20), (f"Assistant {clean}", 10)],
                    _GENERIC_SKILLS,
                    (40_000, 90_000),
                    12,
                    ["support day-to-day operations", "work with the wider team"],
                )
            ]
            size = max(int(12 * scale), 1)
        else:
            families = [_FAMILIES[family_name]]
            size = int(families[0].base_volume * scale)

        items: list[dict[str, Any]] = []
        for index in range(size):
            family = families[index % len(families)]
            items.append(
                self._posting(
                    rng, family, index, label, location, country, currency, companies, now
                )
            )
        # Reposts: same job re-advertised under a new id a few days later.
        for original in rng.sample(items, k=len(items) // 16):
            repost = dict(original)
            repost["id"] = str(int(original["id"]) + 500_000_000)
            created = datetime.fromisoformat(original["created"].replace("Z", "+00:00"))
            repost["created"] = min(created + timedelta(days=rng.randint(1, 4)), now).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            repost["redirect_url"] = f"https://example.invalid/mock-job/{repost['id']}"
            items.append(repost)
        items.sort(key=lambda item: item["created"], reverse=True)
        return items

    def _posting(
        self,
        rng: random.Random,
        family: _Family,
        index: int,
        label: str,
        location: str | None,
        country: str,
        currency: str,
        companies: list[str],
        now: datetime,
    ) -> dict[str, Any]:
        title = rng.choices([t for t, _ in family.titles], [w for _, w in family.titles])[0]
        weights = [1 / (rank + 1) for rank in range(len(companies))]
        company = rng.choices(companies, weights)[0]
        age_days = min(rng.expovariate(1 / 25), POOL_HORIZON_DAYS)
        created = now - timedelta(days=age_days)
        skills = [rng.choice(spellings) for spellings, p in family.skills if rng.random() < p]
        if not skills:
            skills = [rng.choice(family.skills[0][0])]
        salary_fields, salary_text = self._salary(rng, family, title, currency)
        source_id = str(4_000_000_000 + index * 7919 + rng.randrange(7919))
        place = location or label
        description = (
            f"{company} is hiring a <strong>{title}</strong> in {place}. You will "
            f"{rng.choice(family.duties)}. Requirements: {', '.join(skills)}. {salary_text}"
        ).strip()
        return {
            "id": source_id,
            "title": title.replace(title.split()[0], f"<strong>{title.split()[0]}</strong>", 1),
            "description": description,
            "created": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "redirect_url": f"https://example.invalid/mock-job/{source_id}",
            "company": {"display_name": company},
            "location": {"display_name": label, "area": [country_name(country) or country, place]},
            "category": {
                "label": family.category,
                "tag": family.category.lower().replace(" ", "-"),
            },
            "contract_time": "full_time" if rng.random() < 0.85 else "part_time",
            "contract_type": "permanent" if rng.random() < 0.8 else "contract",
            **salary_fields,
        }

    def _salary(
        self, rng: random.Random, family: _Family, title: str, currency: str
    ) -> tuple[dict[str, Any], str]:
        roll = rng.random()
        if roll < 0.38:
            return {}, ""
        lower = title.lower()
        level = (
            0.35
            if "intern" in lower
            else 0.7
            if any(w in lower for w in ("junior", "graduate"))
            else 1.6
            if any(w in lower for w in ("lead", "staff", "principal"))
            else 1.35
            if "senior" in lower
            else 1.0
        )
        low_usd, high_usd = family.annual_range_usd
        annual = rng.uniform(low_usd, high_usd) * level * _PAY_SCALE.get(currency, 1.0)
        annual_max = annual * rng.uniform(1.1, 1.35)
        if roll < 0.48:  # Adzuna-style estimate, not published by the employer
            return {
                "salary_min": round(annual, -3),
                "salary_max": round(annual_max, -3),
                "salary_is_predicted": "1",
            }, ""
        style = rng.random()
        if style < 0.12:  # hourly
            low, high = round(annual / 2080, 1), round(annual_max / 2080, 1)
            text = f"Pay: {low:,} - {high:,} per hour." if rng.random() < 0.7 else ""
            return {"salary_min": low, "salary_max": high, "salary_is_predicted": "0"}, text
        if style < 0.27:  # monthly
            low, high = round(annual / 12, -2), round(annual_max / 12, -2)
            text = f"Salary {low:,.0f} - {high:,.0f} per month." if rng.random() < 0.6 else ""
            return {"salary_min": low, "salary_max": high, "salary_is_predicted": "0"}, text
        if style < 0.32:  # single figure
            return {"salary_min": round(annual, -3), "salary_is_predicted": "0"}, ""
        text = "Compensation is quoted per annum." if rng.random() < 0.5 else ""
        return {
            "salary_min": round(annual, -3),
            "salary_max": round(annual_max, -3),
            "salary_is_predicted": "0",
        }, text
