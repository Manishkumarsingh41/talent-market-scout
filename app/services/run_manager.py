"""Runs graph executions in background threads and keeps the run table up to date.

Lifecycle: running -> awaiting_input (graph interrupted) -> running (resumed) ->
completed | failed. A run left 'running' by a crashed process becomes 'interrupted'
and can be continued from its last checkpoint.
"""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import RunNotFoundError, RunStateError, ScoutError
from app.database.repository import RunRecord, RunRepository, utcnow
from app.graph.builder import run_config
from app.schemas.request import RunOptions
from app.schemas.search import PlanEdit
from app.services.progress import describe_update

logger = logging.getLogger(__name__)


class RunManager:
    def __init__(
        self,
        graph: CompiledStateGraph,
        repository: RunRepository,
        settings: Settings,
        max_workers: int = 4,
    ) -> None:
        self._graph = graph
        self._repo = repository
        self._settings = settings
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="scout")
        self._active: set[str] = set()
        self._lock = threading.Lock()

    def start(
        self,
        *,
        request_text: str | None,
        request_fields: dict[str, Any],
        options: RunOptions,
        user_id: str,
    ) -> RunRecord:
        thread_id = uuid.uuid4().hex
        text = (request_text or "").strip() or ", ".join(
            str(request_fields[k]) for k in ("role", "location") if request_fields.get(k)
        )
        record = RunRecord(
            thread_id=thread_id, user_id=user_id, status="running", request_text=text
        )
        self._repo.save(record)
        inputs = {
            "request_text": request_text or "",
            "request_fields": request_fields,
            "options": options,
            "user_id": user_id,
        }
        self._submit(thread_id, inputs)
        return record

    def resume(self, thread_id: str, value: dict[str, Any]) -> RunRecord:
        record = self.get(thread_id)
        if record.status != "awaiting_input" or not record.pending:
            raise RunStateError(
                f"Run {thread_id} is not waiting for input (status: {record.status})."
            )
        snapshot = self._graph.get_state(run_config(thread_id))
        if not snapshot.interrupts:
            raise RunStateError(
                "The checkpoint for this paused run is no longer available "
                "(for example after a restart with CHECKPOINT_BACKEND=memory). "
                "Start a new run."
            )
        resume_value = self._validate_resume(record.pending, value)
        record.status, record.pending, record.error = "running", None, None
        record.events.append(
            {"node": "human", "at": utcnow(), "detail": self._describe_resume(resume_value)}
        )
        self._repo.save(record)
        self._submit(thread_id, Command(resume=resume_value))
        return record

    def continue_run(self, thread_id: str) -> RunRecord:
        """Resume a failed or interrupted run from its last successful checkpoint."""
        record = self.get(thread_id)
        if record.status not in ("failed", "interrupted"):
            raise RunStateError(
                f"Only failed or interrupted runs can be continued (status: {record.status})."
            )
        snapshot = self._graph.get_state(run_config(thread_id))
        if not snapshot.next:
            raise RunStateError("There is no unfinished step to continue from for this run.")
        record.status, record.error = "running", None
        self._repo.save(record)
        self._submit(thread_id, None)
        return record

    def get(self, thread_id: str) -> RunRecord:
        record = self._repo.get(thread_id)
        if record is None:
            raise RunNotFoundError(f"No run found for thread id {thread_id}.")
        return record

    def list(self, limit: int = 50) -> list[RunRecord]:
        return self._repo.list(limit)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _validate_resume(pending: dict[str, Any], value: dict[str, Any]) -> dict[str, Any]:
        if pending.get("type") == "clarification":
            answers = value.get("answers")
            if not isinstance(answers, dict):
                raise ValueError(
                    "This run is waiting for clarification: send {'answers': "
                    "{question_id: answer}}."
                )
            known = {q["id"] for q in pending.get("questions", [])}
            return {"answers": {k: str(v)[:200] for k, v in answers.items() if k in known}}
        if pending.get("type") == "plan_review":
            action = value.get("action")
            if action not in ("approve", "edit"):
                raise ValueError(
                    "This run is waiting for plan review: send {'action': "
                    "'approve'} or {'action': 'edit', 'plan': {...}}."
                )
            if action == "edit":
                try:
                    plan = PlanEdit.model_validate(value.get("plan") or {})
                except ValidationError as exc:
                    raise ValueError(f"Invalid plan edit: {exc.errors()[0]['msg']}") from exc
                return {"action": "edit", "plan": plan.model_dump(exclude_none=True)}
            return {"action": "approve"}
        raise ValueError("Unknown pause type.")

    @staticmethod
    def _describe_resume(value: dict[str, Any]) -> str:
        if "answers" in value:
            return "User answered: " + "; ".join(f"{k}: {v}" for k, v in value["answers"].items())
        return f"User chose to {value.get('action')} the search plan"

    def _submit(self, thread_id: str, inputs: Any) -> None:
        with self._lock:
            if thread_id in self._active:
                raise RunStateError(f"Run {thread_id} is already executing.")
            self._active.add(thread_id)
        self._executor.submit(self._execute, thread_id, inputs)

    def _execute(self, thread_id: str, inputs: Any) -> None:
        config = run_config(thread_id, self._settings.llm_max_concurrency)
        record = self.get(thread_id)
        try:
            for chunk in self._graph.stream(inputs, config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node == "__interrupt__":
                        continue
                    record.events.append(
                        {"node": node, "at": utcnow(), "detail": describe_update(node, update)}
                    )
                self._repo.save(record)
            self._finish(record, config)
        except ScoutError as exc:
            self._fail(record, str(exc))
        except Exception as exc:  # keep the API alive; details go to the server log
            logger.exception("Run %s failed", thread_id)
            self._fail(
                record,
                f"Unexpected error ({type(exc).__name__}). The run can be "
                "continued from its last checkpoint once the cause is fixed.",
            )
        finally:
            with self._lock:
                self._active.discard(thread_id)

    def _finish(self, record: RunRecord, config: dict[str, Any]) -> None:
        snapshot = self._graph.get_state(config)
        values = snapshot.values
        request = values.get("request")
        if request is not None:
            record.role, record.location = request.role, request.location
        record.data_source = values.get("data_source")
        record.llm_mode = values.get("llm_mode")
        if snapshot.interrupts:
            record.status = "awaiting_input"
            record.pending = snapshot.interrupts[0].value
        elif not snapshot.next and values.get("brief") is not None:
            brief = values["brief"]
            record.status = "completed"
            record.brief = brief.model_dump(mode="json")
            record.stats = values["stats"].model_dump(mode="json")
            record.markdown = values.get("markdown")
            record.outlook = brief.hiring_outlook.label
            record.postings_analysed = brief.run_notes.postings_analysed
            record.location = brief.location
        else:
            record.status = "failed"
            record.error = "The run stopped before producing a brief."
        self._repo.save(record)

    def _fail(self, record: RunRecord, message: str) -> None:
        record.status = "failed"
        record.error = message
        record.events.append({"node": "error", "at": utcnow(), "detail": message})
        self._repo.save(record)
