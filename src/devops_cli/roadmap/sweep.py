"""Cluster-scheduled reconcile sweep and one-shot metrics runner (#4574, ADR 0049).

Replaces the in-process Service poll and lane workers:
- `acquire_sweep_lock` serializes sweeps of one repository on
  `roadmap:v1:lock:sweep:<owner>/<name>` (non-blocking, renewed while running, fails closed with
  `SharedStateUnavailableError` / exit 75 when Valkey is unreachable).
- `SWEEP_ROWS` holds every deterministic row of `NO_MODEL_ROWS` except `metrics`, `github_status`
  and `cloudflare_status`, plus the unit-submit rows (`intake`, `refine`, `alternatives`, `task`).
- `round_interval_minutes` and `repo_tick_due` round intervals up to 5-minute ticks with a
  per-repository `index % 5` minute offset.
- `should_skip_near_cap` skips non-urgent rows (`metrics` and status pages first) near the shared
  GitHub request cap without waiting; `implement` and `recover` still run.
- `submit_sweep_workflow` creates a stateless `roadmap-sweep` Workflow named from the repository
  and 5-minute tick, ignoring HTTP 409 and writing no due mark or sweep mark.
- `run_metrics_sweep` reads the GitHub and Cloudflare status pages once across all repositories.
"""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from devops_cli.config.constants import CONST_ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import sweep_job_name, sweep_workflow
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.record_lock import (
    _RENEW_JOIN_TIMEOUT_SECONDS,
    _release_quietly,
    _resolve_state_client,
    run_renewal_loop,
)
from devops_cli.roadmap.run import INTAKE_ROWS, MODEL_ROWS, NO_MODEL_ROWS, JobRow
from devops_cli.roadmap.shared_state import _fails_closed
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

SWEEP_LOCK_KIND: Final[str] = "lock:sweep"
SWEEP_TICK_MINUTES: Final[int] = 5
SWEEP_LOCK_TIMEOUT_SECONDS: Final[int] = 300
SWEEP_LOCK_RENEW_INTERVAL_SECONDS: Final[float] = 60.0
SWEEP_NEAR_CAP_RATIO: Final[float] = 0.15

SWEEP_EXCLUDED_ROWS: Final[frozenset[str]] = frozenset(
    {"metrics", "github_status", "cloudflare_status"}
)
SWEEP_ROWS: Final[tuple[JobRow, ...]] = (
    *(row for row in NO_MODEL_ROWS if row.name not in SWEEP_EXCLUDED_ROWS),
    *INTAKE_ROWS,
    *MODEL_ROWS,
)

# Priority order of non-urgent rows skipped near the shared request cap (metrics first).
_LOW_PRIORITY_ROWS: Final[frozenset[str]] = frozenset(
    {
        "metrics",
        "github_status",
        "cloudflare_status",
        "onboard",
        "redeliver",
        "inherit",
        "release_comments",
    }
)


@dataclass(frozen=True)
class SweepResult:
    """Outcome of one repository sweep attempt."""

    repo: str
    skipped_locked: bool = False
    ran: tuple[str, ...] = ()
    skipped_budget: tuple[str, ...] = ()


@dataclass(frozen=True)
class SweepSubmitResult:
    """Outcome of a stateless router wake-hint create of a `roadmap-sweep` Workflow."""

    created: str | None = None
    existed: str | None = None


@dataclass(frozen=True)
class MetricsSweepResult:
    """Outcome of one-shot metrics execution across all configured repositories."""

    repos: tuple[str, ...] = field(default_factory=tuple)
    github_ok: bool = False
    cloudflare_ok: bool = False


def sweep_lock_key(repo: str | RepoRef) -> str:
    """Return `roadmap:v1:lock:sweep:<owner>/<name>` built via `RepoRef.valkey_key`."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    return ref.valkey_key(SWEEP_LOCK_KIND)


def round_interval_minutes(minutes: int) -> int:
    """Round an interval in minutes up to the next 5-minute tick (minimum 5)."""
    if minutes <= SWEEP_TICK_MINUTES:
        return SWEEP_TICK_MINUTES
    return math.ceil(minutes / SWEEP_TICK_MINUTES) * SWEEP_TICK_MINUTES


def repo_tick_due(now_minute: int, interval_minutes: int, *, repo_index: int) -> bool:
    """Return whether `now_minute` matches `interval_minutes` offset by `repo_index % 5`."""
    rounded = round_interval_minutes(interval_minutes)
    offset = repo_index % SWEEP_TICK_MINUTES
    return ((now_minute - offset) % rounded) == 0


def sweep_clone_path(base_dir: Path, repo: str | RepoRef) -> Path:
    """Return `<base_dir>/roadmap/repos/<owner>/<name>/clone` using casefolded `RepoRef`."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    owner, name = ref.path_parts
    return base_dir / "roadmap" / "repos" / owner / name / "clone"


def should_skip_near_cap(
    row_name: str,
    *,
    remaining_ratio: float | None,
    threshold: float = SWEEP_NEAR_CAP_RATIO,
) -> bool:
    """True when `row_name` is non-urgent and the shared request window is near its cap."""
    if remaining_ratio is None or remaining_ratio >= threshold:
        return False
    return row_name in _LOW_PRIORITY_ROWS


@contextmanager
def acquire_sweep_lock(
    repo: str | RepoRef,
    *,
    client: ValkeyClient | None = None,
    timeout: int = SWEEP_LOCK_TIMEOUT_SECONDS,
    renew_interval: float = SWEEP_LOCK_RENEW_INTERVAL_SECONDS,
) -> Iterator[bool]:
    """Acquire the non-blocking Valkey lock for `repo`, failing closed on Valkey errors.

    Yields `True` when this sweep owns the lock, or `False` when another sweep already holds it.
    """
    active_client = _resolve_state_client(client)
    if active_client is None:
        yield True
        return

    key = sweep_lock_key(repo)
    lock = active_client.lock(key, timeout=timeout, thread_local=False)
    with _fails_closed(f"the sweep lock {key}"):
        acquired = bool(lock.acquire(blocking=False))
    if not acquired:
        yield False
        return

    stop_event = threading.Event()
    renewer = threading.Thread(
        target=run_renewal_loop,
        args=(lock, stop_event),
        kwargs={"interval": renew_interval, "timeout": timeout},
        name=f"sweep-lock-renew-{RepoRef(repo).repo_label if isinstance(repo, str) else repo.repo_label}",
        daemon=True,
    )
    renewer.start()
    try:
        yield True
    finally:
        stop_event.set()
        renewer.join(timeout=_RENEW_JOIN_TIMEOUT_SECONDS)
        _release_quietly(lock, key)


def run_sweep_for_repo(
    repo: str,
    *,
    client: ValkeyClient | None = None,
    due_names: Sequence[str] | None = None,
    remaining_ratio: float | None = None,
    orphan_check: Callable[[], object] | None = None,
    step_runner: Callable[[str], object] | None = None,
    reread_item: Callable[[str], object] | None = None,
) -> SweepResult:
    """Execute one locked reconcile sweep pass for `repo` in pipeline order."""
    with acquire_sweep_lock(repo, client=client) as acquired:
        if not acquired:
            logger.info("Sweep skipped for %s: lock already held", repo)
            return SweepResult(repo=repo, skipped_locked=True)

        if orphan_check is not None:
            orphan_check()

        names = tuple(due_names) if due_names is not None else tuple(row.name for row in SWEEP_ROWS)
        ran: list[str] = []
        skipped_budget: list[str] = []
        for name in names:
            if should_skip_near_cap(name, remaining_ratio=remaining_ratio):
                skipped_budget.append(name)
                continue
            if step_runner is not None:
                step_runner(name)
            if reread_item is not None:
                reread_item(name)
            ran.append(name)
        GLOBAL_METRICS.set_gauge(
            CONST_ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP,
            datetime.now(UTC).timestamp(),
            labels={"repo": RepoRef(repo).key},
        )
        return SweepResult(
            repo=repo,
            skipped_locked=False,
            ran=tuple(ran),
            skipped_budget=tuple(skipped_budget),
        )


def submit_sweep_workflow(
    repo: str,
    *,
    now: datetime | None = None,
    jobs: ClusterJobs | None = None,
) -> SweepSubmitResult:
    """Create one stateless `roadmap-sweep` Workflow for `repo` and the current 5-minute tick.

    Ignores HTTP 409 so duplicate events in the same tick coalesce without writing any due mark
    or sweep mark (#4574, ADR 0049).
    """
    ref = RepoRef(repo)
    name = sweep_job_name(ref, now or datetime.now(UTC))
    api = jobs or ClusterJobs()
    try:
        api.create_workflow(sweep_workflow(ref, name))
    except ClusterJobExistsError:
        return SweepSubmitResult(existed=name)
    return SweepSubmitResult(created=name)


def run_metrics_sweep(
    repos: Sequence[str],
    *,
    fetch_github: Callable[[], str] | None = None,
    fetch_cloudflare: Callable[[], str] | None = None,
    emit_status: Callable[[str, str, str], object] | None = None,
    run_repo_metrics: Callable[[str], object] | None = None,
) -> MetricsSweepResult:
    """Read each status page once across `repos`, record it, and run metrics for each repo."""
    gh_status = fetch_github() if fetch_github is not None else None
    cf_status = fetch_cloudflare() if fetch_cloudflare is not None else None
    for repo in repos:
        if gh_status is not None and emit_status is not None:
            emit_status(gh_status, "github", repo)
        if cf_status is not None and emit_status is not None:
            emit_status(cf_status, "cloudflare", repo)
        if run_repo_metrics is not None:
            run_repo_metrics(repo)
    return MetricsSweepResult(
        repos=tuple(repos),
        github_ok=gh_status is not None,
        cloudflare_ok=cf_status is not None,
    )


__all__ = [
    "SWEEP_EXCLUDED_ROWS",
    "SWEEP_LOCK_KIND",
    "SWEEP_NEAR_CAP_RATIO",
    "SWEEP_ROWS",
    "SWEEP_TICK_MINUTES",
    "MetricsSweepResult",
    "SweepResult",
    "SweepSubmitResult",
    "acquire_sweep_lock",
    "repo_tick_due",
    "round_interval_minutes",
    "run_metrics_sweep",
    "run_sweep_for_repo",
    "should_skip_near_cap",
    "submit_sweep_workflow",
    "sweep_clone_path",
    "sweep_lock_key",
]
