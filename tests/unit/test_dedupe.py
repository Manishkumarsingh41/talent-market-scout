from app.analysis.dedupe import deduplicate, title_seniority
from tests.fixtures.fakes import make_posting


def test_same_source_id_is_kept_once_newest_wins():
    old = make_posting(1, days_old=5)
    new = make_posting(1, days_old=1)
    result = deduplicate([old, new, old], ["Data Analyst"], "any")
    assert len(result.postings) == 1 and result.duplicate_ids == 2
    assert result.postings[0].created_at == new.created_at


def test_reposts_with_same_title_company_location_and_text_are_merged():
    a = make_posting(1, company="Acme", description="SQL")
    b = make_posting(2, company="Acme", description="SQL", days_old=1)
    b = b.model_copy(update={"description": a.description})
    result = deduplicate([a, b], ["Data Analyst"], "any")
    assert len(result.postings) == 1 and result.duplicate_reposts == 1


def test_separate_openings_at_the_same_company_are_kept():
    a = make_posting(1, company="Acme", description="Marketing analytics team")
    b = make_posting(2, company="Acme", description="Finance reporting team")
    assert len(deduplicate([a, b], ["Data Analyst"], "any").postings) == 2


def test_postings_without_company_are_not_merged_by_fingerprint():
    a = make_posting(1, company="")
    b = make_posting(2, company="").model_copy(update={"description": a.description})
    assert len(deduplicate([a, b], ["Data Analyst"], "any").postings) == 2


def test_irrelevant_titles_are_filtered():
    postings = [
        make_posting(1),
        make_posting(2, title="Senior Data Analyst"),
        make_posting(3, title="Sales Executive"),
        make_posting(4, title="Data Engineer"),
    ]
    result = deduplicate(postings, ["Data Analyst"], "any")
    assert {p.title for p in result.postings} == {"Data Analyst", "Senior Data Analyst"}
    assert result.irrelevant == 2


def test_conflicting_seniority_is_filtered():
    postings = [
        make_posting(1, title="Junior Data Analyst"),
        make_posting(2, title="Senior Data Analyst"),
        make_posting(3, title="Data Analyst"),
    ]
    result = deduplicate(postings, ["Data Analyst"], "senior")
    assert {p.title for p in result.postings} == {"Senior Data Analyst", "Data Analyst"}
    assert title_seniority("Sr. Data Analyst") == "senior"
