"""Search plan and query bookkeeping."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _dedupe_titles(titles: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for title in titles:
        cleaned = " ".join(title.split())
        key = cleaned.casefold()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


class SearchPlan(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    location: str | None = Field(None, description="Adzuna 'where' value; None means country-wide")
    location_label: str
    title_variants: list[str] = Field(min_length=1, max_length=6)
    fallback_titles: list[str] = Field(default_factory=list, max_length=6)
    title_only: bool = Field(True, description="Match keywords in the job title only")
    max_days_old: int = Field(30, ge=1, le=365)
    target_postings: int = Field(250, ge=10, le=1000)
    distance_km: int | None = Field(None, ge=1, le=200)
    currency: str = Field(min_length=3, max_length=3)
    rationale: str = ""
    broadening_steps: list[str] = Field(default_factory=list)

    @field_validator("title_variants", "fallback_titles")
    @classmethod
    def _unique_titles(cls, value: list[str]) -> list[str]:
        return _dedupe_titles(value)

    @field_validator("country_code")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.lower()


class PlanEdit(BaseModel):
    """Fields a user may change while reviewing the plan (second human-in-the-loop pause)."""

    title_variants: list[str] | None = Field(None, min_length=1, max_length=6)
    location: str | None = None
    max_days_old: int | None = Field(None, ge=1, le=365)
    target_postings: int | None = Field(None, ge=10, le=1000)


class TitleSuggestions(BaseModel):
    """LLM structured output used when drafting the plan."""

    primary_titles: list[str] = Field(
        description="1-4 common job-board titles for exactly this role, most common first"
    )
    fallback_titles: list[str] = Field(
        default_factory=list,
        description="0-4 adjacent titles to try only if too few postings are found",
    )


class DedupeSummary(BaseModel):
    fetched: int
    duplicates_removed: int
    irrelevant: int
    relevant: int
    analysed: int
    enough: bool


class QueryRecord(BaseModel):
    attempt: int
    title: str
    location: str | None
    country_code: str
    page: int
    title_only: bool
    max_days_old: int
    status: Literal["ok", "empty", "error", "rejected"]
    results: int = 0
    total_available: int | None = None
    source: Literal["adzuna", "mock"] | None = None
    error: str | None = None
    at: datetime
