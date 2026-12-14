"""Decides which `search_jobs` calls to make next.

`LLMToolCaller` binds the tool to the chat model and lets the model choose titles and
pages from the plan and the previous tool results. `DeterministicToolCaller` emits the
same kind of AIMessage tool calls from fixed rules; it is used offline and whenever the
model call fails. Execution of the calls is identical for both (see nodes/search.py).
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

from app.agents import prompts
from app.agents.llm import LLMCircuitBreaker, describe_provider_error
from app.agents.reasoner import Outcome
from app.core.errors import LLMOutputError
from app.schemas.search import QueryRecord, SearchPlan
from app.tools.job_search_tool import TOOL_NAME

PAGES_PER_TITLE_PER_ROUND = 2
RULES_MARKER = {"generated_by": "rules"}


def is_rule_generated(message: BaseMessage) -> bool:
    return (
        isinstance(message, AIMessage) and message.additional_kwargs.get("generated_by") == "rules"
    )


def retrieval_brief(plan: SearchPlan, attempt: int, previous_relevant: int | None) -> HumanMessage:
    """First message of each retrieval attempt: the plan the model must follow."""
    body = {
        "attempt": attempt + 1,
        "country_code": plan.country_code,
        "location": plan.location,
        "location_label": plan.location_label,
        "title_variants": plan.title_variants,
        "max_days_old": plan.max_days_old,
        "title_only": plan.title_only,
        "target_postings": plan.target_postings,
    }
    intro = "Collect job postings for this search plan."
    if previous_relevant is not None:
        intro = (
            f"The previous attempt found only {previous_relevant} relevant postings, so the "
            "plan was broadened. Collect postings for the broadened plan."
        )
    return HumanMessage(content=f"{intro}\n{json.dumps(body, indent=2)}")


class ToolCaller(Protocol):
    def next_calls(
        self,
        *,
        plan: SearchPlan,
        messages: Sequence[BaseMessage],
        attempt_log: Sequence[QueryRecord],
        collected: int,
        calls_left: int,
        attempt: int,
        round_number: int,
    ) -> Outcome[AIMessage]: ...


class DeterministicToolCaller:
    def __init__(self, results_per_page: int, max_pages: int) -> None:
        self._per_page = results_per_page
        self._max_pages = max_pages

    def next_calls(
        self, *, plan, messages, attempt_log, collected, calls_left, attempt, round_number
    ) -> Outcome[AIMessage]:
        wanted: list[tuple[str, int]] = []
        if round_number == 0:
            wanted = [(title, 1) for title in plan.title_variants]
        else:
            estimate = collected
            for title in plan.title_variants:
                records = [r for r in attempt_log if r.title == title]
                if not records or any(r.status in ("error", "rejected") for r in records):
                    continue
                pages_done = max(r.page for r in records)
                total = max((r.total_available or 0) for r in records)
                last_page = min(self._max_pages, math.ceil(total / self._per_page))
                for page in range(
                    pages_done + 1, min(pages_done + PAGES_PER_TITLE_PER_ROUND, last_page) + 1
                ):
                    if estimate >= plan.target_postings:
                        break
                    wanted.append((title, page))
                    estimate += self._per_page
        wanted = wanted[: max(calls_left, 0)]
        if not wanted:
            return Outcome(
                AIMessage(
                    content=f"Retrieval complete: {collected} postings collected.",
                    additional_kwargs=RULES_MARKER,
                )
            )
        calls = [
            {
                "name": TOOL_NAME,
                "args": {
                    "title": title,
                    "country_code": plan.country_code,
                    "location": plan.location,
                    "page": page,
                    "max_days_old": plan.max_days_old,
                    "title_only": plan.title_only,
                },
                "id": f"call_a{attempt}_r{round_number}_{i}",
                "type": "tool_call",
            }
            for i, (title, page) in enumerate(wanted)
        ]
        return Outcome(AIMessage(content="", tool_calls=calls, additional_kwargs=RULES_MARKER))


class LLMToolCaller:
    """Lets the model choose the search_jobs calls.

    If the model fails (or the circuit breaker is open), this round falls back to the
    deterministic caller, and the rest of the attempt stays deterministic: Gemini 3
    validates thought signatures on function calls in the current turn, and rule-made
    calls have none, so handing the conversation back to the model would fail anyway.
    """

    def __init__(
        self,
        model: BaseChatModel,
        tool: BaseTool,
        fallback: DeterministicToolCaller,
        max_pages: int,
        breaker: LLMCircuitBreaker | None = None,
    ) -> None:
        self._model = model.bind_tools([tool])
        self._fallback = fallback
        self._max_pages = max_pages
        self._breaker = breaker or LLMCircuitBreaker()

    def next_calls(
        self, *, plan, messages, attempt_log, collected, calls_left, attempt, round_number
    ) -> Outcome[AIMessage]:
        def fallback(note: str | None) -> Outcome[AIMessage]:
            outcome = self._fallback.next_calls(
                plan=plan,
                messages=messages,
                attempt_log=attempt_log,
                collected=collected,
                calls_left=calls_left,
                attempt=attempt,
                round_number=round_number,
            )
            return Outcome(outcome.value, note)

        if any(is_rule_generated(m) for m in messages):
            return fallback(None)
        system = SystemMessage(
            content=prompts.RETRIEVAL.format(target=plan.target_postings, max_pages=self._max_pages)
        )
        try:
            self._breaker.check()
            response = self._model.invoke([system, *messages])
        except LLMOutputError as exc:  # circuit open
            return fallback(f"Tool selection fell back to rules ({exc}).")
        except Exception as exc:  # provider errors vary; fall back rather than fail the run
            reason, fatal = describe_provider_error(exc)
            self._breaker.record_failure(reason, fatal)
            return fallback(f"Tool selection fell back to rules ({reason}).")
        self._breaker.record_success()
        if not isinstance(response, AIMessage):
            response = AIMessage(content=str(getattr(response, "content", "")))
        return Outcome(response)
