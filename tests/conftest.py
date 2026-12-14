"""Shared fixtures. Every test runs offline: mock or fake jobs clients, no network."""

from __future__ import annotations

import os

# Fail loudly if a checkpoint ever contains a type outside our allowlist.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

import pytest  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.graph.builder import build_graph  # noqa: E402
from app.graph.checkpoint import create_checkpointer, create_store  # noqa: E402
from app.graph.dependencies import build_dependencies  # noqa: E402
from tests.fixtures.fakes import NOW  # noqa: E402


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="offline",
        jobs_mode="mock",
        checkpoint_backend="memory",
        data_dir=tmp_path,
        adzuna_app_id=None,
        adzuna_app_key=None,
        google_api_key=None,
    )


@pytest.fixture
def make_graph(settings):
    """Factory: build a compiled graph with optional fakes. Returns (graph, deps)."""

    def factory(
        *,
        jobs_client=None,
        chat_model=None,
        settings_override=None,
        clock=None,
        checkpointer=None,
        store=None,
    ):
        active = settings_override or settings
        deps = build_dependencies(
            active, chat_model=chat_model, jobs_client=jobs_client, clock=clock
        )
        graph = build_graph(
            deps,
            checkpointer or create_checkpointer(active),
            store if store is not None else create_store(active),
        )
        return graph, deps

    return factory


@pytest.fixture
def fixed_clock():
    return lambda: NOW
