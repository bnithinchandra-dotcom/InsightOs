"""Invocation-local budget derived from a durable, database-clock deadline."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from app.agent.contracts import ProviderError


_deadline: ContextVar[float | None] = ContextVar("request_workflow_deadline", default=None)


@contextmanager
def active_deadline(remaining_seconds: float):
    token = _deadline.set(monotonic() + max(0.0, remaining_seconds))
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining_seconds() -> float | None:
    deadline = _deadline.get()
    if deadline is None:
        return None
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ProviderError("workflow_deadline_exceeded", "The workflow deadline expired.")
    return remaining


def bound_seconds(limit: float) -> float:
    remaining = remaining_seconds()
    return min(limit, remaining) if remaining is not None else limit
