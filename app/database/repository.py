"""SQLite run history (status, pending questions, progress events and final reports).

Graph state itself lives in the LangGraph checkpointer; this table is the
application-level view used by the API and UI.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    thread_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    request_text TEXT NOT NULL,
    role TEXT,
    location TEXT,
    data_source TEXT,
    llm_mode TEXT,
    outlook TEXT,
    postings_analysed INTEGER,
    pending_json TEXT,
    events_json TEXT NOT NULL DEFAULT '[]',
    brief_json TEXT,
    stats_json TEXT,
    markdown TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs (created_at DESC);
"""
_JSON_COLUMNS = {
    "pending": "pending_json",
    "events": "events_json",
    "brief": "brief_json",
    "stats": "stats_json",
}


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class RunRecord:
    thread_id: str
    user_id: str
    status: str
    request_text: str
    created_at: str = field(default_factory=utcnow)
    updated_at: str = field(default_factory=utcnow)
    role: str | None = None
    location: str | None = None
    data_source: str | None = None
    llm_mode: str | None = None
    outlook: str | None = None
    postings_analysed: int | None = None
    pending: dict[str, Any] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    brief: dict[str, Any] | None = None
    stats: dict[str, Any] | None = None
    markdown: str | None = None
    error: str | None = None


class RunRepository:
    def __init__(self, path: Path | str) -> None:
        self._path = str(path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def save(self, record: RunRecord) -> None:
        record.updated_at = utcnow()
        row = {
            "thread_id": record.thread_id,
            "user_id": record.user_id,
            "status": record.status,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "request_text": record.request_text,
            "role": record.role,
            "location": record.location,
            "data_source": record.data_source,
            "llm_mode": record.llm_mode,
            "outlook": record.outlook,
            "postings_analysed": record.postings_analysed,
            "markdown": record.markdown,
            "error": record.error,
        }
        for attr, column in _JSON_COLUMNS.items():
            value = getattr(record, attr)
            row[column] = None if value is None else json.dumps(value, default=str)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{c}" for c in row)
        with self._lock, self._connect() as conn:
            conn.execute(f"INSERT OR REPLACE INTO runs ({columns}) VALUES ({placeholders})", row)

    def get(self, thread_id: str) -> RunRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE thread_id = ?", (thread_id,)).fetchone()
        return self._to_record(row) if row else None

    def list(self, limit: int = 50) -> list[RunRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._to_record(r) for r in rows]

    def mark_interrupted(self) -> int:
        """Runs left 'running' by a previous process can be continued from their checkpoint."""
        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                "UPDATE runs SET status = 'interrupted', updated_at = ?, error = ? "
                "WHERE status = 'running'",
                (
                    utcnow(),
                    "The server stopped while this run was executing. Use 'continue' to "
                    "resume from the last checkpoint.",
                ),
            )
            return cursor.rowcount

    @staticmethod
    def _to_record(row: sqlite3.Row) -> RunRecord:
        data = dict(row)
        kwargs: dict[str, Any] = {k: v for k, v in data.items() if not k.endswith("_json")}
        for attr, column in _JSON_COLUMNS.items():
            raw = data.get(column)
            kwargs[attr] = json.loads(raw) if raw else ([] if attr == "events" else None)
        return RunRecord(**kwargs)
