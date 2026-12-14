"""Reasoning components used by graph nodes.

`RuleBasedReasoner` is fully deterministic (used offline and in tests).
`LLMReasoner` adds a chat model on top of it and falls back to the rules whenever the
model errors or keeps returning invalid structured output. Each method returns an
`Outcome` whose `note` explains any fallback, so it can be surfaced in run notes.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents import prompts
from app.agents.llm import LLMCircuitBreaker, invoke_structured
from app.agents.planning import merge_titles, rule_title_suggestions
from app.agents.request_rules import (
    apply_answers_rules,
    apply_location,
    generic_role_token,
    is_known_specific,
    is_vague,
    parse_request_text,
    smart_title,
)
from app.analysis.geo import ADZUNA_COUNTRIES, resolve_location
from app.analysis.outlook import OutlookDecision
from app.analysis.skills import canonicalize_skill, extract_skills_lexicon, skill_is_grounded
from app.core.errors import LLMOutputError
from app.schemas.analysis import PostingAnnotation, SkillExtractionBatch
from app.schemas.brief import BriefDraft, Fact
from app.schemas.postings import JobPosting
from app.schemas.request import (
    ClarificationExchange,
    ClarifyingQuestion,
    HiringRequest,
    ParsedRequest,
    RequestUpdate,
    RoleReview,
)
from app.schemas.search import SearchPlan, TitleSuggestions

T = TypeVar("T")
SKILL_TEXT_CHARS = 900


@dataclass(frozen=True)
class Outcome(Generic[T]):
    value: T
    note: str | None = None


@dataclass(frozen=True)
class SkillBatchResult:
    annotations: dict[str, PostingAnnotation]
    dropped_unsupported: int
    method: Literal["llm", "lexicon"]


@dataclass(frozen=True)
class BriefInputs:
    facts: Sequence[Fact]
    decision: OutlookDecision
    request: HiringRequest
    plan: SearchPlan
    data_source: str
    limited_sample: bool
    feedback: Sequence[str]


class Reasoner(Protocol):
    def parse_request(self, text: str) -> Outcome[ParsedRequest]: ...

    def review_role(self, request: HiringRequest) -> Outcome[RoleReview | None]: ...

    def interpret_answers(
        self,
        request: HiringRequest,
        questions: list[ClarifyingQuestion],
        answers: dict[str, str],
        round_number: int,
    ) -> Outcome[tuple[HiringRequest, list[ClarificationExchange]]]: ...

    def suggest_titles(self, request: HiringRequest) -> Outcome[tuple[list[str], list[str]]]: ...

    def extract_skills(self, postings: Sequence[JobPosting]) -> Outcome[SkillBatchResult]: ...

    def write_brief(self, inputs: BriefInputs) -> Outcome[BriefDraft | None]: ...


def _posting_text(posting: JobPosting) -> str:
    return f"{posting.title}. {posting.description}"


def lexicon_annotations(postings: Sequence[JobPosting]) -> dict[str, PostingAnnotation]:
    return {
        p.posting_id: PostingAnnotation(
            posting_id=p.posting_id,
            skills=sorted(extract_skills_lexicon(_posting_text(p))),
            method="lexicon",
        )
        for p in postings
    }


class RuleBasedReasoner:
    def parse_request(self, text: str) -> Outcome[ParsedRequest]:
        return Outcome(parse_request_text(text))

    def review_role(self, request: HiringRequest) -> Outcome[RoleReview | None]:
        return Outcome(None)

    def interpret_answers(self, request, questions, answers, round_number):
        return Outcome(apply_answers_rules(request, questions, answers, round_number))

    def suggest_titles(self, request: HiringRequest) -> Outcome[tuple[list[str], list[str]]]:
        return Outcome(merge_titles(request.role, rule_title_suggestions(request.role)))

    def extract_skills(self, postings: Sequence[JobPosting]) -> Outcome[SkillBatchResult]:
        return Outcome(SkillBatchResult(lexicon_annotations(postings), 0, "lexicon"))

    def write_brief(self, inputs: BriefInputs) -> Outcome[BriefDraft | None]:
        return Outcome(None)


class LLMReasoner:
    """Rules first; the model handles what the rules cannot (and its output is checked)."""

    def __init__(
        self,
        model: BaseChatModel,
        breaker: LLMCircuitBreaker | None = None,
        structured_attempts: int = 2,
    ) -> None:
        self._model = model
        self._attempts = structured_attempts
        self._breaker = breaker or LLMCircuitBreaker()

    def _call(self, schema, system: str, payload: object):
        content = (
            payload
            if isinstance(payload, str)
            else json.dumps(payload, default=str, ensure_ascii=False)
        )
        return invoke_structured(
            self._model,
            schema,
            [SystemMessage(content=system), HumanMessage(content=content)],
            attempts=self._attempts,
            breaker=self._breaker,
        )

    def parse_request(self, text: str) -> Outcome[ParsedRequest]:
        rules = parse_request_text(text)
        if rules.role and rules.location and len(text.split()) <= 8:
            return Outcome(rules)
        try:
            parsed: ParsedRequest = self._call(ParsedRequest, prompts.PARSE_REQUEST, text)
        except LLMOutputError as exc:
            return Outcome(rules, f"Request parsing fell back to rules: {exc}")
        currency = (
            parsed.currency.upper()
            if parsed.currency and len(parsed.currency) == 3 and parsed.currency.isalpha()
            else None
        )
        return Outcome(
            ParsedRequest(
                role=smart_title(parsed.role) if parsed.role else rules.role,
                location=parsed.location or rules.location,
                seniority=parsed.seniority if parsed.seniority != "any" else rules.seniority,
                work_mode=parsed.work_mode if parsed.work_mode != "any" else rules.work_mode,
                currency=currency or rules.currency,
            )
        )

    def review_role(self, request: HiringRequest) -> Outcome[RoleReview | None]:
        role = request.role.strip()
        if not role or generic_role_token(role) or is_known_specific(role):
            return Outcome(None)  # the rules already decide these
        try:
            review: RoleReview = self._call(
                RoleReview, prompts.ROLE_REVIEW, {"job_title": role, "location": request.location}
            )
        except LLMOutputError as exc:
            return Outcome(None, f"Role ambiguity check skipped (LLM unavailable): {exc}")
        options = [o for o in review.role_options if 2 <= len(o) <= 80][:4]
        if review.role_is_ambiguous and len(options) >= 2:
            return Outcome(review.model_copy(update={"role_options": options}))
        return Outcome(None)

    def interpret_answers(self, request, questions, answers, round_number):
        updated, exchanges = apply_answers_rules(request, questions, answers, round_number)
        pending = [e for e in exchanges if not e.resolved and not is_vague(e.answer)]
        if not pending:
            return Outcome((updated, exchanges))
        payload = {
            "request": updated.model_dump(
                include={"role", "location", "country_code", "region", "seniority", "work_mode"}
            ),
            "answers": [
                {
                    "question_id": e.question_id,
                    "field": e.field,
                    "question": e.question,
                    "answer": e.answer,
                }
                for e in pending
            ],
        }
        try:
            change: RequestUpdate = self._call(RequestUpdate, prompts.INTERPRET_ANSWERS, payload)
        except LLMOutputError as exc:
            return Outcome((updated, exchanges), f"Answer interpretation fell back to rules: {exc}")
        applied: set[str] = set()
        if change.role and 2 <= len(change.role) <= 100:
            updated = updated.model_copy(update={"role": smart_title(change.role)})
            applied.add("role")
        if change.country_code and change.country_code.lower() in ADZUNA_COUNTRIES:
            updated = updated.model_copy(
                update={"country_code": change.country_code.lower(), "location_confirmed": True}
            )
            applied.add("country")
        if change.location:
            resolution = resolve_location(change.location)
            if resolution.kind == "unknown" and updated.region:
                resolution = resolve_location(f"{change.location}, {updated.region}")
            if resolution.kind in ("city", "region", "country"):
                updated = apply_location(updated, resolution).model_copy(
                    update={"location_confirmed": True}
                )
                applied.add("location")
        if change.location_scope == "region" and updated.location_scope == "region":
            updated = updated.model_copy(update={"location_confirmed": True})
            applied.add("location")
        if change.seniority and change.seniority != "any":
            updated = updated.model_copy(update={"seniority": change.seniority})
            applied.add("seniority")
        if change.work_mode and change.work_mode != "any":
            updated = updated.model_copy(update={"work_mode": change.work_mode})
            applied.add("work_mode")
        unresolved = set(change.unresolved_question_ids)
        exchanges = [
            e.model_copy(update={"resolved": True})
            if (not e.resolved and e.field in applied and e.question_id not in unresolved)
            else e
            for e in exchanges
        ]
        return Outcome((updated, exchanges))

    def suggest_titles(self, request: HiringRequest) -> Outcome[tuple[list[str], list[str]]]:
        rules = rule_title_suggestions(request.role)
        try:
            llm: TitleSuggestions = self._call(
                TitleSuggestions,
                prompts.SUGGEST_TITLES,
                {
                    "role": request.role,
                    "seniority": request.seniority,
                    "location": request.location,
                },
            )
        except LLMOutputError as exc:
            return Outcome(
                merge_titles(request.role, rules), f"Title variants came from rules only: {exc}"
            )
        return Outcome(merge_titles(request.role, rules, llm))

    def extract_skills(self, postings: Sequence[JobPosting]) -> Outcome[SkillBatchResult]:
        payload = [
            {"id": p.posting_id, "title": p.title, "text": p.description[:SKILL_TEXT_CHARS]}
            for p in postings
        ]
        try:
            batch: SkillExtractionBatch = self._call(
                SkillExtractionBatch, prompts.EXTRACT_SKILLS, payload
            )
        except LLMOutputError as exc:
            return Outcome(
                SkillBatchResult(lexicon_annotations(postings), 0, "lexicon"),
                f"Skill extraction used the lexicon for {len(postings)} postings: {exc}",
            )
        by_id = {p.posting_id: p for p in postings}
        llm_skills: dict[str, list[str]] = {}
        for item in batch.items:
            if item.posting_id in by_id:  # ids the model made up are ignored
                llm_skills.setdefault(item.posting_id, []).extend(item.skills)
        annotations: dict[str, PostingAnnotation] = {}
        dropped = 0
        for posting_id, posting in by_id.items():
            text = _posting_text(posting)
            lexicon = extract_skills_lexicon(text)
            if posting_id not in llm_skills:
                annotations[posting_id] = PostingAnnotation(
                    posting_id=posting_id, skills=sorted(lexicon), method="lexicon"
                )
                continue
            grounded: set[str] = set()
            for raw in llm_skills[posting_id]:
                canonical = canonicalize_skill(raw)
                if canonical and skill_is_grounded(raw, text):
                    grounded.add(canonical)
                else:
                    dropped += 1
            annotations[posting_id] = PostingAnnotation(
                posting_id=posting_id, skills=sorted(grounded | lexicon), method="llm+lexicon"
            )
        return Outcome(SkillBatchResult(annotations, dropped, "llm"))

    def write_brief(self, inputs: BriefInputs) -> Outcome[BriefDraft | None]:
        payload = {
            "request": inputs.request.headline(),
            "location": inputs.plan.location_label,
            "data_source": inputs.data_source,
            "limited_sample": inputs.limited_sample,
            "facts": [
                f.model_dump(
                    include={"id", "dimension", "statement", "supporting_postings", "confidence"}
                )
                for f in inputs.facts
            ],
            "hiring_outlook": {
                "label": inputs.decision.label,
                "baseline_reason": inputs.decision.reason,
            },
            "advertised_titles_hint": inputs.plan.title_variants,
        }
        if inputs.feedback:
            payload["previous_attempt_errors"] = list(inputs.feedback)
        try:
            draft: BriefDraft = self._call(BriefDraft, prompts.WRITE_BRIEF, payload)
        except LLMOutputError as exc:
            return Outcome(None, f"Brief writing fell back to the template: {exc}")
        return Outcome(draft)
