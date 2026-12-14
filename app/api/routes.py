"""HTTP routes. Business logic lives in RunManager and the graph, not here."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.models import CreateRunRequest, ResumeRequest, RunSummary, RunView
from app.schemas.request import RunOptions
from app.services.run_manager import RunManager

router = APIRouter()
ThreadId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$", description="Run thread id")]


def _manager(request: Request) -> RunManager:
    return request.app.state.manager


@router.get("/health")
def health(request: Request) -> dict:
    return {"status": "ok", "config": request.app.state.settings.public_summary()}


@router.get("/graph")
def graph_structure(request: Request) -> dict:
    drawable = request.app.state.graph.get_graph()
    return {
        "mermaid": drawable.draw_mermaid(),
        "nodes": [n for n in drawable.nodes if not n.startswith("__")],
        "edges": [
            {"source": e.source, "target": e.target, "conditional": e.conditional}
            for e in drawable.edges
        ],
    }


@router.post("/runs", status_code=202, response_model=RunView)
def create_run(body: CreateRunRequest, request: Request) -> RunView:
    retry_after = request.app.state.run_rate_limiter.acquire()
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="The run limit has been reached. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    record = _manager(request).start(
        request_text=body.request_text,
        request_fields=body.fields(),
        options=RunOptions(
            require_plan_approval=body.require_plan_approval,
            target_postings=body.target_postings,
            max_days_old=body.max_days_old,
        ),
        user_id=body.user_id,
    )
    return RunView.model_validate(record, from_attributes=True)


@router.get("/runs", response_model=list[RunSummary])
def list_runs(request: Request, limit: int = 50) -> list[RunSummary]:
    return [RunSummary.from_record(r) for r in _manager(request).list(min(max(limit, 1), 200))]


@router.get("/runs/{thread_id}", response_model=RunView)
def get_run(thread_id: ThreadId, request: Request) -> RunView:
    return RunView.model_validate(_manager(request).get(thread_id), from_attributes=True)


@router.post("/runs/{thread_id}/resume", response_model=RunView)
def resume_run(thread_id: ThreadId, body: ResumeRequest, request: Request) -> RunView:
    try:
        record = _manager(request).resume(thread_id, body.as_resume_value())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RunView.model_validate(record, from_attributes=True)


@router.post("/runs/{thread_id}/continue", response_model=RunView)
def continue_run(thread_id: ThreadId, request: Request) -> RunView:
    return RunView.model_validate(_manager(request).continue_run(thread_id), from_attributes=True)


def _completed(request: Request, thread_id: str):
    record = _manager(request).get(thread_id)
    if record.status != "completed" or record.brief is None:
        raise HTTPException(status_code=409, detail=f"Run is {record.status}; no report yet.")
    return record


@router.get("/runs/{thread_id}/report.json")
def report_json(thread_id: ThreadId, request: Request) -> JSONResponse:
    record = _completed(request, thread_id)
    return JSONResponse(
        record.brief,
        headers={
            "Content-Disposition": f'attachment; filename="market-brief-{thread_id[:8]}.json"'
        },
    )


@router.get("/runs/{thread_id}/report.md")
def report_markdown(thread_id: ThreadId, request: Request) -> PlainTextResponse:
    record = _completed(request, thread_id)
    return PlainTextResponse(
        record.markdown or "",
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="market-brief-{thread_id[:8]}.md"'},
    )
