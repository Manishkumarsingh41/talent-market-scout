import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.core.errors import (
    JobsAPIError,
    JobsAPIRateLimitError,
    JobsAPIResponseError,
    JobsAPITimeoutError,
)
from app.core.logging import redact
from app.tools.adzuna_client import AdzunaClient, JobQuery, normalize_search_payload
from app.tools.job_search_tool import build_search_jobs_tool

FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "adzuna_search_response.json").read_text()
)
QUERY = JobQuery(country_code="in", title="Data Analyst", location="Bangalore")


def client_with(handler, sleeps=None, retries=2) -> AdzunaClient:
    return AdzunaClient(
        "my-app-id",
        "my-secret-key",
        transport=httpx.MockTransport(handler),
        max_retries=retries,
        sleep=(sleeps.append if sleeps is not None else lambda _: None),
    )


def test_normalisation_of_fixture_payload():
    result = normalize_search_payload(FIXTURE, QUERY, source="adzuna")
    assert result.total_available == 1240
    assert result.skipped_malformed == 3
    first, second, third = result.postings
    assert first.title == "Data Analyst"  # HTML highlighting stripped
    assert "& Excel" in first.description
    assert first.posting_id == "adzuna:4401" and first.salary.currency == "INR"
    assert first.created_at.isoformat().startswith("2026-12-08")
    assert second.salary.is_predicted is True
    assert third.salary is None and third.created_at is None


def test_normalized_posting_urls_do_not_retain_adzuna_credentials():
    payload = json.loads(json.dumps(FIXTURE))
    payload["results"][0]["redirect_url"] = (
        "https://www.adzuna.in/details/4401?utm_source=my-app-id&app_key=my-secret-key&ref=job"
    )

    result = normalize_search_payload(
        payload,
        QUERY,
        source="adzuna",
        sensitive_values=("my-app-id", "my-secret-key"),
    )

    assert result.postings[0].url == "https://www.adzuna.in/details/4401?ref=job"
    assert "my-app-id" not in result.postings[0].url
    assert "my-secret-key" not in result.postings[0].url


def test_query_parameters_and_pagination():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=FIXTURE)

    client_with(handler).search(QUERY.model_copy(update={"page": 3}))
    assert seen["path"].endswith("/in/search/3")
    assert seen["params"]["title_only"] == "Data Analyst"
    assert seen["params"]["where"] == "Bangalore"
    assert seen["params"]["results_per_page"] == "50"
    client_with(handler).search(QUERY.model_copy(update={"title_only": False, "location": None}))
    assert seen["params"]["what"] == "Data Analyst" and "where" not in seen["params"]


def test_rate_limit_is_retried_using_retry_after():
    responses = [
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(200, json=FIXTURE),
    ]
    sleeps: list[float] = []
    result = client_with(lambda r: responses.pop(0), sleeps).search(QUERY)
    assert len(result.postings) == 3 and sleeps == [2.0]


def test_persistent_rate_limit_raises():
    with pytest.raises(JobsAPIRateLimitError):
        client_with(lambda r: httpx.Response(429)).search(QUERY)


def test_timeout_raises_after_retries():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    sleeps: list[float] = []
    with pytest.raises(JobsAPITimeoutError):
        client_with(handler, sleeps).search(QUERY)
    assert len(sleeps) == 2


def test_server_errors_and_bad_payloads():
    with pytest.raises(JobsAPIResponseError, match="HTTP 503"):
        client_with(lambda r: httpx.Response(503)).search(QUERY)
    with pytest.raises(JobsAPIResponseError, match="not JSON"):
        client_with(lambda r: httpx.Response(200, text="<html>")).search(QUERY)
    with pytest.raises(JobsAPIResponseError, match="results"):
        client_with(lambda r: httpx.Response(200, json={"count": 1})).search(QUERY)


def test_bad_credentials_are_not_retried_and_never_leak():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401)

    with pytest.raises(JobsAPIResponseError) as info:
        client_with(handler).search(QUERY)
    assert len(calls) == 1
    assert "my-secret-key" not in str(info.value) and "credentials" in str(info.value)


def test_empty_results_are_valid():
    result = client_with(lambda r: httpx.Response(200, json={"count": 0, "results": []})).search(
        QUERY
    )
    assert result.postings == [] and result.total_available == 0


def test_missing_credentials_and_bad_country():
    with pytest.raises(JobsAPIError):
        AdzunaClient("", "")
    with pytest.raises(ValidationError):
        JobQuery(country_code="xx", title="Data Analyst")


def test_redaction():
    text = "GET https://api.adzuna.com/v1/api/jobs/in/search/1?app_id=abc&app_key=s3cr3t&what=x"
    cleaned = redact(text)
    assert "s3cr3t" not in cleaned and "abc" not in cleaned and "what=x" in cleaned


def test_tool_returns_summary_and_artifact():
    tool = build_search_jobs_tool(client_with(lambda r: httpx.Response(200, json=FIXTURE)), 50, 5)
    message = tool.invoke(
        {
            "type": "tool_call",
            "id": "1",
            "name": "search_jobs",
            "args": {"title": "Data Analyst", "country_code": "in"},
        }
    )
    assert "1240 matching ads" in message.content and "3 malformed" in message.content
    assert len(message.artifact.postings) == 3
    with pytest.raises(ValueError):
        tool.invoke({"title": "Data Analyst", "country_code": "in", "page": 9})


def test_adzuna_error_payloads_are_explained():
    body = {"exception": "AUTH_FAIL", "display": "Authorisation failed"}
    with pytest.raises(JobsAPIResponseError, match="AUTH_FAIL"):
        client_with(lambda r: httpx.Response(200, json=body)).search(QUERY)
    bad_param = {"exception": "BAD_PARAM", "display": "results_per_page too large"}
    with pytest.raises(JobsAPIResponseError, match="HTTP 400: BAD_PARAM"):
        client_with(lambda r: httpx.Response(400, json=bad_param)).search(QUERY)


def test_each_call_is_logged_without_credentials(caplog):
    caplog.set_level("INFO", logger="app.tools.adzuna_client")
    client_with(lambda r: httpx.Response(200, json=FIXTURE)).search(QUERY)
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "Data Analyst" in logged and "3 results" in logged and "1240 total" in logged
    assert "my-secret-key" not in logged and "my-app-id" not in logged
