"""The LLM code paths, exercised with a scripted chat model (no network).

ScriptedChatModel implements bind_tools, so `with_structured_output` and real tool
calling run through LangChain exactly as they would with Gemini.
"""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph.builder import run_config
from tests.fixtures.fakes import ScriptedChatModel, StaticJobsClient, make_posting, structured

LONG_REQUEST = (
    "We are looking to bring on a couple of senior data analysts for our Bangalore office"
)


def plan_from(message: HumanMessage) -> dict:
    return json.loads(message.content.split("\n", 1)[1])


def search_calls(plan: dict, country: str | None = None) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_jobs",
                "id": f"call_{i}",
                "type": "tool_call",
                "args": {
                    "title": title,
                    "country_code": country or plan["country_code"],
                    "location": plan["location"],
                    "page": 1,
                    "max_days_old": plan["max_days_old"],
                    "title_only": True,
                },
            }
            for i, title in enumerate(plan["title_variants"])
        ],
    )


class HappyPath:
    """A well-behaved model, except that its first brief invents a number."""

    def __init__(self) -> None:
        self.brief_calls = 0

    def __call__(self, messages, tools):
        if "search_jobs" in tools:
            last = messages[-1]
            return (
                search_calls(plan_from(last))
                if isinstance(last, HumanMessage)
                else AIMessage(content="Collected enough postings.")
            )
        name = tools[0]
        payload = (
            json.loads(messages[1].content)
            if messages[1].content.startswith(("{", "["))
            else messages[1].content
        )
        if name == "ParsedRequest":
            return structured(
                name,
                {
                    "role": "Data Analyst",
                    "location": "Bangalore",
                    "seniority": "senior",
                    "work_mode": "any",
                },
            )
        if name == "TitleSuggestions":
            return structured(
                name,
                {
                    "primary_titles": ["Data Analyst", "BI Analyst"],
                    "fallback_titles": ["Insights Analyst"],
                },
            )
        if name == "SkillExtractionBatch":
            return structured(
                name,
                {
                    "items": [
                        {"posting_id": p["id"], "skills": ["SQL", "Imaginary Skill"]}
                        for p in payload
                    ]
                },
            )
        if name == "BriefDraft":
            self.brief_calls += 1
            facts = payload["facts"]
            summary = (
                "There are 987 openings. Pay is published. SQL leads."
                if self.brief_calls == 1
                else "Demand for senior data analysts is steady. Pay is published by many "
                "employers. SQL is the core skill."
            )
            return structured(
                name,
                {
                    "summary": summary,
                    "insights": [
                        {
                            "fact_id": f["id"],
                            "finding": f["statement"],
                            "explanation": "This shapes how the role should be advertised.",
                        }
                        for f in facts[:6]
                    ],
                    "recommended_title": "Senior Data Analyst",
                    "outlook_reason": payload["hiring_outlook"]["baseline_reason"],
                },
            )
        raise AssertionError(f"unexpected schema {name}")


@pytest.fixture
def client():
    return StaticJobsClient(
        [make_posting(i, description="SQL and Excel required.") for i in range(45)]
    )  # fits on one page of 50


def test_full_run_with_a_tool_calling_model(make_graph, client):
    responder = HappyPath()
    model = ScriptedChatModel(responder=responder)
    graph, _ = make_graph(jobs_client=client, chat_model=model)
    result = graph.invoke({"request_text": LONG_REQUEST}, run_config("llm-happy"))

    assert result["request"].role == "Data Analyst" and result["request"].seniority == "senior"
    # The model chose the calls; the tool executed them against the jobs client.
    assert {q.title for q in client.queries} == set(result["plan"].title_variants)
    assert any(isinstance(m, ToolMessage) for m in result["retrieval_messages"])
    # The first brief invented "987", failed validation and was rewritten by the model.
    assert result["brief_attempts"] == 2 and result["brief_source"] == "llm"
    assert "987" not in result["brief"].summary
    # Skills the posting text does not mention are dropped; counts come from Python.
    skills = result["stats"].skills
    assert "Imaginary Skill" not in {s.skill for s in skills.top_skills}
    assert skills.dropped_unsupported == 45 and skills.methods == {"llm+lexicon": 45}
    assert not any("fell back" in w for w in result["brief"].run_notes.warnings)
    assert result["brief"].run_notes.llm_mode.startswith("injected model")
    called = {name for names, _ in model.calls for name in names}
    assert "RoleReview" not in called  # known titles never need the LLM's opinion


def test_malformed_structured_output_falls_back_to_rules(make_graph, client):
    def respond(messages, tools):
        if "search_jobs" in tools:
            last = messages[-1]
            return (
                search_calls(plan_from(last))
                if isinstance(last, HumanMessage)
                else AIMessage(content="done")
            )
        return structured(tools[0], {"unexpected": True})

    graph, _ = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("llm-bad"))
    warnings = " ".join(result["brief"].run_notes.warnings)
    assert result["brief_source"] == "template"
    assert "Title variants came from rules only" in warnings
    assert "Skill extraction used the lexicon" in warnings
    assert "Brief writing fell back to the template" in warnings
    assert result["stats"].skills.methods == {"lexicon": 45}


def test_provider_errors_never_stop_the_run(make_graph, client):
    def respond(messages, tools):
        raise RuntimeError("provider unavailable")

    graph, _ = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("llm-down"))
    assert result["brief"].run_notes.postings_analysed == 45
    assert any("Tool selection fell back to rules" in w for w in result["brief"].run_notes.warnings)


def test_model_cannot_search_outside_the_plan_country(make_graph, client):
    def respond(messages, tools):
        if "search_jobs" in tools:
            last = messages[-1]
            return (
                search_calls(plan_from(last), country="us")
                if isinstance(last, HumanMessage)
                else AIMessage(content="done")
            )
        return structured(tools[0], {"unexpected": True})

    graph, _ = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("llm-country"))
    assert client.queries == []
    assert {r.status for r in result["query_log"]} == {"rejected"}
    rejected = [m for m in result["retrieval_messages"] if isinstance(m, ToolMessage)]
    assert rejected and "country_code must be 'in'" in rejected[0].content
    assert result["brief"].run_notes.postings_analysed == 0


def test_llm_flags_an_unfamiliar_vague_title(make_graph, client):
    def respond(messages, tools):
        if tools == ["RoleReview"]:
            return structured(
                "RoleReview",
                {
                    "role_is_ambiguous": True,
                    "reason": "Partner is used in many fields.",
                    "role_options": ["Sales Partner", "Law Firm Partner", "Consulting Partner"],
                },
            )
        raise RuntimeError("not needed for this test")

    graph, _ = make_graph(jobs_client=client, chat_model=ScriptedChatModel(responder=respond))
    first = graph.invoke({"request_text": "Associate Partner, Bangalore"}, run_config("llm-review"))
    question = first["__interrupt__"][0].value["questions"][0]
    assert question["field"] == "role" and "Law Firm Partner" in question["options"]
