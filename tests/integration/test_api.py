"""FastAPI backend: background execution, the pause/resume protocol and error codes."""

import time

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.main import create_app


@pytest.fixture
def api(settings):
    durable = settings.model_copy(update={"checkpoint_backend": "sqlite", "adzuna_app_id": None})
    with TestClient(create_app(durable)) as client:
        yield client


def wait_for(api, thread_id, timeout=60.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = api.get(f"/runs/{thread_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.1)
    raise AssertionError("run did not settle")


def test_health_reports_modes_without_secrets(api):
    body = api.get("/health").json()
    assert body["status"] == "ok"
    assert body["config"]["jobs_mode"] == "mock" and body["config"]["llm_provider"] == "offline"


def test_api_auth_protects_routes_and_allows_health(settings):
    protected = settings.model_copy(
        update={
            "require_api_auth": True,
            "api_access_token": SecretStr("test-token"),
        }
    )
    with TestClient(create_app(protected)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/graph").status_code == 401
        response = client.get("/graph", headers={"Authorization": "Bearer test-token"})
        assert response.status_code == 200


def test_api_limits_new_runs(settings):
    limited = settings.model_copy(update={"max_runs_per_hour": 1})
    with TestClient(create_app(limited)) as client:
        first = client.post("/runs", json={"request_text": "Data Analyst, Bangalore"})
        second = client.post("/runs", json={"request_text": "Data Analyst, Bangalore"})
        assert first.status_code == 202
        assert second.status_code == 429
        assert second.headers["Retry-After"]


def test_clear_request_runs_to_completion_with_reports(api):
    created = api.post("/runs", json={"request_text": "Data Analyst, Bangalore"})
    assert created.status_code == 202 and created.json()["status"] == "running"
    run = wait_for(api, created.json()["thread_id"])
    assert run["status"] == "completed" and run["pending"] is None
    assert run["outlook"] in ("Favourable", "Competitive", "Hard to fill")
    assert run["stats"]["demand"]["relevant_postings"] == run["postings_analysed"]
    assert [e["node"] for e in run["events"]][:2] == ["intake_request", "check_request_clarity"]
    md = api.get(f"/runs/{run['thread_id']}/report.md")
    assert md.status_code == 200 and md.text.startswith("# Talent market brief")
    js = api.get(f"/runs/{run['thread_id']}/report.json").json()
    assert js["hiring_outlook"]["label"] == run["outlook"]
    assert any(r["thread_id"] == run["thread_id"] for r in api.get("/runs").json())


def test_ambiguous_request_pause_and_resume(api):
    thread_id = api.post("/runs", json={"request_text": "Engineer, Texas"}).json()["thread_id"]
    run = wait_for(api, thread_id)
    assert run["status"] == "awaiting_input" and run["pending"]["type"] == "clarification"
    assert api.get(f"/runs/{thread_id}/report.md").status_code == 409
    bad = api.post(f"/runs/{thread_id}/resume", json={"action": "approve"})
    assert bad.status_code == 422
    resumed = api.post(
        f"/runs/{thread_id}/resume",
        json={"answers": {"role": "Mechanical Engineer", "location": "Dallas"}},
    )
    assert resumed.status_code == 200
    done = wait_for(api, thread_id)
    assert done["status"] == "completed" and done["role"] == "Mechanical Engineer"
    assert api.post(f"/runs/{thread_id}/resume", json={"answers": {}}).status_code == 409
    assert api.post(f"/runs/{thread_id}/continue").status_code == 409


def test_plan_review_through_the_api(api):
    thread_id = api.post(
        "/runs", json={"request_text": "Data Analyst, Pune", "require_plan_approval": True}
    ).json()["thread_id"]
    run = wait_for(api, thread_id)
    assert run["pending"]["type"] == "plan_review"
    invalid = api.post(
        f"/runs/{thread_id}/resume", json={"action": "edit", "plan": {"max_days_old": 0}}
    )
    assert invalid.status_code == 422
    api.post(f"/runs/{thread_id}/resume", json={"action": "approve"})
    assert wait_for(api, thread_id)["status"] == "completed"


def test_wrong_thread_ids_and_bad_payloads(api):
    assert api.get("/runs/" + "0" * 32).status_code == 404
    assert api.post("/runs/" + "0" * 32 + "/resume", json={"answers": {}}).status_code == 404
    assert api.get("/runs/not-a-thread-id").status_code == 422
    assert api.post("/runs", json={"request_text": "   "}).status_code == 422
    assert api.post("/runs", json={"request_text": "x", "currency": "rupees"}).status_code == 422
    assert api.post("/runs", json={"request_text": "x" * 501}).status_code == 422


def test_graph_endpoint_lists_nodes(api):
    body = api.get("/graph").json()
    assert "clarify_request" in body["nodes"] and "analyse_batch" in body["nodes"]
    assert any(e["conditional"] for e in body["edges"])


def test_concurrent_runs_do_not_interfere(api):
    requests = ["Data Analyst, Bangalore", "Civil Engineer, Houston", "Engineer, Texas"]
    ids = [api.post("/runs", json={"request_text": text}).json()["thread_id"] for text in requests]
    runs = [wait_for(api, thread_id) for thread_id in ids]
    assert [r["status"] for r in runs] == ["completed", "completed", "awaiting_input"]
    assert runs[0]["role"] == "Data Analyst" and runs[1]["role"] == "Civil Engineer"
    assert runs[0]["brief"]["run_notes"]["evidence_status"] == "mock_demonstration_data"
