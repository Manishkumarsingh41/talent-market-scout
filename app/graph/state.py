"""Typed graph state.

Fields with a reducer (Annotated[..., reducer]) accumulate across nodes; all other
fields are overwritten by the node that returns them.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage

from app.schemas.analysis import BatchReport, MarketStats, PostingAnnotation
from app.schemas.brief import BriefDraft, Fact, MarketBrief
from app.schemas.postings import JobPosting
from app.schemas.request import ClarificationExchange, ClarityAssessment, HiringRequest, RunOptions
from app.schemas.search import DedupeSummary, QueryRecord, SearchPlan


def merge_annotations(
    left: dict[str, PostingAnnotation] | None, right: dict[str, PostingAnnotation] | None
) -> dict[str, PostingAnnotation]:
    """Batch results are keyed by posting id, so merging can never double count a posting."""
    return {**(left or {}), **(right or {})}


class ScoutState(TypedDict, total=False):
    request_text: str  # free-text hiring request
    request_fields: dict[str, Any]  # optional structured fields from the API/UI
    user_id: str  # namespace for long-term preferences (Store)
    options: RunOptions  # per-run switches (plan approval, target size)

    request: HiringRequest  # parsed request; updated by clarification
    clarity: ClarityAssessment  # latest clarity verdict + questions
    clarification_round: int  # pauses taken so far (max 2)
    clarifications: Annotated[list[ClarificationExchange], operator.add]  # Q&A log
    assumptions: Annotated[list[str], operator.add]  # defaults/choices made for the user
    warnings: Annotated[list[str], operator.add]  # degraded paths (fallbacks, API errors)

    plan: SearchPlan  # current plan (replaced when broadened)
    search_attempt: int  # 0 = first fetch, 1-2 = broadening retries
    tool_round: int  # model/tool turns within the current attempt
    retrieval_done: bool  # model stopped calling tools (or budget hit)
    retrieval_messages: list[AnyMessage]  # tool-calling conversation for this attempt
    raw_postings: Annotated[list[JobPosting], operator.add]  # everything fetched, with dupes
    query_log: Annotated[list[QueryRecord], operator.add]  # one record per API call
    postings: list[JobPosting]  # deduplicated, relevant postings to analyse
    dedupe_summary: DedupeSummary  # counts that drive the "enough postings?" edge

    posting_annotations: Annotated[dict[str, PostingAnnotation], merge_annotations]
    batch_reports: Annotated[list[BatchReport], operator.add]
    stats: MarketStats  # all numbers, computed in Python

    facts: list[Fact]  # citable statements the brief must use
    brief_draft: BriefDraft  # latest draft (LLM or template)
    brief_source: Literal["llm", "template"]
    brief_attempts: int
    validation_errors: list[str]  # non-empty => route back to the writer
    brief: MarketBrief
    markdown: str

    data_source: Literal["adzuna", "mock"]
    llm_mode: str


class BatchInput(TypedDict):
    """Payload of each Send() to the analyse_batch node."""

    batch_id: int
    postings: list[JobPosting]
