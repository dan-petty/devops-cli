"""The repository of the work that a log record belongs to (#4576).

The Service sets a repository scope around each unit of its work, and `RepoContextFilter` puts the
casefolded `owner/name` of that repository on each record that the JSON handler or the
OpenTelemetry handler gets, so one Grafana variable filters the logs, the metrics and the traces
for one repository with one value.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Final

from devops_cli.github.repo_ref import RepoRef, repo_ref_or_none

_CURRENT: Final[ContextVar[RepoRef | None]] = ContextVar("devops_cli_current_repo", default=None)


def current_repo() -> RepoRef | None:
    """The repository of the innermost scope that is open, or None outside every scope."""
    return _CURRENT.get()


@contextmanager
def repo_scope(repo: str | None) -> Iterator[None]:
    """Name `repo` as the current repository for the block. A value that is None or no
    `owner/name` names no repository, and the records of the block then carry no `repo`."""
    token = _CURRENT.set(repo_ref_or_none(repo))
    try:
        yield
    finally:
        _CURRENT.reset(token)


class RepoContextFilter(logging.Filter):
    """Set `repo` on each record to the casefolded key of the current repository. A record
    written with no current repository is left as it is, so a service-level line gets no key.
    The filter replaces a `repo` that the record already carries, because a delivery's record
    holds the GitHub spelling of its repository (#4576)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if (ref := _CURRENT.get()) is not None:
            setattr(record, "repo", ref.key)
        return True


__all__ = ["RepoContextFilter", "current_repo", "repo_scope"]
