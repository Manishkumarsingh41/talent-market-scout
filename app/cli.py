"""Command-line entry points: run the agent in a terminal, or start the API / UI."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.errors import ScoutError
from app.core.logging import configure_logging
from app.graph.builder import build_graph
from app.graph.checkpoint import create_checkpointer, create_store
from app.graph.dependencies import build_dependencies
from app.schemas.request import RunOptions
from app.services.runner import run_to_completion, scripted_answers


def ask_in_terminal(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("type") == "plan_review":
        plan = payload["plan"]
        print("\nProposed search plan:")
        print(f"  Titles:   {', '.join(plan['title_variants'])}")
        print(f"  Location: {plan['location_label']}")
        print(f"  Window:   last {plan['max_days_old']} days, target {plan['target_postings']}")
        if input("Approve this plan? [Y/n] ").strip().lower() in ("", "y", "yes"):
            return {"action": "approve"}
        titles = input("Comma-separated titles (blank = keep): ").strip()
        days = input("Max days old (blank = keep): ").strip()
        edit: dict[str, Any] = {}
        if titles:
            edit["title_variants"] = [t.strip() for t in titles.split(",") if t.strip()]
        if days.isdigit():
            edit["max_days_old"] = int(days)
        return {"action": "edit", "plan": edit}

    print(f"\nThe agent needs a little more detail (round {payload.get('round')}):")
    answers: dict[str, str] = {}
    for question in payload.get("questions", []):
        print(f"\n{question['question']}")
        for index, option in enumerate(question.get("options", []), start=1):
            print(f"  {index}. {option}")
        answers[question["id"]] = input("> ").strip()
    return {"answers": answers}


def _write_outputs(out_dir: Path, values: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "brief.json").write_text(values["brief"].model_dump_json(indent=2) + "\n")
    (out_dir / "brief.md").write_text(values["markdown"])


def cmd_run(args: argparse.Namespace) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    deps = build_dependencies(settings)
    graph = build_graph(deps, create_checkpointer(settings), create_store(settings))
    if args.answers:
        rounds = json.loads(args.answers)
        provider = scripted_answers(rounds if isinstance(rounds, list) else [rounds])
    elif sys.stdin.isatty():
        provider = ask_in_terminal
    else:
        provider = scripted_answers([])
    inputs = {
        "request_text": args.request,
        "user_id": args.user,
        "options": RunOptions(require_plan_approval=args.review_plan),
    }
    try:
        result = run_to_completion(
            graph, inputs, provider, max_concurrency=settings.llm_max_concurrency
        )
    except ScoutError as exc:
        print(f"Run failed: {exc}", file=sys.stderr)
        return 1
    for event in result.events:
        print(f"  [{event['node']}] {event['detail']}", file=sys.stderr)
    print(result.values["markdown"])
    if args.out:
        _write_outputs(Path(args.out), result.values)
        print(f"Saved brief.json and brief.md to {args.out}", file=sys.stderr)
    return 0


def cmd_api(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("app.api.main:create_app", factory=True, host=args.host, port=args.port)
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    script = Path(__file__).resolve().parent.parent / "frontend" / "Home.py"
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(script), "--server.port", str(args.port)]
    )


def cmd_check(_: argparse.Namespace) -> int:
    """Make one real request to each configured external service and report the result."""
    from app.services.live_check import run_live_checks

    settings = get_settings()
    configure_logging("WARNING")
    results = run_live_checks(settings)
    for result in results:
        print(f"{result.status:<9} {result.name}: {result.detail}")
    failed = [r for r in results if r.status == "FAILED"]
    skipped = [r for r in results if r.status == "SKIPPED"]
    if skipped:
        print("\nSKIPPED checks are NOT VERIFIED; add the credentials to .env and run again.")
    return 1 if failed else 0


def cmd_graph(_: argparse.Namespace) -> int:
    settings = get_settings()
    deps = build_dependencies(
        settings.model_copy(update={"checkpoint_backend": "memory"}), chat_model=None
    )
    graph = build_graph(
        deps, create_checkpointer(settings.model_copy(update={"checkpoint_backend": "memory"}))
    )
    print(graph.get_graph().draw_mermaid())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="talent-market-scout")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the agent in the terminal")
    run.add_argument("request", help="Hiring request, e.g. 'Data Analyst, Bangalore'")
    run.add_argument("--answers", help="JSON resume value(s) for non-interactive runs")
    run.add_argument("--review-plan", action="store_true", help="Pause to approve the plan")
    run.add_argument("--user", default="cli", help="User id for remembered preferences")
    run.add_argument("--out", help="Directory to write brief.json and brief.md")
    run.set_defaults(func=cmd_run)

    api = sub.add_parser("api", help="Start the FastAPI backend")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    api.set_defaults(func=cmd_api)

    ui = sub.add_parser("ui", help="Start the Streamlit frontend")
    ui.add_argument("--port", type=int, default=8501)
    ui.set_defaults(func=cmd_ui)

    check = sub.add_parser("check", help="Verify live Adzuna and LLM access with real calls")
    check.set_defaults(func=cmd_check)

    graph = sub.add_parser("graph", help="Print the graph as Mermaid")
    graph.set_defaults(func=cmd_graph)

    args = parser.parse_args(argv)
    return args.func(args)
