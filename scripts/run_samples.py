"""Run the two real graph scenarios, preserving the checked-in mock examples.

    python scripts/run_samples.py
    python scripts/run_samples.py --output-dir samples/live

It uses whatever .env configures. With ADZUNA_* and GOOGLE_API_KEY set, the samples
come from live postings and Gemini; without them, the run uses the labelled mock job
source and the offline reasoner, and every output file says MOCK DEMONSTRATION DATA.
Outputs default to samples/live so existing mock examples are not overwritten.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.graph.builder import build_graph  # noqa: E402
from app.graph.checkpoint import create_checkpointer, create_store  # noqa: E402
from app.graph.dependencies import build_dependencies  # noqa: E402
from app.services.runner import RunResult, run_to_completion, scripted_answers  # noqa: E402

SAMPLES: list[dict[str, Any]] = [
    {
        "slug": "sample_a_data_analyst_bangalore",
        "request": "Data Analyst, Bangalore",
        "answers": [],
        "expect_pause": False,
    },
    {
        "slug": "sample_b_engineer_texas",
        "request": "Engineer, Texas",
        "answers": [{"answers": {"role": "Software Engineer", "location": "All of Texas"}}],
        "expect_pause": True,
    },
]
MODE_LABELS = {
    "live_postings": "LIVE Adzuna postings",
    "mock_demonstration_data": "MOCK DEMONSTRATION DATA (synthetic postings; not market evidence)",
    "no_postings_found": "LIVE Adzuna API - no relevant postings found",
    "jobs_api_failed": "LIVE Adzuna API - every request failed",
}


def transcript(sample: dict[str, Any], result: RunResult) -> str:
    values = result.values
    brief = values["brief"]
    notes = brief.run_notes
    title = f"# Sample run: {sample['request']}"
    if notes.is_demo_data:
        title += " (MOCK DEMONSTRATION DATA)"
    lines = [
        title,
        "",
        f"- **Input request:** `{sample['request']}`",
        f"- **Data source and mode:** {MODE_LABELS[notes.evidence_status]}",
        f"- **Reasoning:** {notes.llm_mode}",
        f"- **Thread id:** `{result.thread_id}`",
        f"- **Generated:** {notes.generated_at.isoformat(timespec='seconds')}",
        "",
    ]
    if notes.is_demo_data:
        lines += [
            "> **MOCK DEMONSTRATION DATA.** This run executed the real application end to end, "
            "but against the mock job source because Adzuna and Gemini were not reachable "
            "where it was generated. Counts, employers and salaries are synthetic and are not "
            "job-market evidence. Re-run `python scripts/run_samples.py` with keys in `.env` "
            "for live results.",
            "",
        ]
    lines += ["## Human-in-the-loop: questions asked and answers", ""]
    if not result.pauses:
        lines += [
            "None. The request was clear, so the graph went straight from "
            "`check_request_clarity` to `plan_search` without pausing.",
            "",
        ]
    for index, pause in enumerate(result.pauses, start=1):
        payload, answer = pause["payload"], pause["resume"]
        lines += [f"### Pause {index}: `{payload['type']}` (round {payload.get('round', '-')})", ""]
        for issue in payload.get("issues", []):
            lines.append(f"- Issue: {issue}")
        for question in payload.get("questions", []):
            options = ", ".join(question.get("options", [])) or "free text"
            given = answer.get("answers", {}).get(question["id"], "(no answer)")
            lines += [
                f"- **Q ({question['id']}):** {question['question']}",
                f"  - Options offered: {options}",
                f"  - **Answer:** {given}",
            ]
        lines += [
            "",
            f"Resumed on the same thread with `Command(resume={json.dumps(answer)})`.",
            "",
        ]
    lines += ["## Execution trace", ""]
    lines += [f"{i}. `{e['node']}` - {e['detail']}" for i, e in enumerate(result.events, 1)]
    lines += [
        "",
        "## Outcome",
        "",
        f"- Hiring outlook: **{brief.hiring_outlook.label}** - {brief.hiring_outlook.reason}",
        f"- Jobs API calls: {notes.api_calls} made, {notes.api_errors} failed",
        f"- Postings: {notes.postings_fetched} fetched, {notes.duplicates_removed} "
        f"duplicates removed, {notes.irrelevant_filtered} off-target, "
        f"{notes.postings_analysed} analysed in {len(values['batch_reports'])} parallel batches",
        f"- Search attempts: {notes.search_attempts}",
        "",
        "Files: [brief.md](brief.md) and [brief.json](brief.json) (full brief with run notes "
        "and all source postings), [postings_evidence.csv](postings_evidence.csv) (every "
        "analysed posting with its extracted skills and annualised pay), "
        "[run_log.json](run_log.json) (plan, every API call, dedupe counts, batch reports).",
        "",
    ]
    return "\n".join(lines)


def write_evidence(path: Path, result: RunResult) -> None:
    """One row per analysed posting: what it advertised and what the analysis extracted."""
    values = result.values
    annotations = values.get("posting_annotations", {})
    compensation = values["stats"].compensation
    pay = {p.posting_id: p for p in compensation.points}
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "posting_id",
                "data_source",
                "title",
                "company",
                "location",
                "created_at",
                "advertised_min",
                "advertised_max",
                "salary_is_estimate",
                f"annualised_mid_{compensation.currency}",
                "period_used",
                "skills",
                "url",
            ]
        )
        for posting in values["postings"]:
            salary = posting.salary
            point = pay.get(posting.posting_id)
            annotation = annotations.get(posting.posting_id)
            period = ""
            if point:
                period = point.source_period + (" (inferred)" if point.period_inferred else "")
            writer.writerow(
                [
                    posting.posting_id,
                    posting.source,
                    posting.title,
                    posting.company or "",
                    posting.location or "",
                    posting.created_at.isoformat(timespec="seconds") if posting.created_at else "",
                    salary.min_amount if salary else "",
                    salary.max_amount if salary else "",
                    salary.is_predicted if salary else "",
                    point.annual_mid if point else "",
                    period,
                    "; ".join(annotation.skills) if annotation else "",
                    posting.url,
                ]
            )


def run_log(result: RunResult) -> dict[str, Any]:
    values = result.values
    return {
        "plan": values["plan"].model_dump(mode="json"),
        "query_log": [r.model_dump(mode="json") for r in values.get("query_log", [])],
        "dedupe_summary": values["dedupe_summary"].model_dump(mode="json"),
        "batch_reports": [r.model_dump(mode="json") for r in values.get("batch_reports", [])],
        "assumptions": values.get("assumptions", []),
        "warnings": values.get("warnings", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("samples/live"),
        help="Output folder (default: samples/live; existing mock samples are preserved)",
    )
    args = parser.parse_args()
    out_root = args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir

    settings = get_settings().model_copy(update={"checkpoint_backend": "memory"})
    for sample in SAMPLES:
        deps = build_dependencies(settings)
        graph = build_graph(deps, create_checkpointer(settings), create_store(settings))
        result = run_to_completion(
            graph,
            {"request_text": sample["request"], "user_id": "samples"},
            scripted_answers(sample["answers"]),
        )
        if bool(result.pauses) != sample["expect_pause"]:
            raise SystemExit(f"{sample['slug']}: unexpected pause behaviour")
        folder = out_root / sample["slug"]
        folder.mkdir(parents=True, exist_ok=True)
        values = result.values
        notes = values["brief"].run_notes
        (folder / "request.json").write_text(
            json.dumps(
                {
                    "request_text": sample["request"],
                    "scripted_answers": sample["answers"],
                    "data_source": values["data_source"],
                    "data_mode": MODE_LABELS[notes.evidence_status],
                    "llm_mode": values["llm_mode"],
                    "thread_id": result.thread_id,
                    "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (folder / "brief.json").write_text(
            values["brief"].model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        (folder / "brief.md").write_text(values["markdown"], encoding="utf-8")
        (folder / "transcript.md").write_text(transcript(sample, result), encoding="utf-8")
        (folder / "run_log.json").write_text(
            json.dumps(run_log(result), indent=2) + "\n", encoding="utf-8"
        )
        write_evidence(folder / "postings_evidence.csv", result)
        print(
            f"wrote {folder.relative_to(ROOT)} [{MODE_LABELS[notes.evidence_status]}] "
            f"{notes.postings_analysed} postings analysed"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
