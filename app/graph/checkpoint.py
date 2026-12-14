"""Checkpointer and long-term store factories.

The serializer uses an explicit allowlist of our Pydantic models, so a checkpoint can
only ever be deserialized into known types (LangGraph otherwise warns and will block
unregistered types in future releases).
"""

from __future__ import annotations

import sqlite3

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from langgraph.store.sqlite import SqliteStore

from app.core.config import Settings
from app.schemas import all_models


def build_serializer() -> JsonPlusSerializer:
    allowed = [(model.__module__, model.__name__) for model in all_models()]
    return JsonPlusSerializer(allowed_msgpack_modules=allowed)


def create_checkpointer(settings: Settings) -> BaseCheckpointSaver:
    """MemorySaver for tests/CLI; SQLite so paused runs survive an API restart."""
    if settings.checkpoint_backend == "memory":
        return InMemorySaver(serde=build_serializer())
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(settings.checkpoint_path, check_same_thread=False)
    return SqliteSaver(connection, serde=build_serializer())


def create_store(settings: Settings) -> BaseStore:
    """Long-term memory for user preferences (e.g. currency) across runs."""
    if settings.checkpoint_backend == "memory":
        return InMemoryStore()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(
        settings.data_dir / "store.db", check_same_thread=False, isolation_level=None
    )
    store = SqliteStore(connection)
    store.setup()
    return store
