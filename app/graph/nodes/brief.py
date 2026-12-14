"""Nodes 11-12: write the structured brief and validate it (retry, then template fallback)."""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime
from pydantic import ValidationError

from app.agents.reasoner import BriefInputs
from app.analysis.outlook import OutlookDecision, classify_outlook
from app.graph.dependencies import ScoutDependencies
from app.graph.nodes.request import PREFERENCES_NAMESPACE
from app.graph.state import ScoutState
from app.schemas.brief import BriefDraft, Fact, MarketBrief
from app.services.brief_builder import (
    allowed_numbers,
    assemble_brief,
    build_facts,
    build_run_notes,
    template_draft,
    validate_draft,
)
from app.services.markdown import render_markdown


class BriefNodes:
    def __init__(self, deps: ScoutDependencies) -> None:
        self.deps = deps

    def _decision(self, state: ScoutState) -> OutlookDecision:
        return classify_outlook(state["stats"].signals, self.deps.settings.min_relevant_postings)

    def generate_market_brief(self, state: ScoutState) -> dict[str, Any]:
        stats, plan = state["stats"], state["plan"]
        facts = build_facts(
            stats,
            plan,
            duplicates_removed=state["dedupe_summary"].duplicates_removed,
            search_attempts=state.get("search_attempt", 0) + 1,
            min_relevant=self.deps.settings.min_relevant_postings,
            data_source=state.get("data_source", "mock"),
        )
        decision = self._decision(state)
        outcome = self.deps.reasoner.write_brief(
            BriefInputs(
                facts=facts,
                decision=decision,
                request=state["request"],
                plan=plan,
                data_source=state.get("data_source", "mock"),
                limited_sample=stats.limited_sample,
                feedback=state.get("validation_errors") or [],
            )
        )
        draft = outcome.value or template_draft(
            facts, stats, state["request"], plan, decision, state.get("data_source", "mock")
        )
        return {
            "facts": facts,
            "brief_draft": draft,
            "brief_source": "llm" if outcome.value else "template",
            "brief_attempts": state.get("brief_attempts", 0) + 1,
            "warnings": [outcome.note] if outcome.note else [],
        }

    def validate_output(self, state: ScoutState, runtime: Runtime) -> dict[str, Any]:
        """Check the draft against the facts. Invalid LLM drafts are sent back once with the
        errors; after that the deterministic template is used, so a run always finishes."""
        facts, draft, stats = state["facts"], state["brief_draft"], state["stats"]
        plan, request = state["plan"], state["request"]
        decision = self._decision(state)
        allowed = allowed_numbers(facts, [decision.reason, plan.location_label, request.role])
        titles = [request.role, *plan.title_variants, *(t.label for t in stats.demand.top_titles)]
        errors = validate_draft(draft, facts, allowed, titles)
        if not errors:
            try:
                brief = self._assemble(state, draft, facts, decision, [])
            except ValidationError as exc:
                errors = [f"brief schema validation failed: {e['msg']}" for e in exc.errors()[:3]]
            else:
                self._remember_preferences(state, runtime)
                return {"brief": brief, "markdown": render_markdown(brief), "validation_errors": []}

        if (
            state.get("brief_source") == "llm"
            and state.get("brief_attempts", 0) < self.deps.settings.brief_max_attempts
        ):
            return {"validation_errors": errors}
        fallback = template_draft(
            facts, stats, request, plan, decision, state.get("data_source", "mock")
        )
        note = (
            "The LLM-written brief failed validation ("
            + "; ".join(errors)[:300]
            + "); the deterministic template was used instead."
        )
        brief = self._assemble(state, fallback, facts, decision, [note])
        self._remember_preferences(state, runtime)
        return {
            "brief": brief,
            "markdown": render_markdown(brief),
            "validation_errors": [],
            "brief_draft": fallback,
            "brief_source": "template",
            "warnings": [note],
        }

    def _assemble(
        self,
        state: ScoutState,
        draft: BriefDraft,
        facts: list[Fact],
        decision: OutlookDecision,
        extra_warnings: list[str],
    ) -> MarketBrief:
        summary = state["dedupe_summary"]
        stats = state["stats"]
        notes = build_run_notes(
            data_source=state.get("data_source", "mock"),
            llm_mode=state.get("llm_mode", self.deps.llm_mode),
            clarifications=state.get("clarifications") or [],
            fetched=summary.fetched,
            duplicates_removed=summary.duplicates_removed,
            irrelevant=summary.irrelevant,
            analysed=len(state.get("postings") or []),
            search_attempts=state.get("search_attempt", 0) + 1,
            plan=state["plan"],
            query_log=state.get("query_log") or [],
            assumptions=[
                *(state.get("assumptions") or []),
                *stats.compensation.notes,
                f"Hiring outlook classified by the '{decision.rule}' rule (thresholds in "
                "app/analysis/outlook.py); job ads only show demand, not candidate supply.",
            ],
            warnings=[*(state.get("warnings") or []), *extra_warnings],
            limited_sample=stats.limited_sample,
            generated_at=self.deps.clock(),
        )
        return assemble_brief(
            draft=draft,
            facts=facts,
            stats=stats,
            decision=decision,
            request=state["request"],
            plan=state["plan"],
            run_notes=notes,
            postings=state.get("postings") or [],
        )

    @staticmethod
    def _remember_preferences(state: ScoutState, runtime: Runtime) -> None:
        """Long-term memory: keep a currency the user stated explicitly for future runs."""
        request = state["request"]
        if runtime.store is not None and request.currency and request.currency_source == "user":
            runtime.store.put(
                (PREFERENCES_NAMESPACE, state.get("user_id") or "default"),
                "defaults",
                {"currency": request.currency},
            )
