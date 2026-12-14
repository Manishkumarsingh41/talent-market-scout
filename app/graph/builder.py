"""Assembles the LangGraph StateGraph."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore

from app.graph.dependencies import ScoutDependencies
from app.graph.nodes.analysis import AnalysisNodes
from app.graph.nodes.brief import BriefNodes
from app.graph.nodes.request import RequestNodes
from app.graph.nodes.search import SearchNodes
from app.graph.routing import (
    make_route_after_dedupe,
    route_after_clarity,
    route_after_fetch,
    route_after_plan,
    route_after_validation,
)
from app.graph.state import BatchInput, ScoutState

RECURSION_LIMIT = 100


def build_graph(
    deps: ScoutDependencies, checkpointer: BaseCheckpointSaver, store: BaseStore | None = None
) -> CompiledStateGraph:
    request_nodes = RequestNodes(deps)
    search_nodes = SearchNodes(deps)
    analysis_nodes = AnalysisNodes(deps)
    brief_nodes = BriefNodes(deps)

    graph = StateGraph(ScoutState)
    graph.add_node("intake_request", request_nodes.intake_request)
    graph.add_node("check_request_clarity", request_nodes.check_request_clarity)
    graph.add_node("clarify_request", request_nodes.clarify_request)
    graph.add_node("plan_search", search_nodes.plan_search)
    graph.add_node("review_search_plan", search_nodes.review_search_plan)
    graph.add_node("fetch_job_postings", search_nodes.fetch_job_postings)
    graph.add_node("execute_job_search", search_nodes.execute_job_search)
    graph.add_node("deduplicate_postings", search_nodes.deduplicate_postings)
    graph.add_node("broaden_search", search_nodes.broaden_search)
    graph.add_node("analyse_batch", analysis_nodes.analyse_batch, input_schema=BatchInput)
    graph.add_node("merge_analysis", analysis_nodes.merge_analysis)
    graph.add_node("generate_market_brief", brief_nodes.generate_market_brief)
    graph.add_node("validate_output", brief_nodes.validate_output)

    graph.add_edge(START, "intake_request")
    graph.add_edge("intake_request", "check_request_clarity")
    graph.add_conditional_edges(
        "check_request_clarity", route_after_clarity, ["clarify_request", "plan_search"]
    )
    graph.add_edge("clarify_request", "check_request_clarity")
    graph.add_conditional_edges(
        "plan_search", route_after_plan, ["review_search_plan", "fetch_job_postings"]
    )
    graph.add_edge("review_search_plan", "fetch_job_postings")
    graph.add_conditional_edges(
        "fetch_job_postings", route_after_fetch, ["execute_job_search", "deduplicate_postings"]
    )
    graph.add_edge("execute_job_search", "fetch_job_postings")
    graph.add_conditional_edges(
        "deduplicate_postings",
        make_route_after_dedupe(deps.settings),
        ["broaden_search", "analyse_batch", "merge_analysis"],
    )
    graph.add_edge("broaden_search", "fetch_job_postings")
    graph.add_edge("analyse_batch", "merge_analysis")
    graph.add_edge("merge_analysis", "generate_market_brief")
    graph.add_edge("generate_market_brief", "validate_output")
    graph.add_conditional_edges(
        "validate_output", route_after_validation, ["generate_market_brief", END]
    )
    return graph.compile(checkpointer=checkpointer, store=store)


def run_config(thread_id: str, max_concurrency: int = 4) -> dict:
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
        "max_concurrency": max_concurrency,
    }
