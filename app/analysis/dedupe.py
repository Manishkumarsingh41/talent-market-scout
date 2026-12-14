"""Duplicate removal and relevance filtering for fetched postings."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.schemas.postings import JobPosting
from app.schemas.request import Seniority

_STOPWORDS = {"and", "or", "the", "a", "an", "of", "for", "in", "at", "with", "to", "-", "&"}
_SENIORITY_WORDS: dict[str, Seniority] = {
    "intern": "intern",
    "internship": "intern",
    "trainee": "intern",
    "graduate": "junior",
    "junior": "junior",
    "jr": "junior",
    "entry": "junior",
    "associate": "junior",
    "senior": "senior",
    "sr": "senior",
    "lead": "lead",
    "principal": "lead",
    "staff": "lead",
    "head": "lead",
    "chief": "lead",
    "mid": "mid",
    "ii": "mid",
    "iii": "senior",
}
_SYNONYMS = {
    "dev": "developer",
    "devs": "developer",
    "eng": "engineer",
    "engr": "engineer",
    "mgr": "manager",
    "analytics": "analyst",
    "bi": "business intelligence",
}
_LEVEL_ORDER = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4}


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9+#.]+", text.lower().replace("/", " "))
    out: list[str] = []
    for word in words:
        word = word.strip(".")
        expanded = _SYNONYMS.get(word, word)
        for part in expanded.split():
            if part and part not in _STOPWORDS:
                out.append(part[:-1] if len(part) > 4 and part.endswith("s") else part)
    return out


def core_tokens(title: str) -> frozenset[str]:
    """Title words that define the role, without seniority words."""
    return frozenset(t for t in _tokens(title) if t not in _SENIORITY_WORDS)


def title_seniority(title: str) -> Seniority | None:
    for token in _tokens(title):
        if token in _SENIORITY_WORDS:
            return _SENIORITY_WORDS[token]
    return None


def is_relevant(
    posting: JobPosting, variant_tokens: Sequence[frozenset[str]], seniority: Seniority
) -> bool:
    """A posting is relevant when its title contains every core word of at least one
    searched title variant, and does not explicitly sit at a conflicting level."""
    title_words = set(_tokens(posting.title))
    if not any(tokens and tokens <= title_words for tokens in variant_tokens):
        return False
    if seniority != "any":
        level = title_seniority(posting.title)
        if level is not None and abs(_LEVEL_ORDER[level] - _LEVEL_ORDER[seniority]) > 1:
            return False
    return True


def _fingerprint(posting: JobPosting) -> tuple[str, str, str, str]:
    """Same title, employer, location and opening text => the same job re-advertised.

    The description signature keeps genuinely separate openings (same title at the
    same company) apart when their ads differ.
    """
    title = " ".join(sorted(_tokens(posting.title)))
    company = re.sub(r"[^a-z0-9]", "", (posting.company or "").lower())
    location = re.sub(r"[^a-z0-9]", "", (posting.location or "").lower())
    body = re.sub(r"[^a-z0-9]", "", posting.description.lower())[:300]
    return title, company, location, hashlib.sha1(body.encode()).hexdigest()


@dataclass(frozen=True)
class DedupeResult:
    postings: list[JobPosting]
    fetched: int
    duplicate_ids: int
    duplicate_reposts: int
    irrelevant: int

    @property
    def duplicates_removed(self) -> int:
        return self.duplicate_ids + self.duplicate_reposts


def deduplicate(
    postings: Iterable[JobPosting], variant_titles: Sequence[str], seniority: Seniority
) -> DedupeResult:
    """Remove exact duplicates (same source id) and reposts (same title, company,
    location and ad text), keeping the most recent copy, then drop irrelevant titles."""
    items = list(postings)
    by_id: dict[str, JobPosting] = {}
    for posting in items:
        current = by_id.get(posting.posting_id)
        if current is None or _newer(posting, current):
            by_id[posting.posting_id] = posting
    duplicate_ids = len(items) - len(by_id)

    by_fingerprint: dict[tuple[str, str, str, str], JobPosting] = {}
    unknown_company: list[JobPosting] = []
    for posting in by_id.values():
        if not posting.company:
            unknown_company.append(posting)  # cannot tell reposts apart without a company
            continue
        key = _fingerprint(posting)
        current = by_fingerprint.get(key)
        if current is None or _newer(posting, current):
            by_fingerprint[key] = posting
    unique = list(by_fingerprint.values()) + unknown_company
    reposts = len(by_id) - len(unique)

    variants = [core_tokens(t) for t in variant_titles]
    relevant = [p for p in unique if is_relevant(p, variants, seniority)]
    relevant.sort(key=lambda p: p.created_at.timestamp() if p.created_at else 0, reverse=True)
    return DedupeResult(
        postings=relevant,
        fetched=len(items),
        duplicate_ids=duplicate_ids,
        duplicate_reposts=reposts,
        irrelevant=len(unique) - len(relevant),
    )


def _newer(candidate: JobPosting, current: JobPosting) -> bool:
    if candidate.created_at and current.created_at:
        return candidate.created_at > current.created_at
    return candidate.created_at is not None and current.created_at is None
