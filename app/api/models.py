"""Request/response models for the HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.database.repository import RunRecord
from app.schemas.request import Seniority, WorkMode
from app.schemas.search import PlanEdit

RunStatus = Literal["running", "awaiting_input", "completed", "failed", "interrupted"]


class CreateRunRequest(BaseModel):
    request_text: str | None = Field(None, max_length=500, examples=["Data Analyst, Bangalore"])
    role: str | None = Field(None, max_length=100)
    location: str | None = Field(None, max_length=100)
    seniority: Seniority | None = None
    work_mode: WorkMode | None = None
    currency: str | None = Field(None, pattern=r"^[A-Za-z]{3}$")
    require_plan_approval: bool = False
    target_postings: int | None = Field(None, ge=10, le=1000)
    max_days_old: int | None = Field(None, ge=1, le=365)
    user_id: str = Field("default", pattern=r"^[A-Za-z0-9_.-]{1,64}$")

    @model_validator(mode="after")
    def _has_request(self) -> CreateRunRequest:
        if not (self.request_text and self.request_text.strip()) and not self.role:
            raise ValueError("Provide request_text (e.g. 'Data Analyst, Bangalore') or a role.")
        return self

    def fields(self) -> dict[str, Any]:
        return {
            k: v
            for k, v in {
                "role": self.role,
                "location": self.location,
                "seniority": self.seniority,
                "work_mode": self.work_mode,
                "currency": self.currency.upper() if self.currency else None,
            }.items()
            if v
        }


class ResumeRequest(BaseModel):
    answers: dict[str, str] | None = Field(None, description="question_id -> answer")
    action: Literal["approve", "edit"] | None = None
    plan: PlanEdit | None = None

    @field_validator("answers")
    @classmethod
    def _short_answers(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value and any(len(v) > 200 for v in value.values()):
            raise ValueError("answers must be at most 200 characters each")
        return value

    def as_resume_value(self) -> dict[str, Any]:
        value: dict[str, Any] = {}
        if self.answers is not None:
            value["answers"] = self.answers
        if self.action is not None:
            value["action"] = self.action
        if self.plan is not None:
            value["plan"] = self.plan.model_dump(exclude_none=True)
        return value


class RunEvent(BaseModel):
    node: str
    at: str
    detail: str


class RunSummary(BaseModel):
    thread_id: str
    status: RunStatus
    created_at: str
    updated_at: str
    request_text: str
    role: str | None
    location: str | None
    data_source: str | None
    outlook: str | None
    postings_analysed: int | None
    error: str | None

    @classmethod
    def from_record(cls, record: RunRecord) -> RunSummary:
        return cls(**{k: getattr(record, k) for k in cls.model_fields})


class RunView(RunSummary):
    llm_mode: str | None
    pending: dict[str, Any] | None
    events: list[RunEvent]
    brief: dict[str, Any] | None
    stats: dict[str, Any] | None
    markdown: str | None
