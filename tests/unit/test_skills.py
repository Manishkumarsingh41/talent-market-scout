from app.analysis.skills import (
    canonicalize_skill,
    extract_skills_lexicon,
    rank_skills,
    skill_is_grounded,
)


def test_spelling_variants_merge_to_one_canonical_name():
    for raw in ["Postgres", "postgresql", "PostgreSQL", "postgre sql"]:
        assert canonicalize_skill(raw) == "PostgreSQL"
    assert canonicalize_skill("PowerBI") == canonicalize_skill("power bi") == "Power BI"
    assert canonicalize_skill("k8s") == "Kubernetes"
    assert canonicalize_skill("123") is None


def test_unknown_skills_keep_sensible_casing():
    assert canonicalize_skill("data storytelling") == "Data Storytelling"
    assert canonicalize_skill("dbt") == "dbt"
    assert canonicalize_skill("SAP FICO") == "SAP FICO"


def test_each_skill_counts_once_per_posting():
    ranked = rank_skills(
        {"a": ["Postgres", "PostgreSQL", "SQL"], "b": ["postgresql"], "c": ["SQL"]},
        total_postings=3,
    )
    counts = {s.skill: s.postings for s in ranked}
    assert counts == {"PostgreSQL": 2, "SQL": 2}
    assert ranked[0].share == round(2 / 3, 4)


def test_unknown_variants_are_grouped():
    ranked = rank_skills({"a": ["Data Ops"], "b": ["data-ops"], "c": ["DataOps"]}, 3)
    assert len(ranked) == 1 and ranked[0].postings == 3


def test_lexicon_respects_word_boundaries():
    found = extract_skills_lexicon("Excellent JavaScript and PostgreSQL skills; go-to person.")
    assert found == {"JavaScript", "PostgreSQL"}
    assert "R" in extract_skills_lexicon("Python or R for statistics")
    assert "R" not in extract_skills_lexicon("Join our R&D team")


def test_grounding_rejects_skills_the_posting_never_mentions():
    text = "We need SQL, Postgres and strong stakeholder management."
    assert skill_is_grounded("PostgreSQL", text)
    assert skill_is_grounded("Stakeholder management", text)
    assert not skill_is_grounded("Kubernetes", text)
    assert not skill_is_grounded("Data Storytelling", text)
