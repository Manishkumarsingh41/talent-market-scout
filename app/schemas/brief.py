"""The market brief returned to the user, plus the narrower schemas the LLM fills in.

The LLM never supplies counts or salary figures directly. It writes prose around
pre-computed facts (referenced by `fact_id`); numbers and confidence tags are
attached from those facts in Python.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Confidence = Literal["High", "Medium", "Low"]
OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]
Dimension = Literal["demand", "compensation", "skills", "sample"]
# What kind of evidence a brief rests on. Only "live_postings" is market evidence.
EvidenceStatus = Literal[
    "live_postings", "mock_demonstration_data", "no_postings_found", "jobs_api_failed"
]


class Fact(BaseModel):
    """A pre-computed, citable statement. Insights must point at one of these."""

    id: str
    dimension: Dimension
    statement: str
    supporting_postings: int = Field(ge=0)
    confidence: Confidence
    explanation: str
    basis: str = Field(description="How the figure was calculated (calculation reference)")
    example_posting_ids: list[str] = Field(default_factory=list)


class Insight(BaseModel):
    dimension: Dimension
    finding: str = Field(min_length=5, max_length=320)
    confidence: Confidence
    supporting_postings: int = Field(ge=0)
    explanation: str = Field(min_length=5, max_length=420)
    fact_id: str = Field(description="Evidence reference: the computed fact this insight cites")
    basis: str = Field(description="How the supporting figure was calculated")
    example_posting_ids: list[str] = Field(
        default_factory=list, max_length=5, description="Postings behind the figure (see sources)"
    )


class SalaryBand(BaseModel):
    currency: str
    period: Literal["annual"] = "annual"
    low: float = Field(ge=0)
    high: float = Field(ge=0)
    basis: str

    @model_validator(mode="after")
    def _ordered(self) -> SalaryBand:
        if self.low > self.high:
            raise ValueError("salary band low must not exceed high")
        return self


class RecommendedSkill(BaseModel):
    skill: str
    postings: int = Field(ge=0)
    share: float = Field(ge=0, le=1)


class Recommendations(BaseModel):
    job_title: str = Field(min_length=2, max_length=120)
    title_basis: str = ""
    salary_band: SalaryBand | None = None
    salary_note: str | None = None
    top_skills: list[str] = Field(default_factory=list, max_length=8)
    top_skills_detail: list[RecommendedSkill] = Field(default_factory=list, max_length=8)


class HiringOutlook(BaseModel):
    label: OutlookLabel
    reason: str = Field(min_length=5, max_length=260)
    confidence: Confidence

    @field_validator("reason")
    @classmethod
    def _one_line(cls, value: str) -> str:
        if "\n" in value.strip():
            raise ValueError("outlook reason must be a single line")
        return value.strip()


class QuestionAnswer(BaseModel):
    question: str
    answer: str


class RunNotes(BaseModel):
    data_source: Literal["adzuna", "mock"]
    is_demo_data: bool
    evidence_status: EvidenceStatus
    api_calls: int = Field(0, ge=0, description="Jobs API calls made (including failures)")
    api_errors: int = Field(0, ge=0, description="Jobs API calls that failed")
    llm_mode: str
    questions_asked: list[QuestionAnswer] = Field(default_factory=list)
    postings_fetched: int = Field(ge=0, description="Raw postings returned, including duplicates")
    duplicates_removed: int = Field(ge=0)
    irrelevant_filtered: int = Field(ge=0)
    postings_analysed: int = Field(ge=0)
    search_attempts: int = Field(ge=1)
    broadening_steps: list[str] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limited_sample: bool
    generated_at: datetime


class SourcePosting(BaseModel):
    posting_id: str
    title: str
    company: str | None
    location: str | None
    url: str
    created_at: datetime | None
    annual_salary_mid: float | None = None
    salary_currency: str | None = None


class MarketBrief(BaseModel):
    role: str
    location: str
    headline: str
    summary: str = Field(min_length=10, max_length=900)
    insights: list[Insight] = Field(min_length=1, max_length=8)
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    sources: list[SourcePosting] = Field(default_factory=list)


# --- LLM-facing draft schemas -----------------------------------------------------------


class InsightDraft(BaseModel):
    fact_id: str = Field(description="ID of the fact this insight is based on, e.g. 'F3'")
    finding: str = Field(
        description="One sentence finding for a recruiter, using the fact's numbers"
    )
    explanation: str = Field(description="One or two sentences on why it matters for this hire")


class BriefDraft(BaseModel):
    summary: str = Field(description="2-3 sentences on the market for this role and location")
    insights: list[InsightDraft] = Field(description="4-6 insights, each tied to one fact")
    recommended_title: str = Field(description="Job title to advertise, chosen from the facts")
    outlook_reason: str = Field(description="One line explaining the given hiring outlook label")
