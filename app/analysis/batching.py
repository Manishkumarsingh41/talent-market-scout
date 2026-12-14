"""Batch helpers for the map-reduce style analysis step."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import TypeVar

T = TypeVar("T")


def make_batches(items: Sequence[T], size: int) -> list[list[T]]:
    if size < 1:
        raise ValueError("batch size must be >= 1")
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def reconcile_ids(
    expected: Collection[str], annotated: Mapping[str, object]
) -> tuple[list[str], list[str]]:
    """Return (missing, unexpected) posting ids after merging batch outputs.

    Annotations are keyed by posting id, so a posting can never be counted twice;
    this check catches postings a batch failed to return and ids nobody asked for.
    """
    expected_set = set(expected)
    missing = [pid for pid in expected if pid not in annotated]
    unexpected = [pid for pid in annotated if pid not in expected_set]
    return missing, unexpected
