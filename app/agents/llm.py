"""Chat model factory, a circuit breaker, and a structured-output helper with retries."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import ConfigurationError, LLMOutputError
from app.core.logging import redact

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_PROVIDER_PACKAGES = {
    "google_genai": "langchain-google-genai",
    "openai": "langchain-openai",
    "anthropic": "langchain-anthropic",
}
# Error text that means retrying will not help (bad key, missing model, no quota).
_FATAL_MARKERS = {
    "api key not valid": "the provider rejected the API key (check GOOGLE_API_KEY)",
    "api_key_invalid": "the provider rejected the API key (check GOOGLE_API_KEY)",
    "permission_denied": "the API key lacks permission for this model",
    "unauthenticated": "the provider rejected the API key",
    r"\b401\b": "the provider rejected the API key",
    r"\b403\b": "the API key lacks permission for this model",
    "not found": "the configured model is not available to this key (check LLM_MODEL)",
    r"\b404\b": "the configured model is not available to this key (check LLM_MODEL)",
    "resource_exhausted": "the API quota is exhausted",
    "quota": "the API quota is exhausted",
}


_NETWORK_MARKERS = (
    "proxy",
    "connecterror",
    "connectionerror",
    "connection refused",
    "timeout",
    "timed out",
    "name or service not known",
    "temporary failure in name resolution",
    "network is unreachable",
    "ssl",
)


def describe_provider_error(exc: Exception) -> tuple[str, bool]:
    """Return (safe one-line description, is_fatal).

    Network/proxy failures are checked first: a proxy that answers 403 must not be
    reported as a rejected API key.
    """
    text = redact(str(exc))
    lowered = f"{type(exc).__name__} {text}".lower()
    if any(marker in lowered for marker in _NETWORK_MARKERS):
        return f"could not reach the LLM provider (network or proxy) [{type(exc).__name__}]", False
    for marker, meaning in _FATAL_MARKERS.items():
        if re.search(marker, lowered):
            return f"{meaning} [{type(exc).__name__}]", True
    return f"{type(exc).__name__}: {text[:160]}", False


class LLMCircuitBreaker:
    """Stops calling the model after repeated provider failures.

    Without it, a bad key or an outage costs a full set of SDK retries on every call
    (one per batch, one per tool round...). Once open, calls fail fast with the original
    reason so the caller can use its rule-based fallback; it closes after a cooldown.
    Only provider errors count; invalid structured output does not.
    """

    def __init__(
        self,
        threshold: int = 3,
        cooldown_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = threshold
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._failures = 0
        self._open_until = 0.0
        self._reason = ""
        self._lock = threading.Lock()

    def check(self) -> None:
        with self._lock:
            if self._open_until and self._clock() < self._open_until:
                raise LLMOutputError(f"LLM unavailable: {self._reason}")
            if self._open_until:  # cooldown over: allow a trial call
                self._open_until = 0.0
                self._failures = 0

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0

    def record_failure(self, reason: str, fatal: bool) -> None:
        with self._lock:
            self._failures += 1
            self._reason = reason
            if fatal or self._failures >= self._threshold:
                self._open_until = self._clock() + self._cooldown
                logger.error("LLM circuit opened: %s", reason)

    @property
    def is_open(self) -> bool:
        with self._lock:
            return bool(self._open_until) and self._clock() < self._open_until


def create_chat_model(settings: Settings) -> BaseChatModel | None:
    """Return the configured chat model, or None for the offline (rule-based) mode."""
    provider = settings.resolved_llm_provider
    if provider == "offline":
        return None
    settings.validate_runtime()
    secrets = {
        "google_genai": settings.google_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
    }
    secret = secrets[provider]
    kwargs: dict[str, Any] = {
        "timeout": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
        ("google_api_key" if provider == "google_genai" else "api_key"): (
            secret.get_secret_value() if secret else None
        ),
    }
    if settings.llm_temperature is not None:
        kwargs["temperature"] = settings.llm_temperature
    if (
        provider == "google_genai"
        and settings.llm_thinking_level
        and settings.llm_model.startswith("gemini-3")
    ):
        kwargs["thinking_level"] = settings.llm_thinking_level
    try:
        return init_chat_model(settings.llm_model, model_provider=provider, **kwargs)
    except ImportError as exc:
        raise ConfigurationError(
            f"LLM_PROVIDER={provider} needs the '{_PROVIDER_PACKAGES[provider]}' package."
        ) from exc


def describe_model(settings: Settings, model: BaseChatModel | None) -> str:
    if model is None:
        return "offline (rule-based reasoner, no LLM calls)"
    if settings.resolved_llm_provider == "offline":
        return f"injected model ({type(model).__name__})"
    return f"{settings.resolved_llm_provider}:{settings.llm_model}"


def invoke_structured(
    model: BaseChatModel,
    schema: type[T],
    messages: Sequence[BaseMessage],
    attempts: int = 2,
    breaker: LLMCircuitBreaker | None = None,
) -> T:
    """Call the model with Pydantic structured output.

    If the provider errors or the output fails validation, retry with the validation
    error fed back. Raises LLMOutputError when every attempt fails (or the circuit is
    open), so the caller can switch to its deterministic fallback.
    """
    runnable = model.with_structured_output(schema, include_raw=True)
    history: list[BaseMessage] = list(messages)
    last_error = "no attempt made"
    for attempt in range(1, attempts + 1):
        if breaker:
            breaker.check()
        try:
            output = runnable.invoke(history)
        except Exception as exc:  # provider/network errors vary by SDK
            last_error, fatal = describe_provider_error(exc)
            logger.warning(
                "LLM call for %s failed (attempt %d): %s", schema.__name__, attempt, last_error
            )
            if breaker:
                breaker.record_failure(last_error, fatal)
            if fatal:
                break
            continue
        if breaker:
            breaker.record_success()
        parsed = output.get("parsed") if isinstance(output, dict) else output
        if isinstance(parsed, schema):
            return parsed
        error = output.get("parsing_error") if isinstance(output, dict) else None
        last_error = f"output did not match {schema.__name__}: {str(error)[:300]}"
        logger.warning("Invalid structured output (attempt %d): %s", attempt, last_error)
        history = [
            *messages,
            HumanMessage(
                content=f"Your previous answer was invalid ({last_error}). "
                "Answer again, following the schema exactly."
            ),
        ]
    raise LLMOutputError(last_error)
