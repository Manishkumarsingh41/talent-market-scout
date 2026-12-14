"""Test doubles: a scripted chat model that supports tool binding, and fake jobs clients."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field

from app.schemas.postings import JobPosting, SalaryInfo, SearchResult
from app.tools.adzuna_client import JobQuery

NOW = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)

Responder = Callable[[list[BaseMessage], list[str]], AIMessage]


class ScriptedChatModel(BaseChatModel):
    """Chat model whose replies come from a Python function.

    It implements bind_tools, so both `with_structured_output` (which LangChain implements
    via tool calling) and real tool calling go through the same code paths as a provider
    model would.
    """

    responder: Any
    calls: list[tuple[list[str], int]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self.bind(tools=[convert_to_openai_tool(t) for t in tools], **kwargs)

    def _generate(
        self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any
    ) -> ChatResult:
        names = [t["function"]["name"] for t in kwargs.get("tools", [])]
        self.calls.append((names, len(messages)))
        message = self.responder(messages, names)
        return ChatResult(generations=[ChatGeneration(message=message)])


def structured(name: str, args: dict[str, Any]) -> AIMessage:
    """Reply that LangChain's structured-output parser turns into the named schema."""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"call_{name}", "type": "tool_call"}],
    )


def make_posting(
    index: int,
    *,
    title: str = "Data Analyst",
    company: str | None = None,
    days_old: float = 2,
    description: str = "SQL and Excel required.",
    salary: SalaryInfo | None = None,
    source: str = "adzuna",
) -> JobPosting:
    return JobPosting(
        posting_id=f"{source}:{index}",
        source=source,
        source_id=str(index),
        title=title,
        company=company if company is not None else f"Company {index % 7}",
        location="Bangalore",
        description=f"{description} Ref {index}.",
        url=f"https://example.invalid/job/{index}",
        created_at=NOW - timedelta(days=days_old),
        salary=salary,
    )


class StaticJobsClient:
    """Returns the same fixed postings for every query, paginated; can raise errors."""

    source = "adzuna"

    def __init__(
        self,
        postings: list[JobPosting] | None = None,
        error: Exception | None = None,
        fail_titles: dict[str, Exception] | None = None,
    ) -> None:
        self.postings = postings or []
        self.error = error
        self.fail_titles = fail_titles or {}
        self.queries: list[JobQuery] = []

    def search(self, query: JobQuery) -> SearchResult:
        self.queries.append(query)
        if self.error:
            raise self.error
        if query.title in self.fail_titles:
            raise self.fail_titles[query.title]
        start = (query.page - 1) * query.results_per_page
        page = self.postings[start : start + query.results_per_page]
        return SearchResult(
            postings=page, total_available=len(self.postings), page=query.page, source="adzuna"
        )
