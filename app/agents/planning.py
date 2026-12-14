"""Search-plan drafting and the broadening ladder used when too few postings come back."""

from __future__ import annotations

from app.analysis.dedupe import core_tokens
from app.analysis.geo import country_name, currency_for
from app.schemas.request import HiringRequest
from app.schemas.search import SearchPlan, TitleSuggestions

# Known title families: (primary variants, fallback variants), keyed by sorted core tokens.
_TITLE_FAMILIES: dict[str, tuple[list[str], list[str]]] = {
    "analyst data": (
        ["Data Analyst", "Business Intelligence Analyst", "Reporting Analyst"],
        ["Analytics Analyst", "MIS Analyst", "Insights Analyst"],
    ),
    "engineer software": (
        ["Software Engineer", "Software Developer", "Backend Engineer"],
        ["Full Stack Developer", "Application Developer"],
    ),
    "developer software": (
        ["Software Developer", "Software Engineer", "Backend Developer"],
        ["Full Stack Developer", "Application Developer"],
    ),
    "civil engineer": (
        ["Civil Engineer", "Site Engineer", "Structural Engineer"],
        ["Project Engineer", "Highway Engineer"],
    ),
    "engineer mechanical": (
        ["Mechanical Engineer", "Mechanical Design Engineer", "Manufacturing Engineer"],
        ["Design Engineer", "Maintenance Engineer"],
    ),
    "electrical engineer": (
        ["Electrical Engineer", "Electronics Engineer", "Controls Engineer"],
        ["Instrumentation Engineer", "Electrical Design Engineer"],
    ),
    "data scientist": (
        ["Data Scientist", "Machine Learning Engineer"],
        ["Applied Scientist", "AI Engineer"],
    ),
    "manager product": (["Product Manager", "Product Owner"], ["Technical Product Manager"]),
    "manager project": (["Project Manager", "Project Lead"], ["Program Manager"]),
}


def rule_title_suggestions(role: str) -> TitleSuggestions:
    key = " ".join(sorted(core_tokens(role)))
    if key in _TITLE_FAMILIES:
        primary, fallback = _TITLE_FAMILIES[key]
        return TitleSuggestions(primary_titles=list(primary), fallback_titles=list(fallback))
    words = role.split()
    fallback = [words[-1].title()] if len(words) > 1 else []
    return TitleSuggestions(primary_titles=[role], fallback_titles=fallback)


def _valid_title(title: str) -> bool:
    words = title.split()
    return 2 <= len(title) <= 60 and 1 <= len(words) <= 6 and any(c.isalpha() for c in title)


def merge_titles(role: str, *suggestions: TitleSuggestions) -> tuple[list[str], list[str]]:
    """The requested role always comes first; suggestions are deduplicated and capped."""
    primary: list[str] = [role]
    fallback: list[str] = []
    for suggestion in suggestions:
        primary += [t for t in suggestion.primary_titles if _valid_title(t)]
        fallback += [t for t in suggestion.fallback_titles if _valid_title(t)]
    seen: set[frozenset[str]] = set()
    unique_primary = []
    for title in primary:
        key = core_tokens(title)
        if key and key not in seen:
            seen.add(key)
            unique_primary.append(" ".join(title.split()))
    unique_fallback = []
    for title in fallback:
        key = core_tokens(title)
        if key and key not in seen:
            seen.add(key)
            unique_fallback.append(" ".join(title.split()))
    return unique_primary[:4], unique_fallback[:4]


def draft_plan(
    request: HiringRequest,
    primary: list[str],
    fallback: list[str],
    max_days_old: int,
    target_postings: int,
) -> SearchPlan:
    if not request.country_code:
        raise ValueError("cannot plan a search without a country")
    if request.location_scope == "country":
        where, label = None, country_name(request.country_code) or request.location
    else:
        where = request.location
        label = f"{request.location}, {country_name(request.country_code)}"
    level = (
        ""
        if request.seniority == "any"
        else (
            f" Seniority '{request.seniority}' is applied when filtering titles, not in the search "
            "keywords, because most ads do not state a level."
        )
    )
    return SearchPlan(
        country_code=request.country_code,
        location=where,
        location_label=label,
        title_variants=primary,
        fallback_titles=fallback,
        title_only=True,
        max_days_old=max_days_old,
        target_postings=target_postings,
        currency=request.currency or currency_for(request.country_code) or "USD",
        rationale=(
            f"Search {len(primary)} common title variants in {label} for postings from "
            f"the last {max_days_old} days, matching keywords in the job title.{level}"
        ),
    )


def broaden_plan(
    plan: SearchPlan, attempt: int, region: str | None
) -> tuple[SearchPlan, list[str]]:
    """Attempt 1: add adjacent titles and double the window.
    Attempt 2: widen the location one level (city -> region -> country) and widen the window."""
    steps: list[str] = []
    update: dict[str, object] = {}
    new_days = min(max(plan.max_days_old * 2, 60 if attempt == 1 else 120), 365)
    if new_days != plan.max_days_old:
        steps.append(f"Extended the posting window from {plan.max_days_old} to {new_days} days.")
        update["max_days_old"] = new_days
    if attempt == 1 and plan.fallback_titles:
        update["title_variants"] = (plan.title_variants + plan.fallback_titles)[:6]
        update["fallback_titles"] = []
        steps.append("Added adjacent titles: " + ", ".join(plan.fallback_titles) + ".")
    if attempt >= 2 and plan.location:
        country = country_name(plan.country_code) or plan.country_code.upper()
        if region and region.lower() != plan.location.lower():
            update["location"], update["location_label"] = region, f"{region}, {country}"
            steps.append(f"Widened the location from {plan.location} to {region}.")
        else:
            update["location"], update["location_label"] = None, country
            steps.append(f"Widened the location from {plan.location} to all of {country}.")
    if not steps:
        steps.append("No further broadening was possible; fetched again with the same plan.")
    update["broadening_steps"] = plan.broadening_steps + [f"Retry {attempt}: " + " ".join(steps)]
    return plan.model_copy(update=update), steps
