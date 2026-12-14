"""Hiring request, clarification and run-option models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Seniority = Literal["intern", "junior", "mid", "senior", "lead", "any"]
WorkMode = Literal["onsite", "remote", "hybrid", "any"]
LocationScope = Literal["city", "region", "country", "unknown"]
QuestionField = Literal["role", "location", "country", "seniority", "work_mode"]


def _clean_text(value: str) -> str:
    return " ".join(value.replace("\n", " ").split())


class HiringRequest(BaseModel):
    """What the client asked for, after parsing and (if needed) clarification."""

    raw_text: str = Field(max_length=500)
    role: str = Field("", max_length=100, description="Empty until known; triggers a question")
    location: str = Field("", max_length=100, description="Empty until known; triggers a question")
    country_code: str | None = Field(None, description="Adzuna country code such as 'in' or 'us'")
    region: str | None = Field(None, description="State/region the location belongs to, if known")
    location_scope: LocationScope = "unknown"
    location_confirmed: bool = Field(False, description="True once the user confirmed the scope")
    seniority: Seniority = "any"
    work_mode: WorkMode = "any"
    currency: str | None = Field(None, description="ISO-4217 code the user wants figures in")
    currency_source: Literal["user", "memory", "market"] | None = None

    @field_validator("role", "location", "raw_text", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return _clean_text(value) if isinstance(value, str) else value

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if not isinstance(value, str) or len(value.strip()) != 3 or not value.strip().isalpha():
            raise ValueError("currency must be a 3-letter ISO code such as INR or USD")
        return value.strip().upper()

    @field_validator("country_code", mode="before")
    @classmethod
    def _country(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) and value.strip() else None

    def headline(self) -> str:
        level = "" if self.seniority == "any" else f"{self.seniority.title()} "
        mode = "" if self.work_mode == "any" else f" ({self.work_mode})"
        return f"{level}{self.role}, {self.location}{mode}"


class ParsedRequest(BaseModel):
    """Fields extracted from free text. Schema is also used for LLM structured output."""

    role: str | None = Field(None, description="Job title only, without seniority words")
    location: str | None = Field(None, description="City, region or country as written")
    seniority: Seniority = "any"
    work_mode: WorkMode = "any"
    currency: str | None = Field(None, description="3-letter currency code if the user named one")


class ClarifyingQuestion(BaseModel):
    id: str
    field: QuestionField
    question: str = Field(max_length=300)
    options: list[str] = Field(default_factory=list, max_length=6)


class ClarityAssessment(BaseModel):
    """Outcome of the clarity check; `needs_clarification` drives the conditional edge."""

    is_clear: bool
    needs_clarification: bool
    issues: list[str] = Field(default_factory=list)
    questions: list[ClarifyingQuestion] = Field(default_factory=list, max_length=3)


class RoleReview(BaseModel):
    """LLM second opinion on whether a job title is too generic to search."""

    role_is_ambiguous: bool = Field(
        description="True only if the title could mean clearly different professions"
    )
    reason: str = Field("", max_length=300)
    role_options: list[str] = Field(
        default_factory=list, description="2-4 specific titles the user might mean"
    )


class RequestUpdate(BaseModel):
    """Changes to apply to a request after the user answered clarifying questions."""

    role: str | None = Field(None, description="Full specific job title, e.g. 'Civil Engineer'")
    location: str | None = Field(None, description="Specific city/region, or the region itself")
    location_scope: LocationScope | None = None
    country_code: str | None = Field(None, description="Adzuna country code if now known")
    seniority: Seniority | None = None
    work_mode: WorkMode | None = None
    unresolved_question_ids: list[str] = Field(
        default_factory=list, description="IDs of questions whose answers were too vague to use"
    )


class ClarificationExchange(BaseModel):
    round: int
    question_id: str
    field: QuestionField
    question: str
    answer: str
    resolved: bool


class RunOptions(BaseModel):
    require_plan_approval: bool = False
    target_postings: int | None = Field(None, ge=10, le=1000)
    max_days_old: int | None = Field(None, ge=1, le=365)
