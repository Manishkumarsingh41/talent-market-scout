"""One-line, human-readable descriptions of graph updates for the progress feed."""

from __future__ import annotations

from typing import Any


def describe_update(node: str, update: dict[str, Any] | None) -> str:
    update = update or {}
    if node == "intake_request" and "request" in update:
        request = update["request"]
        return f"Parsed request: role '{request.role or '?'}', location '{request.location or '?'}'"
    if node == "check_request_clarity" and "clarity" in update:
        clarity = update["clarity"]
        if clarity.needs_clarification:
            return f"Request needs clarification ({len(clarity.questions)} question(s))"
        return (
            "Request is clear"
            if clarity.is_clear
            else "Proceeding with stated assumptions after clarification rounds"
        )
    if node == "clarify_request":
        exchanges = update.get("clarifications") or []
        resolved = sum(e.resolved for e in exchanges)
        return f"Applied answers: {resolved} of {len(exchanges)} resolved"
    if node == "plan_search" and "plan" in update:
        plan = update["plan"]
        return (
            f"Search plan: {', '.join(plan.title_variants)} in {plan.location_label}, "
            f"last {plan.max_days_old} days"
        )
    if node == "review_search_plan":
        return "Search plan reviewed by the user"
    if node == "fetch_job_postings":
        messages = update.get("retrieval_messages") or []
        calls = getattr(messages[-1], "tool_calls", []) if messages else []
        return f"Requested {len(calls)} job search call(s)" if calls else "Retrieval finished"
    if node == "execute_job_search":
        records = update.get("query_log") or []
        fetched = sum(r.results for r in records)
        errors = sum(r.status in ("error", "rejected") for r in records)
        suffix = f", {errors} failed or rejected" if errors else ""
        return f"Ran {len(records)} search call(s): {fetched} postings returned{suffix}"
    if node == "deduplicate_postings" and "dedupe_summary" in update:
        s = update["dedupe_summary"]
        return (
            f"{s.relevant} relevant postings ({s.duplicates_removed} duplicates and "
            f"{s.irrelevant} off-target titles removed)"
        )
    if node == "broaden_search" and "plan" in update:
        steps = update["plan"].broadening_steps
        return steps[-1] if steps else "Broadened the search"
    if node == "analyse_batch":
        reports = update.get("batch_reports") or []
        if reports:
            r = reports[0]
            return f"Analysed batch {r.batch_id + 1}: {r.postings} postings ({r.method})"
    if node == "merge_analysis":
        return "Merged batch results and computed demand, pay and skill statistics"
    if node == "generate_market_brief":
        return (
            f"Drafted the brief ({update.get('brief_source', '?')}, attempt "
            f"{update.get('brief_attempts', '?')})"
        )
    if node == "validate_output":
        if update.get("validation_errors"):
            return "Brief failed validation; asking the writer to fix it"
        return "Brief validated against the computed facts"
    return node.replace("_", " ")
