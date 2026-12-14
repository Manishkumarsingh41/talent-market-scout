"""Edge cases added during the final audit: niche/empty markets, two pauses in one run,
>200 postings through the LLM path, duplicate tool calls, LLM outages, live checks."""

import json
import time
from pathlib import Path

import httpx
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from app.graph.builder import run_config
from app.schemas.request import RunOptions
from app.services.live_check import check_adzuna, check_llm_structured, check_llm_tool_calling
from app.tools.adzuna_client import AdzunaClient
from tests.fixtures.fakes import ScriptedChatModel, StaticJobsClient, make_posting, structured

FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "adzuna_search_response.json").read_text()
)


def plan_from(message: HumanMessage) -> dict:
    return json.loads(message.content.split("\n", 1)[1])


def calls_for(plan: dict, pages: list[tuple[str, int]]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_jobs",
                "id": f"c{i}",
                "type": "tool_call",
                "args": {
                    "title": title,
                    "country_code": plan["country_code"],
                    "location": plan["location"],
                    "page": page,
                    "max_days_old": plan["max_days_old"],
                    "title_only": True,
                },
            }
            for i, (title, page) in enumerate(pages)
        ],
    )


# --- markets with little or no data --------------------------------------------------


def test_niche_role_in_a_small_location_with_the_mock_source(make_graph):
    graph, _ = make_graph()
    result = graph.invoke({"request_text": "Underwater Welder, Shimla"}, run_config("niche"))
    brief = result["brief"]
    assert result["search_attempt"] == 2  # broadened twice
    assert brief.run_notes.limited_sample and brief.run_notes.postings_analysed < 30
    assert brief.run_notes.evidence_status == "mock_demonstration_data"
    assert any(i.dimension == "sample" and i.confidence == "Low" for i in brief.insights)
    assert len(result["plan"].broadening_steps) == 2


def test_empty_results_are_reported_as_no_postings_found(make_graph):
    graph, _ = make_graph(jobs_client=StaticJobsClient([]))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("empty"))
    brief = result["brief"]
    assert brief.run_notes.evidence_status == "no_postings_found"
    assert brief.run_notes.postings_analysed == 0 and brief.sources == []
    assert brief.hiring_outlook.label == "Hard to fill" and brief.hiring_outlook.confidence == "Low"
    assert brief.recommendations.salary_band is None
    assert "No matching postings were found" in result["markdown"]


def test_total_api_failure_is_reported_as_such(make_graph):
    from app.core.errors import JobsAPITimeoutError

    graph, _ = make_graph(
        jobs_client=StaticJobsClient(error=JobsAPITimeoutError("Jobs API timed out."))
    )
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("down"))
    notes = result["brief"].run_notes
    assert notes.evidence_status == "jobs_api_failed"
    assert notes.api_calls == notes.api_errors > 0
    assert "jobs API failed for every request" in result["markdown"]


# --- human-in-the-loop -----------------------------------------------------------------


def test_two_pauses_in_one_run_keep_all_previous_state(make_graph):
    graph, _ = make_graph()
    config = run_config("two-pauses")
    first = graph.invoke(
        {
            "request_text": "Engineer, Texas",
            "user_id": "priya",
            "options": RunOptions(require_plan_approval=True),
        },
        config,
    )
    assert first["__interrupt__"][0].value["type"] == "clarification"

    second = graph.invoke(
        Command(resume={"answers": {"role": "Electrical Engineer", "location": "Austin"}}), config
    )
    assert second["__interrupt__"][0].value["type"] == "plan_review"
    snapshot = graph.get_state(config).values
    assert snapshot["user_id"] == "priya" and snapshot["request_text"] == "Engineer, Texas"
    assert snapshot["options"].require_plan_approval is True
    assert snapshot["request"].role == "Electrical Engineer"
    assert snapshot["request"].location == "Austin"
    assert len(snapshot["clarifications"]) == 2 and not snapshot.get("query_log")

    final = graph.invoke(Command(resume={"action": "approve"}), config)
    notes = final["brief"].run_notes
    assert [qa.answer for qa in notes.questions_asked] == ["Electrical Engineer", "Austin"]
    assert any("approved by the user" in a for a in notes.assumptions)
    assert final["plan"].location == "Austin"


# --- LLM paths ---------------------------------------------------------------------------


def test_more_than_200_postings_through_the_llm_path(make_graph):
    postings = [make_posting(i, description="SQL, Python and Tableau.") for i in range(230)]
    client = StaticJobsClient(postings)
    turns = {"n": 0}
    skill_batches = []

    def respond(messages, tools):
        if "search_jobs" in tools:
            turns["n"] += 1
            plan = plan_from(next(m for m in messages if isinstance(m, HumanMessage)))
            if turns["n"] == 1:
                return calls_for(plan, [(t, 1) for t in plan["title_variants"]])
            if turns["n"] == 2:
                return calls_for(plan, [(plan["title_variants"][0], p) for p in range(2, 6)])
            return AIMessage(content="Enough postings collected.")
        name = tools[0]
        payload = json.loads(messages[1].content) if messages[1].content.startswith("[") else None
        if name == "SkillExtractionBatch":
            skill_batches.append(len(payload))
            return structured(
                name, {"items": [{"posting_id": p["id"], "skills": ["SQL"]} for p in payload]}
            )
        return structured(name, {"unexpected": True})  # titles + brief fall back

    graph, deps = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("llm-230"))
    assert len(result["postings"]) == 230
    assert sorted(skill_batches) == [30, 50, 50, 50, 50]  # five parallel Send batches
    assert result["stats"].skills.methods == {"llm+lexicon": 230}
    assert result["brief"].run_notes.postings_analysed == 230


def test_duplicate_tool_calls_are_rejected_without_spending_api_calls(make_graph):
    client = StaticJobsClient([make_posting(i) for i in range(40)])
    turns = {"n": 0}

    def respond(messages, tools):
        if "search_jobs" in tools:
            turns["n"] += 1
            plan = plan_from(next(m for m in messages if isinstance(m, HumanMessage)))
            if turns["n"] <= 2:  # the second turn repeats the first one exactly
                return calls_for(plan, [(plan["title_variants"][0], 1)])
            return AIMessage(content="done")
        return structured(tools[0], {"unexpected": True})

    graph, _ = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("dupes"))
    assert len(client.queries) == 1
    rejected = [r for r in result["query_log"] if r.status == "rejected"]
    assert rejected and "already made" in rejected[0].error
    replies = [m for m in result["retrieval_messages"] if isinstance(m, ToolMessage)]
    assert any("already made" in m.content for m in replies)


def test_an_invalid_llm_key_is_detected_once_and_the_run_still_finishes(make_graph):
    def respond(messages, tools):
        raise RuntimeError("400 API key not valid. Please pass a valid API key.")

    model = ScriptedChatModel(responder=respond)
    graph, _ = make_graph(
        jobs_client=StaticJobsClient([make_posting(i) for i in range(60)]), chat_model=model
    )
    started = time.time()
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("bad-key"))
    assert len(model.calls) == 1  # the breaker stops every later LLM call
    assert time.time() - started < 10
    warnings = " ".join(result["brief"].run_notes.warnings)
    assert "rejected the API key" in warnings
    assert result["brief"].run_notes.postings_analysed == 60


# --- live check command (with fakes; the real check needs credentials) --------------


def test_live_checks_report_verified_failed_and_skipped(settings):
    ok = AdzunaClient(
        "id",
        "key",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=FIXTURE)),
        sleep=lambda _: None,
    )
    assert check_adzuna(settings, ok).status == "VERIFIED"
    denied = AdzunaClient(
        "id",
        "key",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(401, json={"exception": "AUTH_FAIL"})
        ),
        sleep=lambda _: None,
    )
    failed = check_adzuna(settings, denied)
    assert failed.status == "FAILED" and "credentials" in failed.detail
    assert check_adzuna(settings).status == "SKIPPED"

    good = ScriptedChatModel(
        responder=lambda m, t: (
            structured(
                "TitleSuggestions", {"primary_titles": ["Data Analyst"], "fallback_titles": []}
            )
            if t == ["TitleSuggestions"]
            else AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_jobs",
                        "id": "1",
                        "type": "tool_call",
                        "args": {"title": "Data Analyst", "country_code": "in"},
                    }
                ],
            )
        )
    )
    assert check_llm_structured(settings, good).status == "VERIFIED"
    assert check_llm_tool_calling(settings, good).status == "VERIFIED"
    silent = ScriptedChatModel(responder=lambda m, t: AIMessage(content="I won't call tools."))
    assert check_llm_tool_calling(settings, silent).status == "FAILED"
    assert check_llm_structured(settings).status == "SKIPPED"
