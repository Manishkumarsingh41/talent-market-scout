"""Builds MarketStats from deduplicated postings and merged per-posting annotations."""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime

from app.analysis.salary import compute_compensation
from app.analysis.skills import rank_skills
from app.schemas.analysis import (
    BatchReport,
    CountItem,
    DemandStats,
    MarketStats,
    OutlookSignals,
    PostingAnnotation,
    SkillStats,
)
from app.schemas.postings import JobPosting


def _top(
    counter: Counter[str],
    total: int,
    limit: int,
    names: dict[str, str],
    examples: dict[str, list[str]],
) -> list[CountItem]:
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:limit]
    return [
        CountItem(
            label=names[k],
            postings=v,
            share=round(v / max(total, 1), 4),
            example_posting_ids=examples[k][:3],
        )
        for k, v in ranked
    ]


def compute_demand(
    postings: Sequence[JobPosting], now: datetime, window_days: int, total_available: int | None
) -> DemandStats:
    ages = [
        max((now - p.created_at).total_seconds() / 86400, 0.0)
        for p in postings
        if p.created_at is not None
    ]
    employers: Counter[str] = Counter()
    employer_names: dict[str, str] = {}
    employer_examples: dict[str, list[str]] = {}
    titles: Counter[str] = Counter()
    title_names: dict[str, str] = {}
    title_examples: dict[str, list[str]] = {}
    unknown = 0
    for posting in postings:
        title_key = " ".join(posting.title.lower().split())
        title_names.setdefault(title_key, " ".join(posting.title.split()))
        title_examples.setdefault(title_key, []).append(posting.posting_id)
        titles[title_key] += 1
        if not posting.company:
            unknown += 1
            continue
        key = posting.company.strip().lower()
        employer_names.setdefault(key, posting.company.strip())
        employer_examples.setdefault(key, []).append(posting.posting_id)
        employers[key] += 1

    n = len(postings)
    top_employers = _top(employers, n, 8, employer_names, employer_examples)
    top_titles = _top(titles, n, 8, title_names, title_examples)
    return DemandStats(
        relevant_postings=n,
        total_available=total_available,
        window_days=window_days,
        posted_last_7_days=sum(a <= 7 for a in ages),
        posted_last_30_days=sum(a <= 30 for a in ages),
        undated=n - len(ages),
        median_age_days=round(statistics.median(ages), 1) if ages else None,
        distinct_employers=len(employers),
        employer_unknown=unknown,
        top_employers=top_employers,
        top_titles=top_titles,
    )


def compute_skill_stats(
    postings: Sequence[JobPosting],
    annotations: Mapping[str, PostingAnnotation],
    batch_reports: Sequence[BatchReport],
) -> SkillStats:
    ids = [p.posting_id for p in postings]
    skill_map = {pid: annotations[pid].skills for pid in ids if pid in annotations}
    methods = Counter(annotations[pid].method for pid in ids if pid in annotations)
    return SkillStats(
        postings_annotated=len(skill_map),
        postings_with_skills=sum(bool(s) for s in skill_map.values()),
        top_skills=rank_skills(skill_map, total_postings=len(ids)),
        methods=dict(methods),
        dropped_unsupported=sum(r.dropped_unsupported_skills for r in batch_reports),
    )


def build_market_stats(
    *,
    postings: Sequence[JobPosting],
    annotations: Mapping[str, PostingAnnotation],
    batch_reports: Sequence[BatchReport],
    now: datetime,
    window_days: int,
    total_available: int | None,
    market_currency: str,
    requested_currency: str | None,
    fx_rates: Mapping[str, float],
    broadening_used: int,
    retrieval_errors: int,
    min_relevant: int,
) -> MarketStats:
    demand = compute_demand(postings, now, window_days, total_available)
    compensation = compute_compensation(postings, market_currency, requested_currency, fx_rates)
    skills = compute_skill_stats(postings, annotations, batch_reports)
    dated = demand.relevant_postings - demand.undated
    signals = OutlookSignals(
        relevant_postings=demand.relevant_postings,
        total_available=total_available,
        distinct_employers=demand.distinct_employers,
        fresh_share_7d=round(demand.posted_last_7_days / dated, 4) if dated else None,
        broadening_used=broadening_used,
        retrieval_errors=retrieval_errors,
    )
    return MarketStats(
        demand=demand,
        compensation=compensation,
        skills=skills,
        signals=signals,
        limited_sample=demand.relevant_postings < min_relevant,
        analysed_posting_ids=[p.posting_id for p in postings],
    )
