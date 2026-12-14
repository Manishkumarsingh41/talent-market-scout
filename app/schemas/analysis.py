"""Intermediate analysis results. Every number here is computed in Python."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.postings import SalaryPeriod

AnnotationMethod = Literal["llm", "lexicon", "llm+lexicon"]


class PostingSkills(BaseModel):
    posting_id: str = Field(description="The id exactly as given in the input")
    skills: list[str] = Field(
        default_factory=list,
        description="Skills, tools or qualifications explicitly mentioned in this posting",
    )


class SkillExtractionBatch(BaseModel):
    """LLM structured output for one batch of postings."""

    items: list[PostingSkills]


class PostingAnnotation(BaseModel):
    posting_id: str
    skills: list[str]
    method: AnnotationMethod


class BatchReport(BaseModel):
    batch_id: int
    postings: int
    method: Literal["llm", "lexicon"]
    dropped_unsupported_skills: int = 0
    note: str | None = None


class CountItem(BaseModel):
    label: str
    postings: int
    share: float = Field(ge=0, le=1)
    example_posting_ids: list[str] = Field(default_factory=list)


class DemandStats(BaseModel):
    relevant_postings: int
    total_available: int | None = Field(
        None, description="Matching ads reported by the API for the main title (not deduplicated)"
    )
    window_days: int
    posted_last_7_days: int
    posted_last_30_days: int
    undated: int
    median_age_days: float | None
    distinct_employers: int
    employer_unknown: int
    top_employers: list[CountItem]
    top_titles: list[CountItem]


class SalaryPoint(BaseModel):
    posting_id: str
    annual_min: float
    annual_max: float
    annual_mid: float
    source_period: SalaryPeriod
    period_inferred: bool


class CompensationStats(BaseModel):
    currency: str
    period: Literal["annual"] = "annual"
    sample_size: int = Field(description="Postings with employer-published pay used in the stats")
    disclosure_rate: float = Field(ge=0, le=1)
    predicted_excluded: int
    outliers_excluded: int
    period_inferred_count: int
    minimum: float | None
    maximum: float | None
    median: float | None
    p25: float | None
    p75: float | None
    notes: list[str] = Field(default_factory=list)
    points: list[SalaryPoint] = Field(default_factory=list)


class SkillCount(BaseModel):
    skill: str
    postings: int
    share: float = Field(ge=0, le=1)
    example_posting_ids: list[str] = Field(default_factory=list)


class SkillStats(BaseModel):
    postings_annotated: int
    postings_with_skills: int
    top_skills: list[SkillCount]
    methods: dict[str, int] = Field(default_factory=dict)
    dropped_unsupported: int = 0


class OutlookSignals(BaseModel):
    relevant_postings: int
    total_available: int | None
    distinct_employers: int
    fresh_share_7d: float | None
    broadening_used: int
    retrieval_errors: int


class MarketStats(BaseModel):
    demand: DemandStats
    compensation: CompensationStats
    skills: SkillStats
    signals: OutlookSignals
    limited_sample: bool
    analysed_posting_ids: list[str]
