"""Circuit breaker, provider error classification and evidence status."""

import pytest

from app.agents.llm import LLMCircuitBreaker, describe_provider_error, invoke_structured
from app.core.errors import LLMOutputError
from app.schemas.search import TitleSuggestions
from app.services.brief_builder import evidence_status
from tests.fixtures.fakes import ScriptedChatModel


class ProxyError(Exception):
    pass


@pytest.mark.parametrize(
    "exc, fatal, phrase",
    [
        (ProxyError("HTTP 403 from proxy"), False, "network or proxy"),
        (RuntimeError("400 API key not valid. Please pass a valid API key."), True, "API key"),
        (
            RuntimeError("404 models/gemini-x is not found for API version v1beta"),
            True,
            "LLM_MODEL",
        ),
        (RuntimeError("429 RESOURCE_EXHAUSTED"), True, "quota"),
        (RuntimeError("500 internal error"), False, "RuntimeError"),
    ],
)
def test_provider_errors_are_classified(exc, fatal, phrase):
    description, is_fatal = describe_provider_error(exc)
    assert is_fatal is fatal and phrase in description


def test_breaker_opens_after_threshold_and_recovers_after_cooldown():
    now = [0.0]
    breaker = LLMCircuitBreaker(threshold=2, cooldown_seconds=60, clock=lambda: now[0])
    breaker.record_failure("timeout", fatal=False)
    breaker.check()  # still closed
    breaker.record_failure("timeout", fatal=False)
    with pytest.raises(LLMOutputError, match="LLM unavailable: timeout"):
        breaker.check()
    now[0] = 61
    breaker.check()  # cooldown over: trial call allowed
    assert not breaker.is_open


def test_fatal_error_opens_the_breaker_immediately():
    breaker = LLMCircuitBreaker(threshold=5)
    breaker.record_failure("bad key", fatal=True)
    assert breaker.is_open


def test_invoke_structured_stops_on_fatal_errors():
    def respond(messages, tools):
        raise RuntimeError("API key not valid")

    model = ScriptedChatModel(responder=respond)
    breaker = LLMCircuitBreaker()
    with pytest.raises(LLMOutputError, match="API key"):
        invoke_structured(model, TitleSuggestions, [], attempts=3, breaker=breaker)
    assert len(model.calls) == 1  # no pointless retries
    with pytest.raises(LLMOutputError, match="LLM unavailable"):
        invoke_structured(model, TitleSuggestions, [], attempts=3, breaker=breaker)
    assert len(model.calls) == 1  # circuit open: the model is not called again


@pytest.mark.parametrize(
    "source, analysed, calls, errors, expected",
    [
        ("mock", 0, 3, 0, "mock_demonstration_data"),
        ("mock", 50, 3, 0, "mock_demonstration_data"),
        ("adzuna", 40, 5, 2, "live_postings"),
        ("adzuna", 0, 3, 3, "jobs_api_failed"),
        ("adzuna", 0, 3, 0, "no_postings_found"),
        ("adzuna", 0, 0, 0, "no_postings_found"),
    ],
)
def test_evidence_status(source, analysed, calls, errors, expected):
    assert evidence_status(source, analysed, calls, errors) == expected
