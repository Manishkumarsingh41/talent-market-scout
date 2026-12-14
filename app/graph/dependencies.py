"""Everything the nodes need, built once per graph and injected (easy to fake in tests)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from app.agents.llm import LLMCircuitBreaker, create_chat_model, describe_model
from app.agents.reasoner import LLMReasoner, Reasoner, RuleBasedReasoner
from app.agents.tool_caller import DeterministicToolCaller, LLMToolCaller, ToolCaller
from app.core.config import Settings
from app.tools.adzuna_client import AdzunaClient, JobsClient
from app.tools.job_search_tool import build_search_jobs_tool
from app.tools.mock_jobs import MockJobsClient


@dataclass
class ScoutDependencies:
    settings: Settings
    reasoner: Reasoner
    tool_caller: ToolCaller
    jobs_client: JobsClient
    search_tool: BaseTool
    llm_mode: str
    clock: Callable[[], datetime]


def create_jobs_client(settings: Settings) -> JobsClient:
    if settings.resolved_jobs_mode == "live":
        settings.validate_runtime()
        return AdzunaClient(
            settings.adzuna_app_id or "",
            settings.adzuna_app_key.get_secret_value() if settings.adzuna_app_key else "",
            base_url=settings.adzuna_base_url,
            timeout_seconds=settings.adzuna_timeout_seconds,
            max_retries=settings.adzuna_max_retries,
        )
    return MockJobsClient()


_UNSET = object()


def build_dependencies(
    settings: Settings,
    *,
    chat_model: BaseChatModel | None | object = _UNSET,
    jobs_client: JobsClient | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ScoutDependencies:
    """Pass `chat_model=None` to force offline mode, or a fake model in tests."""
    model = create_chat_model(settings) if chat_model is _UNSET else chat_model
    client = jobs_client or create_jobs_client(settings)
    tool = build_search_jobs_tool(
        client, settings.adzuna_results_per_page, settings.max_pages_per_query
    )
    deterministic = DeterministicToolCaller(
        settings.adzuna_results_per_page, settings.max_pages_per_query
    )
    if model is None:
        reasoner: Reasoner = RuleBasedReasoner()
        tool_caller: ToolCaller = deterministic
    else:
        # One breaker shared by every LLM caller: a bad key or outage is detected once.
        breaker = LLMCircuitBreaker(
            settings.llm_circuit_threshold, settings.llm_circuit_cooldown_seconds
        )
        reasoner = LLMReasoner(model, breaker)  # type: ignore[arg-type]
        tool_caller = LLMToolCaller(
            model,  # type: ignore[arg-type]
            tool,
            deterministic,
            settings.max_pages_per_query,
            breaker,
        )
    return ScoutDependencies(
        settings=settings,
        reasoner=reasoner,
        tool_caller=tool_caller,
        jobs_client=client,
        search_tool=tool,
        llm_mode=describe_model(settings, model),  # type: ignore[arg-type]
        clock=clock or (lambda: datetime.now(UTC)),
    )
