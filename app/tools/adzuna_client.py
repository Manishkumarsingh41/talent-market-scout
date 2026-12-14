"""Adzuna Jobs API client (https://developer.adzuna.com/docs/search).

Responsibilities: build validated queries, call the API with timeouts and bounded
retries (429 / 5xx / network errors), and normalise raw results into JobPosting
objects. Credentials travel only in query parameters and are scrubbed from every
error message and log line.
"""

from __future__ import annotations

import html
import logging
import random
import re
import time
from collections.abc import Callable, Collection
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.analysis.geo import ADZUNA_COUNTRIES, currency_for
from app.core.errors import (
    JobsAPIError,
    JobsAPIRateLimitError,
    JobsAPIResponseError,
    JobsAPITimeoutError,
)
from app.core.logging import redact
from app.schemas.postings import JobPosting, SalaryInfo, SearchResult

logger = logging.getLogger(__name__)

_TAG = re.compile(r"<[^>]+>")
MAX_RETRY_SLEEP_SECONDS = 10.0


class JobQuery(BaseModel):
    country_code: str
    title: str = Field(min_length=2, max_length=80)
    location: str | None = Field(None, max_length=80)
    page: int = Field(1, ge=1, le=20)
    results_per_page: int = Field(50, ge=1, le=50)
    max_days_old: int = Field(30, ge=1, le=365)
    title_only: bool = True

    @field_validator("country_code")
    @classmethod
    def _supported_country(cls, value: str) -> str:
        code = value.strip().lower()
        if code not in ADZUNA_COUNTRIES:
            raise ValueError(f"country_code must be one of {sorted(ADZUNA_COUNTRIES)}")
        return code

    @field_validator("title", "location")
    @classmethod
    def _clean(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None


class JobsClient(Protocol):
    source: Literal["adzuna", "mock"]

    def search(self, query: JobQuery) -> SearchResult: ...


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(html.unescape(_TAG.sub(" ", text)).split())


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _positive_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _sanitize_redirect_url(url: str, sensitive_values: Collection[str]) -> str:
    parts = urlsplit(url)
    safe_query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not any(secret and secret in key + value for secret in sensitive_values)
    ]
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(safe_query), parts.fragment)
    )


def normalize_adzuna_job(
    raw: dict[str, Any],
    query_title: str,
    currency: str,
    source: Literal["adzuna", "mock"],
    sensitive_values: Collection[str] = (),
) -> JobPosting:
    """Map one Adzuna result to a JobPosting. Raises ValueError if required fields are missing."""
    if not isinstance(raw, dict):
        raise ValueError("result is not an object")
    source_id = str(raw.get("id") or "").strip()
    title = strip_html(raw.get("title"))
    url = str(raw.get("redirect_url") or "").strip()
    if not source_id or not title or not url.startswith(("http://", "https://")):
        raise ValueError("result is missing id, title or redirect_url")
    company_raw = raw.get("company")
    company = strip_html(company_raw.get("display_name")) if isinstance(company_raw, dict) else ""
    location = raw.get("location") if isinstance(raw.get("location"), dict) else {}
    category = raw.get("category") if isinstance(raw.get("category"), dict) else {}
    salary_min = _positive_float(raw.get("salary_min"))
    salary_max = _positive_float(raw.get("salary_max"))
    salary = None
    if salary_min or salary_max:
        salary = SalaryInfo(
            min_amount=salary_min,
            max_amount=salary_max,
            currency=currency,
            is_predicted=str(raw.get("salary_is_predicted", "0")).strip() == "1",
        )
    area = location.get("area") if isinstance(location.get("area"), list) else []
    return JobPosting(
        posting_id=f"{source}:{source_id}",
        source=source,
        source_id=source_id,
        title=title,
        company=company or None,
        location=strip_html(location.get("display_name")) or None,
        location_area=[str(a) for a in area],
        description=strip_html(raw.get("description"))[:2000],
        url=_sanitize_redirect_url(url, sensitive_values),
        created_at=_parse_datetime(raw.get("created")),
        contract_type=raw.get("contract_type") or None,
        contract_time=raw.get("contract_time") or None,
        category=category.get("label") or None,
        salary=salary,
        query_title=query_title,
    )


def _api_error_text(payload: Any) -> str:
    """Adzuna error bodies look like {"exception": "AUTH_FAIL", "display": "..."}."""
    if not isinstance(payload, dict):
        return "no details"
    parts = [str(payload.get(k)) for k in ("exception", "display") if payload.get(k)]
    return redact(" - ".join(parts))[:200] or "no details"


def normalize_search_payload(
    payload: Any,
    query: JobQuery,
    source: Literal["adzuna", "mock"],
    sensitive_values: Collection[str] = (),
) -> SearchResult:
    """Validate the payload shape and normalise every usable result."""
    if not isinstance(payload, dict):
        raise JobsAPIResponseError("Jobs API returned an unexpected payload (not a JSON object).")
    if "exception" in payload and "results" not in payload:
        raise JobsAPIResponseError(f"Jobs API returned an error: {_api_error_text(payload)}.")
    results = payload.get("results")
    if not isinstance(results, list):
        raise JobsAPIResponseError("Jobs API payload has no 'results' list.")
    currency = currency_for(query.country_code) or "USD"
    postings: list[JobPosting] = []
    skipped = 0
    for raw in results:
        try:
            postings.append(
                normalize_adzuna_job(raw, query.title, currency, source, sensitive_values)
            )
        except (ValueError, TypeError, ValidationError):
            skipped += 1
    count = payload.get("count")
    total = int(count) if isinstance(count, int | float) and count >= 0 else None
    if skipped:
        logger.warning("Skipped %d malformed results for '%s'", skipped, query.title)
    return SearchResult(
        postings=postings,
        total_available=total,
        page=query.page,
        source=source,
        skipped_malformed=skipped,
    )


class AdzunaClient:
    source: Literal["adzuna", "mock"] = "adzuna"

    def __init__(
        self,
        app_id: str,
        app_key: str,
        *,
        base_url: str = "https://api.adzuna.com/v1/api/jobs",
        timeout_seconds: float = 15.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not app_id or not app_key:
            raise JobsAPIError("Adzuna credentials are missing (ADZUNA_APP_ID / ADZUNA_APP_KEY).")
        self._credentials = {"app_id": app_id, "app_key": app_key}
        self._max_retries = max_retries
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
            transport=transport,
            headers={"Accept": "application/json", "User-Agent": "talent-market-scout/1.0"},
        )

    def close(self) -> None:
        self._client.close()

    def search(self, query: JobQuery) -> SearchResult:
        params: dict[str, Any] = {
            **self._credentials,
            "results_per_page": query.results_per_page,
            "max_days_old": query.max_days_old,
            "sort_by": "date",
            "content-type": "application/json",
        }
        params["title_only" if query.title_only else "what"] = query.title
        if query.location:
            params["where"] = query.location
        started = time.perf_counter()
        payload = self._get_json(f"/{query.country_code}/search/{query.page}", params)
        result = normalize_search_payload(
            payload, query, source="adzuna", sensitive_values=self._credentials.values()
        )
        logger.info(
            "Adzuna %s '%s' in %s page %d: %d results, %s total, %d malformed (%.0f ms)",
            query.country_code,
            query.title,
            query.location or "whole country",
            query.page,
            len(result.postings),
            result.total_available,
            result.skipped_malformed,
            (time.perf_counter() - started) * 1000,
        )
        return result

    @staticmethod
    def _error_detail(response: httpx.Response) -> str:
        try:
            return _api_error_text(response.json())
        except ValueError:
            return "no details"

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), MAX_RETRY_SLEEP_SECONDS)
            except ValueError:
                pass
        return min(0.5 * 2**attempt + random.uniform(0, 0.25), MAX_RETRY_SLEEP_SECONDS)

    def _get_json(self, path: str, params: dict[str, Any]) -> Any:
        last_error: JobsAPIError | None = None
        for attempt in range(self._max_retries + 1):
            final = attempt == self._max_retries
            try:
                response = self._client.get(path, params=params)
            except httpx.TimeoutException:
                last_error = JobsAPITimeoutError("Jobs API timed out.")
                logger.warning("Adzuna timeout on %s (attempt %d)", path, attempt + 1)
                if not final:
                    self._sleep(self._backoff(attempt, None))
                continue
            except httpx.TransportError as exc:
                last_error = JobsAPIError(f"Could not reach the jobs API ({type(exc).__name__}).")
                logger.warning("Adzuna transport error on %s: %s", path, redact(str(exc)))
                if not final:
                    self._sleep(self._backoff(attempt, None))
                continue

            status = response.status_code
            if status == 429:
                last_error = JobsAPIRateLimitError("Jobs API rate limit reached (HTTP 429).")
                logger.warning("Adzuna rate limited on %s (attempt %d)", path, attempt + 1)
                if not final:
                    self._sleep(self._backoff(attempt, response.headers.get("Retry-After")))
                continue
            if status >= 500:
                last_error = JobsAPIResponseError(f"Jobs API server error (HTTP {status}).")
                if not final:
                    self._sleep(self._backoff(attempt, None))
                continue
            if status in (401, 403):
                raise JobsAPIResponseError(
                    f"Jobs API rejected the credentials (HTTP {status}); "
                    "check ADZUNA_APP_ID and ADZUNA_APP_KEY."
                )
            if status >= 400:
                raise JobsAPIResponseError(
                    f"Jobs API rejected the query (HTTP {status}: {self._error_detail(response)})."
                )
            try:
                return response.json()
            except ValueError as exc:
                raise JobsAPIResponseError(
                    "Jobs API returned a response that is not JSON."
                ) from exc
        raise last_error or JobsAPIError("Jobs API request failed.")
