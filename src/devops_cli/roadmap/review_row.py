"""The review runner Jobs that the watch row starts for due reviews (#7426).

Each due review from `WatchRoundResult.review_due` starts one runner Job from CronJob
`devops-cli-runner` via `job_launcher.launch`:

- Job name: `review-<pull>-<head>` (holds the pull number and the 40-char head SHA, <= 63 chars).
  A later Job of the same head, after one that gave no verdict, has the suffix `-<n>` (#5521).
- A 409 (`ClusterJobExistsError`) for the same head is treated as an already-started review.
- Mode `on` adds `--confirm`, mode `plan` omits `--confirm` and records the started head in the
  watch ledger (`review_head`) so the same head starts at most one Job even after Job TTL deletion,
  and mode `off` creates no Job.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Protocol

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import UNIT_KEY_ANNOTATION
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.job_launcher import (
    CREATED_AT_ANNOTATION,
    RunnerUnit,
    is_service_poll_paused,
    launch,
)
from devops_cli.roadmap.steps.review_state import REVIEW_JOB_DEADLINE_SECONDS

logger = logging.getLogger(__name__)

_K8S_NAME_LIMIT: Final[int] = 63


class _ReviewHeadHolder(Protocol):
    """Minimal protocol satisfied by `WatchLedgerEntry` for plan-mode deduplication."""

    review_head: str | None


@dataclass(frozen=True)
class ReviewDue:
    """One due review item discovered by the watch row."""

    pull: int
    head: str
    item: int
    attempt: int = 1

    @property
    def job_name(self) -> str:
        """The name of the Job of this attempt."""
        return review_job_name(self.pull, self.head, self.attempt)

    @property
    def key(self) -> str:
        """The unit key `<pull>:<head>`."""
        return f"{self.pull}:{self.head}"


@dataclass(frozen=True)
class ReviewRound:
    """Outcome of one review-launcher round."""

    created: tuple[str, ...] = ()
    existed: tuple[str, ...] = ()
    skipped: tuple[int, ...] = ()

    @property
    def started(self) -> tuple[str, ...]:
        """All reviews started in this round, including 409 conflicts on the same head."""
        return (*self.created, *self.existed)


def review_job_name(pull: int, head: str, attempt: int = 1) -> str:
    """Deterministic review Job name `review-<pull>-<head>` (at most 63 characters), with the
    suffix `-<attempt>` from the second attempt on."""
    name = f"review-{pull}-{head.lower()}" + (f"-{attempt}" if attempt > 1 else "")
    if len(name) > _K8S_NAME_LIMIT:
        return name[:_K8S_NAME_LIMIT].rstrip("-")
    return name


def review_args(repo: str, due: ReviewDue, *, confirm: bool) -> tuple[str, ...]:
    """Container base args for `devops roadmap step review` (phases added by `build_job`)."""
    args = (
        "roadmap",
        "step",
        "review",
        "--repo",
        repo,
        "--pull",
        str(due.pull),
        "--head",
        due.head,
    )
    return (*args, "--confirm") if confirm else args


def review_unit(
    repo: str,
    due: ReviewDue,
    *,
    confirm: bool,
    now: datetime,
    name: str | None = None,
) -> RunnerUnit:
    """Build the `RunnerUnit` for one due review."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.REVIEW,
        repo=ref,
        item=due.item,
        args=review_args(repo, due, confirm=confirm),
        name=name or due.job_name,
        deadline=REVIEW_JOB_DEADLINE_SECONDS,
        annotations={
            UNIT_KEY_ANNOTATION: due.key,
            CREATED_AT_ANNOTATION: str(int(now.timestamp())),
        },
    )


def run_review_round(
    repo: str,
    due: Sequence[ReviewDue],
    *,
    now: datetime | None = None,
    jobs: ClusterJobs | None = None,
    recorded_pulls: Mapping[int, _ReviewHeadHolder] | None = None,
) -> ReviewRound:
    """Create one phased runner Job per due review in `due` according to `roadmap.review.mode`, and
    none during the maintenance pause of a scheduled run (#11130)."""
    mode = load_settings().roadmap.review.mode
    if mode == "off" or not due or is_service_poll_paused():
        return ReviewRound()

    moment = now or datetime.now(UTC)
    api = jobs or ClusterJobs()
    confirm = mode == "on"
    created: list[str] = []
    existed: list[str] = []
    skipped: list[int] = []

    for item_due in due:
        entry = recorded_pulls.get(item_due.pull) if recorded_pulls is not None else None
        if mode == "plan" and entry is not None and entry.review_head == item_due.head:
            skipped.append(item_due.pull)
            continue

        unit = review_unit(repo, item_due, confirm=confirm, now=moment)
        try:
            launch(api, unit)
        except ClusterJobExistsError:
            existed.append(unit.name)
            logger.info(
                "Review Job %s already exists for %s#%d; treating as started.",
                unit.name,
                repo,
                item_due.pull,
            )
        else:
            created.append(unit.name)
            logger.info(
                "Started review Job %s for %s#%d (mode=%s).", unit.name, repo, item_due.pull, mode
            )

        if mode == "plan" and entry is not None:
            entry.review_head = item_due.head

    return ReviewRound(
        created=tuple(created),
        existed=tuple(existed),
        skipped=tuple(skipped),
    )


__all__ = [
    "REVIEW_JOB_DEADLINE_SECONDS",
    "ReviewDue",
    "ReviewRound",
    "review_args",
    "review_job_name",
    "review_unit",
    "run_review_round",
]
