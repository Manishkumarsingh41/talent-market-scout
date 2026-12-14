"""Deterministic request parsing, clarity rules and answer handling.

The LLM is used on top of these rules (see reasoner.py), never instead of them: the
rules alone decide the two cases the brief calls out - a generic job title and a
location whose scope or country is unclear - so a clear request like
"Data Analyst, Bangalore" can never be held up by a model being over-cautious.
"""

from __future__ import annotations

import re

from app.analysis.dedupe import core_tokens
from app.analysis.geo import (
    ADZUNA_COUNTRIES,
    LocationResolution,
    cities_in_region,
    country_name,
    resolve_country,
    resolve_location,
)
from app.schemas.request import (
    ClarificationExchange,
    ClarifyingQuestion,
    HiringRequest,
    ParsedRequest,
    Seniority,
    WorkMode,
)

GENERIC_ROLE_OPTIONS: dict[str, list[str]] = {
    "engineer": [
        "Software Engineer",
        "Civil Engineer",
        "Mechanical Engineer",
        "Electrical Engineer",
    ],
    "developer": ["Software Developer", "Web Developer", "Mobile App Developer"],
    "manager": ["Product Manager", "Project Manager", "Engineering Manager", "Sales Manager"],
    "analyst": ["Data Analyst", "Business Analyst", "Financial Analyst", "Security Analyst"],
    "consultant": ["Management Consultant", "IT Consultant", "SAP Consultant", "Sales Consultant"],
    "designer": ["UX/UI Designer", "Graphic Designer", "Interior Designer"],
    "architect": ["Software Architect", "Solutions Architect", "Building Architect"],
    "scientist": ["Data Scientist", "Research Scientist", "Clinical Research Scientist"],
    "pm": ["Product Manager", "Project Manager", "Program Manager"],
    "specialist": ["IT Support Specialist", "Marketing Specialist", "HR Specialist"],
    "associate": ["Sales Associate", "Research Associate", "Operations Associate"],
    "executive": ["Sales Executive", "Marketing Executive", "Account Executive"],
    "technician": ["IT Support Technician", "Lab Technician", "Maintenance Technician"],
    "administrator": ["System Administrator", "Database Administrator", "Office Administrator"],
    "officer": ["Compliance Officer", "Loan Officer", "Security Officer"],
    "coordinator": ["Project Coordinator", "Marketing Coordinator", "Logistics Coordinator"],
    "lead": ["Tech Lead", "Team Lead - Operations", "Sales Lead"],
    "representative": ["Sales Representative", "Customer Service Representative"],
}

# Titles the rules accept as specific even if an LLM second opinion disagrees.
KNOWN_SPECIFIC_TITLES = {
    "data analyst",
    "business analyst",
    "financial analyst",
    "data scientist",
    "data engineer",
    "software engineer",
    "software developer",
    "backend engineer",
    "frontend engineer",
    "full stack developer",
    "devops engineer",
    "machine learning engineer",
    "civil engineer",
    "mechanical engineer",
    "electrical engineer",
    "structural engineer",
    "product manager",
    "project manager",
    "product designer",
    "ux designer",
    "graphic designer",
    "accountant",
    "nurse",
    "registered nurse",
    "teacher",
    "sales executive",
    "hr manager",
    "recruiter",
    "qa engineer",
    "test engineer",
    "cloud engineer",
    "security analyst",
}
_KNOWN_SPECIFIC_KEYS = {" ".join(sorted(core_tokens(t))) for t in KNOWN_SPECIFIC_TITLES}
_ROLE_NOUNS = set(GENERIC_ROLE_OPTIONS) | {
    "programmer",
    "operator",
    "assistant",
    "agent",
    "advisor",
    "nurse",
    "accountant",
    "teacher",
}

_SENIORITY_PATTERNS: list[tuple[Seniority, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(interns?|internship|trainees?)\b", re.I)),
    ("junior", re.compile(r"\b(junior|jr\.?|entry[- ]level|graduates?|freshers?)\b", re.I)),
    ("lead", re.compile(r"\b(lead|principal|staff|head of)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?)\b", re.I)),
    ("mid", re.compile(r"\b(mid[- ]level|mid[- ]senior|intermediate)\b", re.I)),
]
_WORK_MODE_PATTERNS: list[tuple[WorkMode, re.Pattern[str]]] = [
    ("remote", re.compile(r"\b(fully remote|remote|work from home|wfh)\b", re.I)),
    ("hybrid", re.compile(r"\bhybrid\b", re.I)),
    ("onsite", re.compile(r"\b(on[- ]?site|in[- ]office|office[- ]based)\b", re.I)),
]
_CURRENCY_CODES = sorted({c for _, c in ADZUNA_COUNTRIES.values()})
_CURRENCY_PATTERN = re.compile(r"\b(" + "|".join(_CURRENCY_CODES) + r")\b", re.I)
_CURRENCY_WORDS = {
    "₹": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "$": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "£": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "€": "EUR",
    "euro": "EUR",
    "euros": "EUR",
}
_FILLER = re.compile(
    r"^\s*(?:we|i)?\s*(?:are|am)?\s*(?:need|needs|want|wants|looking for|hiring|hire|"
    r"recruiting|searching for|find|find me)\s+(?:a|an|some|\d+)?\s*",
    re.I,
)
_LOWER_WORDS = {"and", "of", "for", "in", "the", "to", "at", "with"}
_VAGUE_ANSWERS = {
    "",
    "any",
    "anything",
    "not sure",
    "unsure",
    "idk",
    "i don't know",
    "i dont know",
    "dont know",
    "don't know",
    "whatever",
    "doesn't matter",
    "does not matter",
    "no idea",
    "n/a",
    "na",
    "none",
    "?",
    "either",
    "both",
    "any of them",
    "you decide",
    "up to you",
    "no preference",
    "all",
    "everything",
    "maybe",
    "hmm",
    "skip",
}
_WHOLE_REGION = re.compile(
    r"\b(all|whole|entire|statewide|state-wide|anywhere|everywhere|across|any city|"
    r"all cities|every city|any)\b",
    re.I,
)


def smart_title(text: str) -> str:
    words = text.split()
    out = []
    for i, word in enumerate(words):
        if any(c.isupper() for c in word[1:]) or (word.isupper() and len(word) <= 5):
            out.append(word)
        elif i > 0 and word.lower() in _LOWER_WORDS:
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


def is_vague(answer: str) -> bool:
    cleaned = re.sub(r"[^\w\s'?/]", "", answer.strip().lower())
    return cleaned in _VAGUE_ANSWERS or len(cleaned) < 2 or not re.search(r"[a-z]", cleaned)


def _singular_last_word(role: str) -> str:
    words = role.split()
    if (
        words
        and len(words[-1]) > 4
        and words[-1].lower().endswith("s")
        and not words[-1].lower().endswith("ss")
    ):
        words[-1] = words[-1][:-1]
    return " ".join(words)


def parse_request_text(text: str) -> ParsedRequest:
    """Rule-based parse of requests like 'Senior Data Analyst in Bangalore, remote, INR'."""
    remaining = " ".join(text.split())
    seniority: Seniority = "any"
    for level, pattern in _SENIORITY_PATTERNS:
        if pattern.search(remaining):
            seniority = level
            remaining = pattern.sub(" ", remaining)
            break
    work_mode: WorkMode = "any"
    for mode, pattern in _WORK_MODE_PATTERNS:
        if pattern.search(remaining):
            work_mode = mode
            remaining = pattern.sub(" ", remaining)
            break
    currency = None
    match = _CURRENCY_PATTERN.search(remaining)
    if match:
        currency = match.group(1).upper()
        remaining = _CURRENCY_PATTERN.sub(" ", remaining)
    else:
        for word, code in _CURRENCY_WORDS.items():
            if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", remaining, re.I):
                currency = code
                remaining = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", remaining, flags=re.I)
                break
    remaining = re.sub(r"\b(?:paid|pay|salary|in currency|currency)\b", " ", remaining, flags=re.I)
    remaining = _FILLER.sub("", remaining)
    remaining = re.sub(r"[()|;]", ",", remaining)

    role_part, location_part = remaining, ""
    split = re.split(
        r"(?:^|\s+)(?:in|at|based in|near)\s+", remaining.strip(), maxsplit=1, flags=re.I
    )
    if len(split) == 2:
        role_part, location_part = split
    elif "," in remaining:
        role_part, location_part = remaining.split(",", 1)
    elif " - " in remaining:
        role_part, location_part = remaining.split(" - ", 1)

    role = " ".join(role_part.strip(" ,.-").split())
    location_bits = [
        b.strip(" .-")
        for b in location_part.split(",")
        if b.strip(" .-") and b.strip(" .-").lower() not in _LOWER_WORDS
    ]
    location = ", ".join(location_bits)
    return ParsedRequest(
        role=smart_title(_singular_last_word(role)) if role else None,
        location=location or None,
        seniority=seniority,
        work_mode=work_mode,
        currency=currency,
    )


def generic_role_token(role: str) -> str | None:
    """Return the generic noun when the title is nothing but that noun ('Engineer')."""
    tokens = core_tokens(role)
    if len(tokens) == 1:
        token = next(iter(tokens))
        return token if token in GENERIC_ROLE_OPTIONS else None
    return None


def is_known_specific(role: str) -> bool:
    return " ".join(sorted(core_tokens(role))) in _KNOWN_SPECIFIC_KEYS


def apply_location(request: HiringRequest, resolution: LocationResolution) -> HiringRequest:
    """Copy a resolved location onto the request."""
    if resolution.kind in ("city", "region", "country"):
        return request.model_copy(
            update={
                "location": resolution.canonical,
                "country_code": resolution.country_code or request.country_code,
                "region": resolution.region,
                "location_scope": resolution.kind,
                "location_confirmed": request.location_confirmed
                or resolution.explicit_scope
                or resolution.kind != "region",
            }
        )
    return request.model_copy(update={"location_scope": "unknown"})


def clarity_questions(
    request: HiringRequest, llm_role_options: list[str] | None, llm_reason: str | None
) -> tuple[list[ClarifyingQuestion], list[str]]:
    """Return (questions, issues). At most three questions, most important first."""
    questions: list[ClarifyingQuestion] = []
    issues: list[str] = []

    if not request.role.strip():
        issues.append("No job title was given.")
        questions.append(
            ClarifyingQuestion(
                id="role", field="role", question="Which role are you hiring for?", options=[]
            )
        )
    else:
        generic = generic_role_token(request.role)
        if generic:
            issues.append(f"'{request.role}' covers several different professions.")
            questions.append(
                ClarifyingQuestion(
                    id="role",
                    field="role",
                    question=f"'{request.role}' can mean quite different jobs. "
                    f"Which kind of {generic} are you hiring?",
                    options=GENERIC_ROLE_OPTIONS[generic],
                )
            )
        elif llm_role_options is not None and not is_known_specific(request.role):
            issues.append(llm_reason or f"'{request.role}' may refer to different roles.")
            questions.append(
                ClarifyingQuestion(
                    id="role",
                    field="role",
                    question=f"'{request.role}' could mean different roles. Which one do you mean?",
                    options=llm_role_options[:4],
                )
            )

    if not request.location.strip():
        issues.append("No location was given.")
        questions.append(
            ClarifyingQuestion(
                id="location",
                field="location",
                question="Which city, region or country should the search cover?",
                options=[],
            )
        )
        return questions[:3], issues

    resolution = resolve_location(request.location)
    if resolution.kind == "unknown" and resolution.alternatives:
        issues.append(f"'{request.location}' matches places in more than one country/state.")
        questions.append(
            ClarifyingQuestion(
                id="location",
                field="location",
                question=f"Which {request.location} do you mean?",
                options=list(resolution.alternatives),
            )
        )
    elif resolution.kind in ("unknown", "remote") and not request.country_code:
        what = (
            "Remote roles are still searched per country."
            if resolution.kind == "remote"
            else f"I don't recognise '{request.location}'."
        )
        issues.append(f"Country for '{request.location}' is unknown.")
        questions.append(
            ClarifyingQuestion(
                id="country",
                field="country",
                question=f"{what} Which country should the search cover?",
                options=["India", "United States", "United Kingdom"],
            )
        )
    elif request.location_scope == "region" and not request.location_confirmed:
        region = request.region or request.location
        issues.append(f"'{request.location}' could mean the whole region or one city in it.")
        cities = cities_in_region(request.country_code or "", region)
        questions.append(
            ClarifyingQuestion(
                id="location",
                field="location",
                question=f"Should the search cover all of {region}, or a specific city?",
                options=[f"All of {region}", *cities],
            )
        )
    return questions[:3], issues


def interpret_role_answer(answer: str, current_role: str, options: list[str]) -> str | None:
    text = answer.strip()
    if text.isdigit() and 1 <= int(text) <= len(options):
        return options[int(text) - 1]
    for option in options:
        if text.lower() == option.lower() or option.lower() in text.lower():
            return option
    tokens = core_tokens(text)
    if tokens & _ROLE_NOUNS:
        return smart_title(_singular_last_word(text))
    if len(text.split()) <= 3 and re.fullmatch(r"[A-Za-z][A-Za-z /&+-]*", text):
        base = current_role.strip()
        return smart_title(f"{text} {base}") if base else smart_title(text)
    return None


def apply_answers_rules(
    request: HiringRequest,
    questions: list[ClarifyingQuestion],
    answers: dict[str, str],
    round_number: int,
) -> tuple[HiringRequest, list[ClarificationExchange]]:
    updated = request
    exchanges: list[ClarificationExchange] = []
    for question in questions:
        answer = str(answers.get(question.id, "") or "").strip()[:200]
        resolved = False
        if question.field == "role" and answer.isdigit():
            role = interpret_role_answer(answer, updated.role, question.options)
            if role:
                updated = updated.model_copy(update={"role": role})
                resolved = True
        elif (
            question.field == "location"
            and updated.location_scope == "region"
            and (
                _WHOLE_REGION.search(answer) or (question.options and answer == question.options[0])
            )
        ):
            updated = updated.model_copy(update={"location_confirmed": True})
            resolved = True
        elif not is_vague(answer):
            if question.field == "role":
                role = interpret_role_answer(answer, updated.role, question.options)
                if role:
                    updated = updated.model_copy(update={"role": role})
                    resolved = True
            elif question.field == "location":
                resolution = resolve_location(answer)
                if resolution.kind == "unknown" and updated.region:
                    resolution = resolve_location(f"{answer}, {updated.region}")
                if resolution.kind in ("city", "region", "country"):
                    updated = apply_location(updated, resolution).model_copy(
                        update={"location_confirmed": True}
                    )
                    resolved = True
            elif question.field == "country":
                code = resolve_country(answer) or resolve_location(answer).country_code
                if code:
                    if resolve_location(updated.location).kind == "remote":
                        updated = updated.model_copy(
                            update={
                                "location": country_name(code) or updated.location,
                                "location_scope": "country",
                                "location_confirmed": True,
                            }
                        )
                    else:
                        updated = updated.model_copy(
                            update={"location_scope": "city", "location_confirmed": True}
                        )
                    updated = updated.model_copy(update={"country_code": code})
                    resolved = True
            elif question.field == "seniority":
                parsed = parse_request_text(answer).seniority
                if parsed != "any":
                    updated = updated.model_copy(update={"seniority": parsed})
                    resolved = True
            elif question.field == "work_mode":
                parsed_mode = parse_request_text(answer).work_mode
                if parsed_mode != "any":
                    updated = updated.model_copy(update={"work_mode": parsed_mode})
                    resolved = True
        exchanges.append(
            ClarificationExchange(
                round=round_number,
                question_id=question.id,
                field=question.field,
                question=question.question,
                answer=answer or "(no answer)",
                resolved=resolved,
            )
        )
    return updated, exchanges
