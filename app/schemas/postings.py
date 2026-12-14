"""Normalized job posting model shared by the live client and the mock generator."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SalaryPeriod = Literal["annual", "monthly", "weekly", "daily", "hourly", "unknown"]


class SalaryInfo(BaseModel):
    """Pay exactly as advertised. Normalization to annual happens in analysis/salary.py."""

    min_amount: float | None = Field(None, ge=0)
    max_amount: float | None = Field(None, ge=0)
    currency: str
    period: SalaryPeriod = "unknown"
    is_predicted: bool = Field(
        False, description="Adzuna estimate rather than a figure published by the employer"
    )


class JobPosting(BaseModel):
    posting_id: str = Field(description="Stable id: '<source>:<source_id>'")
    source: Literal["adzuna", "mock"]
    source_id: str
    title: str
    company: str | None = None
    location: str | None = None
    location_area: list[str] = Field(default_factory=list)
    description: str = ""
    url: str
    created_at: datetime | None = None
    contract_type: str | None = None
    contract_time: str | None = None
    category: str | None = None
    salary: SalaryInfo | None = None
    query_title: str = Field("", description="Search title variant that returned this posting")


class SearchResult(BaseModel):
    postings: list[JobPosting]
    total_available: int | None = Field(None, description="Total matches reported by the API")
    page: int
    source: Literal["adzuna", "mock"]
    skipped_malformed: int = Field(
        0, description="Results dropped because required fields were missing"
    )
