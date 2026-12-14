"""End-to-end graph runs (offline reasoner; mock or fake jobs clients)."""

import math

from langgraph.types import Command

from app.core.errors import JobsAPIRateLimitError, JobsAPITimeoutError
from app.graph.builder import run_config
from app.graph.checkpoint import create_checkpointer
from app.schemas.request import RunOptions
from tests.fixtures.fakes import StaticJobsClient, make_posting


def test_clear_request_skips_the_pause_and_batches_more_than_200_postings(make_graph):
    graph, deps = make_graph()
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("clear"))
    assert "__interrupt__" not in result
    assert result["clarifications"] == []
    postings = result["postings"]
    assert len(postings) > 200
    ids = [p.posting_id for p in postings]
    assert len(ids) == len(set(ids))
    reports = result["batch_reports"]
    assert len(reports) == math.ceil(len(postings) / deps.settings.batch_size) > 1
    assert sum(r.postings for r in reports) == len(postings)
    assert result["stats"].analysed_posting_ids == ids
    brief = result["brief"]
    assert brief.run_notes.postings_analysed == len(postings)
    assert brief.run_notes.is_demo_data and brief.run_notes.questions_asked == []
    assert all(i.supporting_postings <= len(postings) for i in brief.insights)
    assert brief.hiring_outlook.label in ("Favourable", "Competitive", "Hard to fill")
    assert "MOCK DEMONSTRATION DATA" in result["markdown"]
    assert brief.run_notes.evidence_status == "mock_demonstration_data"
    assert all(i.basis and i.fact_id for i in brief.insights)


def test_ambiguous_request_pauses_and_resumes_on_the_same_thread(make_graph):
    graph, _ = make_graph()
    config = run_config("ambiguous")
    first = graph.invoke({"request_text": "Engineer, Texas"}, config)
    payload = first["__interrupt__"][0].value
    assert payload["type"] == "clarification" and 1 <= len(payload["questions"]) <= 3
    assert graph.get_state(config).next == ("clarify_request",)
    assert "brief" not in first

    result = graph.invoke(
        Command(resume={"answers": {"role": "Software Engineer", "location": "All of Texas"}}),
        config,
    )
    assert "__interrupt__" not in result
    assert result["request"].role == "Software Engineer"
    asked = result["brief"].run_notes.questions_asked
    assert [qa.answer for qa in asked] == ["Software Engineer", "All of Texas"]
    assert result["plan"].location == "Texas"


def test_vague_answers_get_a_second_round_then_explicit_assumptions(make_graph):
    graph, _ = make_graph()
    config = run_config("vague")
    graph.invoke({"request_text": "Engineer, Texas"}, config)
    second = graph.invoke(
        Command(resume={"answers": {"role": "not sure", "location": "any"}}), config
    )
    payload = second["__interrupt__"][0].value
    assert payload["round"] == 2 and [q["id"] for q in payload["questions"]] == ["role"]
    final = graph.invoke(Command(resume={"answers": {"role": "idk"}}), config)
    assert "__interrupt__" not in final
    assert final["clarification_round"] == 2
    assert any("stayed broad" in a for a in final["brief"].run_notes.assumptions)


def test_malformed_resume_value_is_treated_as_no_answer(make_graph):
    graph, _ = make_graph()
    config = run_config("malformed-resume")
    graph.invoke({"request_text": "Engineer, Bangalore"}, config)
    again = graph.invoke(Command(resume=["not", "a", "dict"]), config)
    assert again["__interrupt__"][0].value["round"] == 2


def test_unknown_thread_has_no_state(make_graph):
    graph, _ = make_graph()
    graph.invoke({"request_text": "Engineer, Texas"}, run_config("real"))
    snapshot = graph.get_state(run_config("does-not-exist"))
    assert snapshot.values == {} and not snapshot.interrupts


def test_paused_run_survives_a_restart_with_the_sqlite_checkpointer(make_graph, settings):
    durable = settings.model_copy(update={"checkpoint_backend": "sqlite"})
    graph, _ = make_graph(settings_override=durable)
    config = run_config("durable")
    graph.invoke({"request_text": "Engineer, Texas"}, config)
    restarted, _ = make_graph(settings_override=durable, checkpointer=create_checkpointer(durable))
    assert restarted.get_state(config).interrupts
    result = restarted.invoke(
        Command(resume={"answers": {"role": "civil", "location": "Houston"}}), config
    )
    assert result["request"].role == "Civil Engineer" and result["brief"]


def test_plan_review_pause_lets_the_user_edit_the_plan(make_graph):
    graph, _ = make_graph()
    config = run_config("plan-review")
    first = graph.invoke(
        {
            "request_text": "Data Analyst, Bangalore",
            "options": RunOptions(require_plan_approval=True),
        },
        config,
    )
    payload = first["__interrupt__"][0].value
    assert payload["type"] == "plan_review" and not first.get("query_log")
    result = graph.invoke(
        Command(
            resume={
                "action": "edit",
                "plan": {"title_variants": ["Data Analyst"], "max_days_old": 14},
            }
        ),
        config,
    )
    assert {r.title for r in result["query_log"]} == {"Data Analyst"}
    assert {r.max_days_old for r in result["query_log"]} == {14}
    assert any("edited the search plan" in a for a in result["brief"].run_notes.assumptions)


def test_too_few_postings_broadens_at_most_twice_then_discloses(make_graph):
    client = StaticJobsClient([make_posting(i) for i in range(5)])
    graph, _ = make_graph(jobs_client=client)
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("thin"))
    assert result["search_attempt"] == 2
    assert {r.attempt for r in result["query_log"]} == {0, 1, 2}
    assert len(result["plan"].broadening_steps) == 2
    assert result["plan"].location == "Karnataka"  # retry 2 widened city -> region
    brief = result["brief"]
    assert brief.run_notes.limited_sample and brief.run_notes.search_attempts == 3
    sample = [i for i in brief.insights if i.dimension == "sample"]
    assert sample and sample[0].confidence == "Low"
    assert all(i.confidence != "High" for i in brief.insights)
    assert brief.hiring_outlook.label == "Hard to fill"
    assert any("continuing with what was found" in w for w in brief.run_notes.warnings)


def test_rate_limits_do_not_crash_the_run(make_graph):
    client = StaticJobsClient(
        error=JobsAPIRateLimitError("Jobs API rate limit reached (HTTP 429).")
    )
    graph, _ = make_graph(jobs_client=client)
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("429"))
    brief = result["brief"]
    assert brief.run_notes.postings_analysed == 0
    assert brief.hiring_outlook.confidence == "Low"
    assert any("rate limit" in w for w in brief.run_notes.warnings)
    statuses = {r.status for r in result["query_log"]}
    assert "error" in statuses and "rejected" in statuses  # later calls in the round skipped
    assert len(client.queries) == 3  # one real call per attempt; the rest were skipped


def test_partial_api_failures_continue_with_the_rest(make_graph):
    postings = [make_posting(i, title="Data Analyst") for i in range(60)]
    client = StaticJobsClient(
        postings, fail_titles={"Reporting Analyst": JobsAPITimeoutError("Jobs API timed out.")}
    )
    graph, _ = make_graph(jobs_client=client)
    result = graph.invoke({"request_text": "Data Analyst, Bangalore"}, run_config("partial"))
    assert result["brief"].run_notes.postings_analysed == 60
    assert any("timed out" in w for w in result["brief"].run_notes.warnings)


def test_currency_preference_is_remembered_per_user(make_graph):
    graph, _ = make_graph()
    graph.invoke(
        {"request_text": "Data Analyst, Bangalore, INR", "user_id": "asha"}, run_config("pref-1")
    )
    remembered = graph.invoke(
        {"request_text": "Data Analyst, Pune", "user_id": "asha"}, run_config("pref-2")
    )
    assert remembered["request"].currency == "INR"
    assert remembered["request"].currency_source == "memory"
    other = graph.invoke(
        {"request_text": "Data Analyst, Pune", "user_id": "ravi"}, run_config("pref-3")
    )
    assert other["request"].currency_source is None


def test_plan_edit_reports_only_fields_that_changed(make_graph):
    graph, _ = make_graph()
    config = run_config("plan-unchanged")
    first = graph.invoke(
        {
            "request_text": "Data Analyst, Bangalore",
            "options": RunOptions(require_plan_approval=True),
        },
        config,
    )
    plan = first["__interrupt__"][0].value["plan"]
    result = graph.invoke(
        Command(
            resume={
                "action": "edit",
                "plan": {
                    "title_variants": plan["title_variants"],
                    "location": plan["location"],
                    "max_days_old": 45,
                    "target_postings": plan["target_postings"],
                },
            }
        ),
        config,
    )
    notes = result["brief"].run_notes.assumptions
    assert "The user edited the search plan (max_days_old)." in notes
