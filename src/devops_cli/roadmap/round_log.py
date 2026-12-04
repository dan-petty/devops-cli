"""One log line for each failed item and each implement attempt of the roadmap jobs (#4535).

A line holds numbers, names of steps, states and classes, and never a text of the model. Each
line ends with the devops-cli version of the process: the release workflow builds the Service
image only for a release, so the version names one image. An implement attempt also names the
digest of the runner image that its Job ran.

Each line names the repository before the item: the Service runs the rows of more than one
repository in one process, and two repositories can have an item with the same number. A run
with no repository writes `repo=none`.
"""

from __future__ import annotations

import logging

from devops_cli import __version__

logger = logging.getLogger(__name__)


def log_failed_item(repo: str, item: int, step: str, failure_class: str) -> None:
    """Log one item that a stage round failed, with the step and the class of its error."""
    logger.info(
        "stage item failed: repo=%s item=#%d step=%s class=%s version=%s",
        repo or "none",
        item,
        step,
        failure_class,
        __version__,
    )


def log_implement_attempt(
    repo: str,
    item: int,
    *,
    state: str,
    failure_class: str | None,
    repair_rounds: int,
    tokens: int,
    digest: str | None,
) -> None:
    """Log one implement Job that ended: its state, the class of its failure, its repair rounds,
    the tokens that it spent, and the digest of the runner image that it ran."""
    logger.info(
        "implement attempt: repo=%s item=#%d state=%s class=%s repair_rounds=%d tokens=%d "
        "digest=%s version=%s",
        repo or "none",
        item,
        state,
        failure_class or "none",
        repair_rounds,
        tokens,
        digest or "none",
        __version__,
    )


__all__ = [
    "log_failed_item",
    "log_implement_attempt",
]
