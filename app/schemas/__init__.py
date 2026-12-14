"""Pydantic models. `all_models()` feeds the checkpoint deserialization allowlist."""

from __future__ import annotations

import inspect

from pydantic import BaseModel

from app.schemas import analysis, brief, postings, request, search

_MODULES = (analysis, brief, postings, request, search)


def all_models() -> list[type[BaseModel]]:
    models: list[type[BaseModel]] = []
    for module in _MODULES:
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BaseModel) and obj.__module__ == module.__name__:
                models.append(obj)
    return models
