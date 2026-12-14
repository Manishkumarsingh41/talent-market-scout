"""Nodes 1-3: intake, clarity check, and the human-in-the-loop clarification pause."""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app.agents.reasoner import Outcome
from app.agents.request_rules import apply_location, clarity_questions
from app.analysis.geo import ADZUNA_COUNTRIES, country_name, resolve_location
from app.core.errors import ScoutError
from app.graph.dependencies import ScoutDependencies
from app.graph.state import ScoutState
from app.schemas.request import (
    ClarifyingQuestion,
    ClarityAssessment,
    HiringRequest,
    ParsedRequest,
)

PREFERENCES_NAMESPACE = "preferences"
_CURRENCY_COUNTRY = {
    currency: code for code, (_, currency) in ADZUNA_COUNTRIES.items() if currency not in ("EUR",)
}


def coerce_answers(response: Any, questions: list[ClarifyingQuestion]) -> dict[str, str]:
    """Accept {"answers": {...}}, a plain {question_id: answer} dict, or a bare string when
    only one question was asked. Anything else counts as no answer (and is asked again)."""
    if isinstance(response, dict):
        raw = response.get("answers", response)
        if isinstance(raw, dict):
            return {str(k): str(v)[:200] for k, v in raw.items() if v is not None}
    if isinstance(response, str) and len(questions) == 1:
        return {questions[0].id: response[:200]}
    return {}


class RequestNodes:
    def __init__(self, deps: ScoutDependencies) -> None:
        self.deps = deps

    def intake_request(self, state: ScoutState, runtime: Runtime) -> dict[str, Any]:
        """Parse the request into a typed HiringRequest and apply remembered preferences."""
        text = (state.get("request_text") or "").strip()
        fields = state.get("request_fields") or {}
        parsed = self.deps.reasoner.parse_request(text) if text else Outcome(ParsedRequest())
        values = parsed.value
        role = str(fields.get("role") or values.role or "").strip()
        location = str(fields.get("location") or values.location or "").strip()
        currency = fields.get("currency") or values.currency
        request = HiringRequest(
            raw_text=(text or f"{role}, {location}")[:500],
            role=role,
            location=location,
            seniority=fields.get("seniority") or values.seniority,
            work_mode=fields.get("work_mode") or values.work_mode,
            currency=currency,
            currency_source="user" if currency else None,
        )
        if location:
            request = apply_location(request, resolve_location(location))

        assumptions: list[str] = []
        store = runtime.store
        user_id = state.get("user_id") or "default"
        if store is not None and not request.currency:
            saved = store.get((PREFERENCES_NAMESPACE, user_id), "defaults")
            if saved and saved.value.get("currency"):
                request = request.model_copy(
                    update={"currency": saved.value["currency"], "currency_source": "memory"}
                )
                assumptions.append(
                    f"Used your saved currency preference ({saved.value['currency']})."
                )
        return {
            "request": request,
            "clarification_round": 0,
            "search_attempt": 0,
            "tool_round": 0,
            "brief_attempts": 0,
            "data_source": self.deps.jobs_client.source,
            "llm_mode": self.deps.llm_mode,
            "assumptions": assumptions,
            "warnings": [parsed.note] if parsed.note else [],
        }

    def check_request_clarity(self, state: ScoutState) -> dict[str, Any]:
        """Decide whether to pause. Sets clarity.needs_clarification for the conditional edge."""
        request = state["request"]
        round_number = state.get("clarification_round", 0)
        max_rounds = self.deps.settings.max_clarification_rounds
        review = (
            self.deps.reasoner.review_role(request) if round_number < max_rounds else Outcome(None)
        )
        questions, issues = clarity_questions(
            request,
            review.value.role_options if review.value else None,
            review.value.reason if review.value else None,
        )
        warnings = [review.note] if review.note else []
        if not questions:
            return {
                "clarity": ClarityAssessment(is_clear=True, needs_clarification=False),
                "warnings": warnings,
            }
        if round_number < max_rounds:
            return {
                "clarity": ClarityAssessment(
                    is_clear=False, needs_clarification=True, issues=issues, questions=questions
                ),
                "warnings": warnings,
            }
        # Out of clarification rounds: proceed, but say exactly what was assumed.
        request, assumptions = self._assume_defaults(request, questions)
        return {
            "request": request,
            "clarity": ClarityAssessment(is_clear=False, needs_clarification=False, issues=issues),
            "assumptions": assumptions,
            "warnings": warnings,
        }

    def clarify_request(self, state: ScoutState) -> dict[str, Any]:
        """Pause the graph with interrupt(); resumes here with Command(resume=answers).

        Everything before interrupt() is deterministic, because LangGraph re-runs the node
        from the top when the thread is resumed.
        """
        clarity = state["clarity"]
        request = state["request"]
        round_number = state.get("clarification_round", 0) + 1
        response = interrupt(
            {
                "type": "clarification",
                "round": round_number,
                "max_rounds": self.deps.settings.max_clarification_rounds,
                "request": request.raw_text,
                "issues": clarity.issues,
                "questions": [q.model_dump() for q in clarity.questions],
            }
        )
        answers = coerce_answers(response, clarity.questions)
        outcome = self.deps.reasoner.interpret_answers(
            request, clarity.questions, answers, round_number
        )
        updated, exchanges = outcome.value
        return {
            "request": updated,
            "clarifications": exchanges,
            "clarification_round": round_number,
            "warnings": [outcome.note] if outcome.note else [],
        }

    def _assume_defaults(
        self, request: HiringRequest, questions: list[ClarifyingQuestion]
    ) -> tuple[HiringRequest, list[str]]:
        assumptions: list[str] = []
        for question in questions:
            if question.field == "role":
                if not request.role.strip():
                    raise ScoutError(
                        "The request does not say which role to search for, and the "
                        "clarifying answers did not either."
                    )
                assumptions.append(
                    f"The role stayed broad ('{request.role}') because the answers "
                    "did not narrow it; results mix different specialisations."
                )
            elif question.field == "location" and request.location_scope == "region":
                request = request.model_copy(update={"location_confirmed": True})
                assumptions.append(
                    f"Searched all of {request.region or request.location} "
                    "because no specific city was chosen."
                )
            elif question.field == "location" and question.options:
                choice = resolve_location(question.options[0])
                request = apply_location(request, choice)
                assumptions.append(f"Assumed '{question.options[0]}' for the ambiguous location.")
            else:  # no usable location or country
                code = (
                    _CURRENCY_COUNTRY.get(request.currency or "")
                    or self.deps.settings.default_country_code
                )
                name = country_name(code) or code.upper()
                if not request.location or resolve_location(request.location).kind == "remote":
                    request = request.model_copy(
                        update={
                            "location": name,
                            "location_scope": "country",
                            "country_code": code,
                            "location_confirmed": True,
                        }
                    )
                    assumptions.append(f"No usable location was given; searched all of {name}.")
                else:
                    request = request.model_copy(
                        update={
                            "location_scope": "city",
                            "country_code": code,
                            "location_confirmed": True,
                        }
                    )
                    assumptions.append(f"Assumed '{request.location}' is in {name}.")
        return request, assumptions
