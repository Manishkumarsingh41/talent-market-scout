"""Live connectivity checks for the external services (`python main.py check`).

Each check makes one small real request and reports VERIFIED, FAILED or SKIPPED (no
credentials). Nothing here is mocked: a VERIFIED result means the service answered.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents import prompts
from app.agents.llm import create_chat_model, describe_provider_error, invoke_structured
from app.core.config import Settings
from app.core.errors import ConfigurationError, JobsAPIError, LLMOutputError
from app.schemas.search import TitleSuggestions
from app.tools.adzuna_client import JobQuery, JobsClient
from app.tools.job_search_tool import TOOL_NAME, build_search_jobs_tool
from app.tools.mock_jobs import MockJobsClient

Status = Literal["VERIFIED", "FAILED", "SKIPPED"]


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Status
    detail: str


def check_adzuna(settings: Settings, client: JobsClient | None = None) -> CheckResult:
    name = "Adzuna Jobs API"
    if client is None:
        if not settings.adzuna_credentials_present:
            return CheckResult(name, "SKIPPED", "ADZUNA_APP_ID / ADZUNA_APP_KEY are not set.")
        from app.graph.dependencies import create_jobs_client

        client = create_jobs_client(settings.model_copy(update={"jobs_mode": "live"}))
    if client.source != "adzuna":
        return CheckResult(name, "SKIPPED", "The configured jobs client is the mock source.")
    query = JobQuery(
        country_code="in",
        title="Data Analyst",
        location="Bangalore",
        results_per_page=5,
        max_days_old=30,
    )
    try:
        result = client.search(query)
    except JobsAPIError as exc:
        return CheckResult(name, "FAILED", str(exc))
    if not result.postings:
        return CheckResult(
            name,
            "VERIFIED",
            f"Credentials accepted; 0 postings returned "
            f"(total reported: {result.total_available}).",
        )
    first = result.postings[0]
    return CheckResult(
        name,
        "VERIFIED",
        f"{len(result.postings)} postings returned, {result.total_available} matching ads in "
        f"total. First: '{first.title}' at {first.company or 'unknown employer'} ({first.url})",
    )


def check_llm_structured(settings: Settings, model: BaseChatModel | None = None) -> CheckResult:
    name = "LLM structured output"
    try:
        model = model or create_chat_model(settings)
    except ConfigurationError as exc:
        return CheckResult(name, "FAILED", str(exc))
    if model is None:
        return CheckResult(name, "SKIPPED", "No LLM key configured (offline reasoner in use).")
    try:
        titles = invoke_structured(
            model,
            TitleSuggestions,
            [
                SystemMessage(content=prompts.SUGGEST_TITLES),
                HumanMessage(content='{"role": "Data Analyst", "location": "Bangalore"}'),
            ],
            attempts=1,
        )
    except LLMOutputError as exc:
        return CheckResult(name, "FAILED", str(exc))
    return CheckResult(
        name,
        "VERIFIED",
        f"{settings.llm_model} returned titles: {', '.join(titles.primary_titles)}",
    )


def check_llm_tool_calling(settings: Settings, model: BaseChatModel | None = None) -> CheckResult:
    """The model must choose to call search_jobs. The tool is not executed."""
    name = "LLM tool calling"
    try:
        model = model or create_chat_model(settings)
    except ConfigurationError as exc:
        return CheckResult(name, "FAILED", str(exc))
    if model is None:
        return CheckResult(name, "SKIPPED", "No LLM key configured (offline reasoner in use).")
    tool = build_search_jobs_tool(MockJobsClient(), 50, 5)
    try:
        reply = model.bind_tools([tool]).invoke(
            [
                SystemMessage(content=prompts.RETRIEVAL.format(target=50, max_pages=5)),
                HumanMessage(
                    content='Collect job postings for this search plan.\n{"country_code": '
                    '"in", "location": "Bangalore", "title_variants": '
                    '["Data Analyst"], "max_days_old": 30, "title_only": true, '
                    '"target_postings": 50}'
                ),
            ]
        )
    except Exception as exc:  # provider errors vary
        return CheckResult(name, "FAILED", describe_provider_error(exc)[0])
    calls = [c for c in getattr(reply, "tool_calls", []) if c.get("name") == TOOL_NAME]
    if not calls:
        return CheckResult(name, "FAILED", "The model answered without calling search_jobs.")
    return CheckResult(
        name,
        "VERIFIED",
        f"Model requested {len(calls)} search_jobs call(s), first args: {calls[0].get('args')}",
    )


def run_live_checks(settings: Settings) -> list[CheckResult]:
    return [
        check_adzuna(settings),
        check_llm_structured(settings),
        check_llm_tool_calling(settings),
    ]
