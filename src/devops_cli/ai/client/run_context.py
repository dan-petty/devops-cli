"""Per-run gateway trace identifier carried across model calls of one agent run (#5437)."""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_MAX_RUN_ID_CHARS = 64
_INVALID_JOB_CHARS = re.compile(r"[^a-z0-9_-]+")

_current_run_id: ContextVar[str | None] = ContextVar("current_run_id", default=None)


def current_run_id() -> str | None:
    """Return the active agent run id, or None outside an agent run."""
    return _current_run_id.get()


def _sanitize_job(job: str) -> str:
    """Normalise `job` to match `[a-z0-9][a-z0-9_-]*` without `@` or email-like domains."""
    local = job.split("@", 1)[0].strip().lower()
    cleaned = _INVALID_JOB_CHARS.sub("-", local).strip("-_")
    if not cleaned or not cleaned[0].isalnum():
        return "run"
    return cleaned


def build_run_id(job: str, item: int, attempt: int = 1) -> str:
    """Build `<job>-<item>-<attempt>-<8 hex>`, capped at 64 characters and free of `@`."""
    suffix = f"-{max(0, int(item))}-{max(0, int(attempt))}-{secrets.token_hex(4)}"
    max_job_len = max(1, _MAX_RUN_ID_CHARS - len(suffix))
    clean_job = _sanitize_job(job)[:max_job_len].rstrip("-_")
    if not clean_job or not clean_job[0].isalnum():
        clean_job = "run"[:max_job_len]
    return f"{clean_job}{suffix}"[:_MAX_RUN_ID_CHARS]


@contextmanager
def agent_run_context(
    job: str, item: int, attempt: int = 1, *, run_id: str | None = None
) -> Iterator[str]:
    """Set the active agent run id for one run and reset it when exiting."""
    rid = run_id if run_id is not None else build_run_id(job, item, attempt)
    token = _current_run_id.set(rid)
    try:
        yield rid
    finally:
        _current_run_id.reset(token)


@contextmanager
def ensure_agent_run_context(job: str, item: int, attempt: int = 1) -> Iterator[str]:
    """Ensure an active agent run id, reusing an enclosing run id if one is already set."""
    if existing := current_run_id():
        yield existing
        return
    with agent_run_context(job, item, attempt) as rid:
        yield rid
