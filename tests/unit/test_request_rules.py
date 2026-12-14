import pytest

from app.agents.request_rules import (
    apply_answers_rules,
    apply_location,
    clarity_questions,
    generic_role_token,
    is_vague,
    parse_request_text,
)
from app.analysis.geo import resolve_location
from app.schemas.request import HiringRequest


def request_for(role: str, location: str) -> HiringRequest:
    base = HiringRequest(raw_text=f"{role}, {location}", role=role, location=location)
    return apply_location(base, resolve_location(location)) if location else base


@pytest.mark.parametrize(
    "text, role, location, seniority, mode, currency",
    [
        ("Data Analyst, Bangalore", "Data Analyst", "Bangalore", "any", "any", None),
        ("Engineer, Texas", "Engineer", "Texas", "any", "any", None),
        (
            "We need 3 senior backend engineers in Austin, remote, paid in USD",
            "Backend Engineer",
            "Austin",
            "senior",
            "remote",
            "USD",
        ),
        (
            "Data Analyst in Bengaluru (hybrid) INR",
            "Data Analyst",
            "Bengaluru",
            "any",
            "hybrid",
            "INR",
        ),
        ("Lead Data Scientist - London", "Data Scientist", "London", "lead", "any", None),
        ("hiring in Bangalore", None, "Bangalore", "any", "any", None),
    ],
)
def test_parse_request_text(text, role, location, seniority, mode, currency):
    parsed = parse_request_text(text)
    assert (parsed.role, parsed.location, parsed.seniority, parsed.work_mode, parsed.currency) == (
        role,
        location,
        seniority,
        mode,
        currency,
    )


def test_generic_role_detection():
    assert generic_role_token("Engineer") == "engineer"
    assert generic_role_token("Senior Engineer") == "engineer"
    assert generic_role_token("Data Analyst") is None


def test_clear_request_has_no_questions():
    questions, issues = clarity_questions(request_for("Data Analyst", "Bangalore"), None, None)
    assert questions == [] and issues == []


def test_engineer_texas_asks_role_and_location_scope():
    questions, _ = clarity_questions(request_for("Engineer", "Texas"), None, None)
    assert [q.field for q in questions] == ["role", "location"]
    assert "Civil Engineer" in questions[0].options
    assert questions[1].options[0] == "All of Texas" and "Austin" in questions[1].options


def test_explicit_state_scope_is_clear():
    questions, _ = clarity_questions(request_for("Data Analyst", "all of Texas"), None, None)
    assert questions == []


@pytest.mark.parametrize(
    "location, field",
    [("Springfield", "country"), ("Remote", "country"), ("Cambridge", "location")],
)
def test_unresolvable_locations_ask_a_question(location, field):
    questions, _ = clarity_questions(request_for("Data Analyst", location), None, None)
    assert [q.field for q in questions] == [field]


def test_never_more_than_three_questions():
    questions, _ = clarity_questions(
        HiringRequest(raw_text="?", role="", location=""), ["A", "B"], "unclear"
    )
    assert 1 <= len(questions) <= 3


def test_llm_role_options_only_used_for_unknown_titles():
    questions, _ = clarity_questions(
        request_for("Associate Partner", "Bangalore"),
        ["Sales Associate Partner", "Law Firm Partner"],
        "vague",
    )
    assert questions[0].options == ["Sales Associate Partner", "Law Firm Partner"]
    known, _ = clarity_questions(request_for("Data Analyst", "Bangalore"), ["X", "Y"], "vague")
    assert known == []


def test_answers_resolve_role_and_location():
    request = request_for("Engineer", "Texas")
    questions, _ = clarity_questions(request, None, None)
    updated, exchanges = apply_answers_rules(
        request, questions, {"role": "software", "location": "whole state"}, 1
    )
    assert updated.role == "Software Engineer"
    assert updated.location_confirmed and updated.location == "Texas"
    assert all(e.resolved for e in exchanges)


def test_numeric_option_and_city_answers():
    request = request_for("Engineer", "Texas")
    questions, _ = clarity_questions(request, None, None)
    updated, _ = apply_answers_rules(request, questions, {"role": "2", "location": "Austin"}, 1)
    assert updated.role == "Civil Engineer"
    assert updated.location == "Austin" and updated.location_scope == "city"


def test_unknown_city_inside_region_is_accepted():
    request = request_for("Civil Engineer", "Texas")
    questions, _ = clarity_questions(request, None, None)
    updated, _ = apply_answers_rules(request, questions, {"location": "Round Rock"}, 1)
    assert updated.location == "Round Rock" and updated.region == "Texas"


@pytest.mark.parametrize("answer", ["", "not sure", "any", "idk", "both", "???"])
def test_vague_answers_leave_role_unresolved(answer):
    assert is_vague(answer)
    request = request_for("Engineer", "Bangalore")
    questions, _ = clarity_questions(request, None, None)
    updated, exchanges = apply_answers_rules(request, questions, {"role": answer}, 1)
    assert updated.role == "Engineer" and not exchanges[0].resolved


def test_country_answer_for_unknown_city():
    request = request_for("Data Analyst", "Mangalore")
    questions, _ = clarity_questions(request, None, None)
    updated, exchanges = apply_answers_rules(request, questions, {"country": "India"}, 1)
    assert updated.country_code == "in" and exchanges[0].resolved
    assert clarity_questions(updated, None, None)[0] == []
