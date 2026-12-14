"""Thin HTTP client for the FastAPI backend. The UI holds no business logic."""

from __future__ import annotations

import os
from typing import Any

import httpx
import streamlit as st

DEFAULT_BACKEND = os.getenv("BACKEND_URL") or "http://localhost:8000"


class ApiError(Exception):
    pass


class ApiClient:
    def __init__(self, base_url: str) -> None:
        if "://" not in base_url:
            base_url = f"http://{base_url}"
        self.base_url = base_url.rstrip("/")
        token = os.getenv("SCOUT_API_TOKEN")
        if os.getenv("REQUIRE_API_AUTH", "").strip().lower() in {"1", "true", "yes"} and not token:
            raise ApiError("API authentication is enabled but SCOUT_API_TOKEN is not configured.")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = httpx.Client(base_url=self.base_url, timeout=20, headers=headers)

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(
                f"Backend not reachable at {self.base_url} ({type(exc).__name__}). "
                "Start it with `python main.py api`."
            ) from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            if isinstance(detail, list):  # FastAPI validation errors
                detail = "; ".join(str(d.get("msg", d)) for d in detail)
            raise ApiError(f"{detail} (HTTP {response.status_code})")
        return response

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health").json()

    def graph(self) -> dict[str, Any]:
        return self._request("GET", "/graph").json()

    def create_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/runs", json=payload).json()

    def get_run(self, thread_id: str) -> dict[str, Any]:
        return self._request("GET", f"/runs/{thread_id}").json()

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._request("GET", "/runs", params={"limit": limit}).json()

    def resume(self, thread_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/runs/{thread_id}/resume", json=body).json()

    def continue_run(self, thread_id: str) -> dict[str, Any]:
        return self._request("POST", f"/runs/{thread_id}/continue").json()


def get_client() -> ApiClient:
    url = st.session_state.get("backend_url", DEFAULT_BACKEND)
    cached = st.session_state.get("_api_client")
    if cached is None or cached.base_url != url.rstrip("/"):
        cached = ApiClient(url)
        st.session_state["_api_client"] = cached
    return cached
