"""Conditional-edge functions. They only read state; nodes make the decisions they read."""

from __future__ import annotations

from langgraph.graph import END
from langgraph.types import Send

from app.analysis.batching import make_batches
from app.core.config import Settings
from app.graph.state import ScoutState


def route_after_clarity(state: ScoutState) -> str:
    """Decision 1 - request clear? Pause for the user, or go straight to planning."""
    return "clarify_request" if state["clarity"].needs_clarification else "plan_search"


def route_after_plan(state: ScoutState) -> str:
    options = state.get("options")
    return (
        "review_search_plan" if options and options.require_plan_approval else "fetch_job_postings"
    )


def route_after_fetch(state: ScoutState) -> str:
    """Execute the model's tool calls, or leave the loop when it stopped calling tools."""
    return "deduplicate_postings" if state.get("retrieval_done") else "execute_job_search"


def make_route_after_dedupe(settings: Settings):
    def route_after_dedupe(state: ScoutState) -> str | list[Send]:
        """Decision 2 - enough postings? Broaden (max twice) or fan out batch analysis."""
        summary = state["dedupe_summary"]
        if not summary.enough and state.get("search_attempt", 0) < settings.max_broaden_retries:
            return "broaden_search"
        postings = state.get("postings") or []
        if not postings:
            return "merge_analysis"
        return [
            Send("analyse_batch", {"batch_id": i, "postings": batch})
            for i, batch in enumerate(make_batches(postings, settings.batch_size))
        ]

    return route_after_dedupe


def route_after_validation(state: ScoutState) -> str:
    return "generate_market_brief" if state.get("validation_errors") else END
