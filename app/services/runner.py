"""Synchronous runner used by the CLI and the sample-run script.

It drives the same compiled graph as the API: stream until the graph pauses, hand the
interrupt payload to an answer provider (a person at a terminal, or scripted answers),
then resume the same thread with Command(resume=...).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.core.errors import ScoutError
from app.graph.builder import run_config
from app.services.progress import describe_update

AnswerProvider = Callable[[dict[str, Any]], dict[str, Any]]
MAX_PAUSES = 4


@dataclass
class RunResult:
    thread_id: str
    values: dict[str, Any]
    pauses: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, str]] = field(default_factory=list)


def run_to_completion(
    graph: CompiledStateGraph,
    inputs: dict[str, Any],
    answer_provider: AnswerProvider,
    *,
    thread_id: str | None = None,
    max_concurrency: int = 4,
) -> RunResult:
    thread_id = thread_id or uuid.uuid4().hex
    config = run_config(thread_id, max_concurrency)
    result = RunResult(thread_id=thread_id, values={})
    next_input: Any = inputs
    for _ in range(MAX_PAUSES + 1):
        for chunk in graph.stream(next_input, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node != "__interrupt__":
                    result.events.append({"node": node, "detail": describe_update(node, update)})
        snapshot = graph.get_state(config)
        if not snapshot.interrupts:
            result.values = dict(snapshot.values)
            return result
        payload = snapshot.interrupts[0].value
        answer = answer_provider(payload)
        result.pauses.append({"payload": payload, "resume": answer})
        next_input = Command(resume=answer)
    raise ScoutError(f"The run paused more than {MAX_PAUSES} times; stopping.")


def scripted_answers(rounds: list[dict[str, Any]]) -> AnswerProvider:
    """Replay prepared resume values in order; approve plans / send no answers when exhausted."""
    queue = list(rounds)

    def provide(payload: dict[str, Any]) -> dict[str, Any]:
        if queue:
            return queue.pop(0)
        return {"action": "approve"} if payload.get("type") == "plan_review" else {"answers": {}}

    return provide
