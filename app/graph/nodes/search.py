"""Nodes 4-8: plan, optional plan review, tool-calling retrieval, dedupe, broadening."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agents.planning import broaden_plan, draft_plan
from app.agents.tool_caller import retrieval_brief
from app.analysis.dedupe import deduplicate
from app.analysis.geo import country_name, resolve_location
from app.core.errors import JobsAPIError, JobsAPIRateLimitError, ScoutError
from app.graph.dependencies import ScoutDependencies
from app.graph.state import ScoutState
from app.schemas.postings import JobPosting, SearchResult
from app.schemas.request import RunOptions
from app.schemas.search import DedupeSummary, PlanEdit, QueryRecord, SearchPlan
from app.tools.job_search_tool import TOOL_NAME

MAX_CALLS_PER_ROUND = 8


def _call_key(title: str, location: Any, page: int, days: int, title_only: bool) -> tuple:
    return (
        title.strip().casefold(),
        str(location or "").strip().casefold(),
        page,
        days,
        title_only,
    )


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class SearchNodes:
    def __init__(self, deps: ScoutDependencies) -> None:
        self.deps = deps

    def plan_search(self, state: ScoutState) -> dict[str, Any]:
        request = state["request"]
        options = state.get("options") or RunOptions()
        settings = self.deps.settings
        if not request.country_code:
            raise ScoutError("Cannot plan a search without a country for the location.")
        titles = self.deps.reasoner.suggest_titles(request)
        primary, fallback = titles.value
        plan = draft_plan(
            request,
            primary,
            fallback,
            max_days_old=options.max_days_old or settings.default_max_days_old,
            target_postings=options.target_postings or settings.target_postings,
        )
        assumptions = []
        if request.work_mode in ("remote", "hybrid"):
            assumptions.append(
                f"Adzuna has no {request.work_mode} filter, so postings include "
                "on-site roles; the work mode is recorded but not filtered."
            )
        if request.seniority == "any":
            assumptions.append("No seniority was given, so postings at all levels are included.")
        return {
            "plan": plan,
            "search_attempt": 0,
            "tool_round": 0,
            "retrieval_done": False,
            "retrieval_messages": [],
            "assumptions": assumptions,
            "warnings": [titles.note] if titles.note else [],
        }

    def review_search_plan(self, state: ScoutState) -> dict[str, Any]:
        """Optional second pause: the user approves or edits the plan before any API call."""
        plan = state["plan"]
        response = interrupt(
            {
                "type": "plan_review",
                "plan": plan.model_dump(mode="json"),
                "editable_fields": [
                    "title_variants",
                    "location",
                    "max_days_old",
                    "target_postings",
                ],
            }
        )
        if not isinstance(response, dict) or response.get("action") != "edit":
            return {"assumptions": ["The search plan was approved by the user before fetching."]}
        try:
            edit = PlanEdit.model_validate(response.get("plan") or {})
            updated = self._apply_edit(plan, edit)
        except ValidationError:
            return {
                "warnings": [
                    "The plan edit was invalid and was ignored; the drafted plan was used."
                ]
            }
        changed = [
            field
            for field in ("title_variants", "location", "max_days_old", "target_postings")
            if getattr(updated, field) != getattr(plan, field)
        ]
        if not changed:
            return {"assumptions": ["The search plan was approved by the user before fetching."]}
        return {
            "plan": updated,
            "assumptions": [f"The user edited the search plan ({', '.join(changed)})."],
        }

    @staticmethod
    def _apply_edit(plan: SearchPlan, edit: PlanEdit) -> SearchPlan:
        data = plan.model_dump()
        if edit.title_variants:
            data["title_variants"] = edit.title_variants
        if edit.location is not None:
            where = edit.location.strip()
            country = country_name(plan.country_code) or plan.country_code.upper()
            if not where or resolve_location(where).kind == "country":
                data["location"], data["location_label"] = None, country
            else:
                data["location"], data["location_label"] = where, f"{where}, {country}"
        if edit.max_days_old:
            data["max_days_old"] = edit.max_days_old
        if edit.target_postings:
            data["target_postings"] = edit.target_postings
        return SearchPlan.model_validate(data)

    def fetch_job_postings(self, state: ScoutState) -> dict[str, Any]:
        """Ask the tool caller (the model, or rules offline) for the next search_jobs calls."""
        settings = self.deps.settings
        plan = state["plan"]
        attempt = state.get("search_attempt", 0)
        round_number = state.get("tool_round", 0)
        log = state.get("query_log") or []
        calls_left = settings.max_api_calls_per_run - len(log)
        if round_number >= settings.max_tool_rounds or calls_left <= 0:
            warnings = (
                [
                    f"Stopped fetching: the budget of {settings.max_api_calls_per_run} API "
                    "calls per run was used."
                ]
                if calls_left <= 0
                else []
            )
            return {"retrieval_done": True, "warnings": warnings}

        messages = list(state.get("retrieval_messages") or [])
        if round_number == 0:
            summary = state.get("dedupe_summary")
            previous = summary.relevant if attempt > 0 and summary else None
            messages = [retrieval_brief(plan, attempt, previous)]
        collected = len({p.posting_id for p in state.get("raw_postings") or []})
        outcome = self.deps.tool_caller.next_calls(
            plan=plan,
            messages=messages,
            attempt_log=[r for r in log if r.attempt == attempt],
            collected=collected,
            calls_left=calls_left,
            attempt=attempt,
            round_number=round_number,
        )
        response = outcome.value
        return {
            "retrieval_messages": [*messages, response],
            "tool_round": round_number + 1,
            "retrieval_done": not response.tool_calls,
            "warnings": [outcome.note] if outcome.note else [],
        }

    def execute_job_search(self, state: ScoutState) -> dict[str, Any]:
        """Run the tool calls from the last AI message. Every call gets a ToolMessage back
        (results, an error, or the reason it was skipped) so the conversation stays valid."""
        settings = self.deps.settings
        plan = state["plan"]
        attempt = state.get("search_attempt", 0)
        messages = list(state.get("retrieval_messages") or [])
        last = messages[-1] if messages else None
        calls = last.tool_calls if isinstance(last, AIMessage) else []
        calls_left = settings.max_api_calls_per_run - len(state.get("query_log") or [])

        records: list[QueryRecord] = []
        postings: list[JobPosting] = []
        replies: list[ToolMessage] = []
        warnings: list[str] = []
        stop_reason: str | None = None
        # Calls already answered in this attempt; a model sometimes repeats itself.
        done = {
            _call_key(r.title, r.location, r.page, r.max_days_old, r.title_only)
            for r in state.get("query_log") or []
            if r.attempt == attempt and r.status in ("ok", "empty")
        }
        for index, call in enumerate(calls):
            args = call.get("args") or {}
            record = dict(
                attempt=attempt,
                title=str(args.get("title", ""))[:80],
                location=args.get("location"),
                country_code=str(args.get("country_code", "")),
                page=_as_int(args.get("page"), 1),
                title_only=bool(args.get("title_only", True)),
                max_days_old=_as_int(args.get("max_days_old"), plan.max_days_old),
                at=self.deps.clock(),
            )
            rejection = None
            if stop_reason:
                rejection = f"Skipped: {stop_reason}."
            elif call.get("name") != TOOL_NAME:
                rejection = f"Rejected: unknown tool '{call.get('name')}'."
            elif index >= MAX_CALLS_PER_ROUND:
                rejection = f"Rejected: at most {MAX_CALLS_PER_ROUND} calls per turn."
            elif calls_left <= 0:
                stop_reason = "the per-run API call budget is used up"
                rejection = f"Skipped: {stop_reason}."
            elif str(args.get("country_code", "")).lower() != plan.country_code:
                rejection = f"Rejected: country_code must be '{plan.country_code}' as in the plan."
            elif (
                key := _call_key(
                    record["title"],
                    record["location"],
                    record["page"],
                    record["max_days_old"],
                    record["title_only"],
                )
            ) in done:
                rejection = "Rejected: this exact search was already made in this attempt."
            if rejection:
                records.append(QueryRecord(**record, status="rejected", error=rejection))
                replies.append(
                    ToolMessage(
                        content=rejection, tool_call_id=call["id"], name=TOOL_NAME, status="error"
                    )
                )
                continue

            calls_left -= 1
            done.add(key)
            try:
                message = self.deps.search_tool.invoke(call)
                result: SearchResult = message.artifact
            except JobsAPIError as exc:
                if isinstance(exc, JobsAPIRateLimitError):
                    stop_reason = "the jobs API is rate limiting requests"
                records.append(QueryRecord(**record, status="error", error=str(exc)))
                replies.append(
                    ToolMessage(
                        content=f"Error: {exc}",
                        tool_call_id=call["id"],
                        name=TOOL_NAME,
                        status="error",
                    )
                )
                warnings.append(
                    f"Jobs API error for '{record['title']}' page {record['page']}: {exc}"
                )
                continue
            except (ValidationError, ValueError, TypeError) as exc:
                detail = str(exc).splitlines()[0][:160]
                records.append(QueryRecord(**record, status="rejected", error=detail))
                replies.append(
                    ToolMessage(
                        content=f"Invalid arguments: {detail}",
                        tool_call_id=call["id"],
                        name=TOOL_NAME,
                        status="error",
                    )
                )
                continue
            postings.extend(result.postings)
            records.append(
                QueryRecord(
                    **record,
                    status="ok" if result.postings else "empty",
                    results=len(result.postings),
                    total_available=result.total_available,
                    source=result.source,
                )
            )
            if result.skipped_malformed:
                warnings.append(
                    f"Skipped {result.skipped_malformed} malformed postings from the jobs API."
                )
            replies.append(
                ToolMessage(content=str(message.content), tool_call_id=call["id"], name=TOOL_NAME)
            )

        if replies:
            unique = len({p.posting_id for p in [*(state.get("raw_postings") or []), *postings]})
            replies[-1] = replies[-1].model_copy(
                update={
                    "content": (
                        f"{replies[-1].content}\n[Progress: {unique} unique postings collected; target "
                        f"{plan.target_postings}; {max(calls_left, 0)} API calls left in this run.]"
                    )
                }
            )
        return {
            "raw_postings": postings,
            "query_log": records,
            "retrieval_messages": [*messages, *replies],
            "warnings": warnings,
        }

    def deduplicate_postings(self, state: ScoutState) -> dict[str, Any]:
        settings = self.deps.settings
        plan = state["plan"]
        result = deduplicate(
            state.get("raw_postings") or [], plan.title_variants, state["request"].seniority
        )
        relevant = len(result.postings)
        analysed = result.postings[: settings.max_postings_analysed]
        enough = relevant >= settings.min_relevant_postings
        attempt = state.get("search_attempt", 0)
        warnings = []
        if relevant > len(analysed):
            warnings.append(
                f"Analysed the newest {len(analysed)} of {relevant} relevant postings "
                "(MAX_POSTINGS_ANALYSED)."
            )
        if not enough and attempt >= settings.max_broaden_retries:
            warnings.append(
                f"Only {relevant} relevant postings after {attempt + 1} search "
                f"attempts (target {settings.min_relevant_postings}); continuing "
                "with what was found."
            )
        summary = DedupeSummary(
            fetched=result.fetched,
            duplicates_removed=result.duplicates_removed,
            irrelevant=result.irrelevant,
            relevant=relevant,
            analysed=len(analysed),
            enough=enough,
        )
        return {"postings": analysed, "dedupe_summary": summary, "warnings": warnings}

    def broaden_search(self, state: ScoutState) -> dict[str, Any]:
        attempt = state.get("search_attempt", 0) + 1
        plan, _ = broaden_plan(state["plan"], attempt, state["request"].region)
        return {
            "plan": plan,
            "search_attempt": attempt,
            "tool_round": 0,
            "retrieval_done": False,
            "retrieval_messages": [],
        }
