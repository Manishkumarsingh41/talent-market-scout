"""Nodes 9-10: per-batch skill extraction (fanned out with Send) and the merge step."""

from __future__ import annotations

from typing import Any

from app.agents.reasoner import lexicon_annotations
from app.analysis.batching import reconcile_ids
from app.analysis.geo import currency_for
from app.analysis.stats import build_market_stats
from app.graph.dependencies import ScoutDependencies
from app.graph.state import BatchInput, ScoutState
from app.schemas.analysis import BatchReport


class AnalysisNodes:
    def __init__(self, deps: ScoutDependencies) -> None:
        self.deps = deps

    def analyse_batch(self, batch: BatchInput) -> dict[str, Any]:
        """Runs once per batch, in parallel. Only skills need the LLM; numbers do not."""
        outcome = self.deps.reasoner.extract_skills(batch["postings"])
        result = outcome.value
        report = BatchReport(
            batch_id=batch["batch_id"],
            postings=len(batch["postings"]),
            method=result.method,
            dropped_unsupported_skills=result.dropped_unsupported,
            note=outcome.note,
        )
        return {"posting_annotations": result.annotations, "batch_reports": [report]}

    def merge_analysis(self, state: ScoutState) -> dict[str, Any]:
        """Reconcile batch outputs against the posting list, then compute every statistic."""
        settings = self.deps.settings
        postings = state.get("postings") or []
        plan = state["plan"]
        request = state["request"]
        annotations = dict(state.get("posting_annotations") or {})
        missing, unexpected = reconcile_ids([p.posting_id for p in postings], annotations)
        warnings: list[str] = []
        backfill = {}
        if missing:
            missing_set = set(missing)
            backfill = lexicon_annotations([p for p in postings if p.posting_id in missing_set])
            annotations.update(backfill)
            warnings.append(
                f"{len(missing)} postings had no batch result; their skills came from the lexicon."
            )
        if unexpected:
            warnings.append(f"Ignored {len(unexpected)} annotations for unknown posting ids.")
        reports = state.get("batch_reports") or []
        warnings += [r.note for r in reports if r.note]

        attempt = state.get("search_attempt", 0)
        log = state.get("query_log") or []
        final = [r for r in log if r.attempt == attempt and r.total_available is not None]
        primary = [r.total_available for r in final if r.title == plan.title_variants[0]]
        totals = primary or [r.total_available for r in final]
        requested = request.currency if request.currency_source in ("user", "memory") else None
        stats = build_market_stats(
            postings=postings,
            annotations=annotations,
            batch_reports=reports,
            now=self.deps.clock(),
            window_days=plan.max_days_old,
            total_available=max(totals) if totals else None,  # type: ignore[type-var]
            market_currency=currency_for(plan.country_code) or plan.currency,
            requested_currency=requested,
            fx_rates=settings.fx_rates,
            broadening_used=attempt,
            retrieval_errors=sum(r.status == "error" for r in log),
            min_relevant=settings.min_relevant_postings,
        )
        return {"stats": stats, "posting_annotations": backfill, "warnings": warnings}
