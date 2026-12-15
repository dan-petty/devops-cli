"""Roadmap job evaluation, scheduling, checkout management, and execution.

The due table runs the rows that call no model, metrics, implement, watch, stage, open,
release_comments, onboard, incident, github_status and cloudflare_status,
before the rows that call it, intake, retitle, refine and alternatives, so a burst of candidates
never holds back the metrics (#1360), and a slow model never holds back the implement, watch or
stage row (#2757, #2865, #4559, #5024). The row watch monitors open plan and delivery pull
requests, batches status queries via GraphQL, and routes lifecycle steps. The row
stage submits one stage Job for each Ready item (`stage_submit.py`): the Job plans the item. The row
release_comments comments the version, and the time it runs, on the issues of a release (#2917).
The row open runs the open step in the mode of `roadmap.open.mode` for each pushed delivery branch
that has no pull request (`open_row.py`, #5974).
The row `incident` evaluates the required-check, revert-commit and SLO-budget triggers of its
repository. CronJob `roadmap-incident` evaluates the Alertmanager alerts of the cluster outside the
rounds, so an outage of `valkey-roadmap` or of the Service cannot stop them (#9469, ADR 0069).
`devops roadmap run` runs the whole table in one round. The Service runs each row in a lane of its
own (`service_lanes`, #5553): a lane is one worker with its trigger queue for each repository, its
own clone `lanes/<lane>` and its own listing snapshot, so a round of one lane never waits for a
round of another (#1532). The setting `service.lanes` puts rows into a shared lane, whose rows run
in the order of the table. The lanes read and write the repository's one `schedule.json`. The
Service's ledger of failed rounds is kept beside the repositories' schedules
(`service_state_dir`), so a restart keeps it (#2474).
Each row is due by its interval, by a hint in the batch (a webhook key, or an internal key), or by
its due rule, which judges the changes made since the row last succeeded: intake's is an issue
reopened, or a fresh candidate its last round left (`IntakeRecord`, kept beside `schedule.json`).
A round's intake decides at most `DEFAULT_ROADMAP_INTAKE_LIMIT` candidates. Refine is due every 7
minutes by default, on a first run, in a round where intake placed a P0 or a P1 item (#1515,
#9817), and by the internal key that the lane of `alternatives` sends after it wrote the check of
a P0 or a P1 item. The round of the first rule is one round of one lane: the sweep, or a lane that
holds intake and refine. With the check on, that round waits for the check of the item
with no model call (#9646). Stage is due every 37 minutes by default
and on a first run; no due mark is written between rows (#4565, ADR 0049).
The rows intake, stage, refine and alternatives read their interval at each round from
`roadmap.<row>.interval_minutes`, and use `roadmap.<row>.backlog_interval_minutes` while the queue
that their last round counted holds `roadmap.<row>.backlog_threshold` or more items (#5470). Each
runner counts its queue from the listing that its round reads, and the round keeps it in
`queues.json` beside `schedule.json`.
Retitle runs as a non-model sweep row with no model and no pod: it checks open items against title
length, type, and required issue-form rules and records `retitle.fault` (#5507).
The alternatives row is due every 239 minutes by default, or every
`roadmap.alternatives.backlog_interval_minutes` while an item has no check, and on a first run.
It checks at most `roadmap.alternatives.first_pass_limit` items while an item has no check, the
highest priority first and with no recheck, else `roadmap.alternatives.limit` items after (#2652,
#9817). A scoped intake that places a P0 or a P1 item makes the row due 10 minutes later through
an internal key: that round is the fast lane, at most 4 unchecked P0 or P1 items whose Priority
settled. Every clone tracks origin's default branch.

A subscribed webhook event runs the update scoped to it at once (`run_scoped_update`, ADR 0017):
`issues` opened, edited or reopened runs intake of that one issue on the lane of `intake`. A scoped
update writes no job's last success, so the poll still judges every change since then; it
records the issue it decided in `IntakeRecord`, so the poll does not decide it again. A trusted
comment of a person runs the row that its text wakes, scoped to its issue: the `implement` row for
the retry command, whose own rule clears the stop, and the `refine` row for any other reply
(#4415).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import shlex
import shutil
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import cache, partial
from itertools import islice
from operator import attrgetter
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from pydantic import TypeAdapter
from pydantic import ValidationError as MalformedRecordError

from devops_cli.config.constants import (
    CONST_GIT_CLI,
    CONST_GITHUB_CLONE_URL,
    CONST_GITHUB_REQUEST_ROW_IDLE_CHECK,
    CONST_ROADMAP_ALTERNATIVES_BATCH_KEYS,
    CONST_ROADMAP_CLEANUP_BATCH_KEYS,
    CONST_ROADMAP_INHERIT_BATCH_KEYS,
    CONST_ROADMAP_INTAKE_BATCH_KEYS,
    CONST_ROADMAP_INTAKE_RECORD_FILENAME,
    CONST_ROADMAP_REDELIVER_LEDGER_FILENAME,
    CONST_ROADMAP_REFINE_BATCH_KEYS,
    CONST_ROADMAP_RETITLE_BATCH_KEYS,
    CONST_ROADMAP_ROW_QUEUES_FILENAME,
    CONST_ROADMAP_RUN_CLONE_DIRNAME,
    CONST_ROADMAP_RUN_LANES_DIRNAME,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
    CONST_ROADMAP_RUN_RETIRED_CLONE_DIRNAMES,
    CONST_ROADMAP_RUN_STATE_FILENAME,
    CONST_ROADMAP_STAGE_BATCH_KEYS,
    CONST_ROADMAP_URGENT_CHECKED_KEY,
    CONST_ROADMAP_URGENT_PLACED_KEY,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
    CONST_SERVICE_CAUSE_UNKNOWN,
    CONST_SERVICE_FAILURES_FILENAME,
    CONST_SERVICE_JOB_RESULT_SUCCESS,
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_SOURCE_POLL,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_REST_PER_PAGE,
    DEFAULT_ROADMAP_CLEANUP_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_INHERIT_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_INTAKE_LIMIT,
    DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_RECOVER_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_RELEASE_COMMENTS_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES,
    DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import RowCadenceConfig, load_settings
from devops_cli.core import clock
from devops_cli.core.paths import (
    is_forbidden_system_path,
    safe_resolve_subpath,
    validate_no_path_traversal,
)
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import (
    ConfigurationError,
    DevOpsCLIError,
    GitOperationError,
    RoadmapRefineError,
    RoadmapRunError,
    SecurityError,
    ServiceStoppingError,
    ended_by_stop,
)
from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.github.request_scope import request_scope
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.models.webhooks import WebhookRelease

# `alternatives_submit` imports `alternatives` (and `pydantic_ai`): import at module level (#2535).
from devops_cli.roadmap.alternatives_submit import run_alternatives_round
from devops_cli.roadmap.clone_git import default_branch
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of, retry_after
from devops_cli.roadmap.implement.implement import comment_asks_retry
from devops_cli.roadmap.implement.implement_submit import run_implement_round
from devops_cli.roadmap.inbox import emit_inbox_counts, read_inbox
from devops_cli.roadmap.intake.intake import (
    IntakeApplied,
    IntakePlan,
    IntakeRecord,
    apply_intake,
    apply_pending_placements,
    plan_intake,
    raise_for_failed_placements,
    start_candidate_counts,
)
from devops_cli.roadmap.open_row import run_open_round

# `refine` imports pydantic_ai. The Python 3.14 import lock deadlocks when two worker threads
# import it for the first time together, so import it at module level, in the Service's main
# thread, before any worker starts (#2535).
from devops_cli.roadmap.refine.refine import RefineWriter, plan_refine
from devops_cli.roadmap.release_comments import comment_one_release, comment_releases
from devops_cli.roadmap.release_feed import GitHubReleaseFeed, ReleaseInfo
from devops_cli.roadmap.release_roll import cluster_digests, publishes_release_images
from devops_cli.roadmap.service_stop import service_stopping, stop_before

# `stage` imports the model client, which imports pydantic_ai too: import it here for the same
# reason (#2659).
from devops_cli.roadmap.stage.stage import raise_for_failed
from devops_cli.roadmap.stage.stage_submit import run_stage_round
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.step_metrics import ROUND_ROW, observe_step, step_scope
from devops_cli.roadmap.steps.cleanup import run_cleanup
from devops_cli.roadmap.steps.inherit import run_inherit
from devops_cli.roadmap.steps.retitle import run_retitle_step
from devops_cli.roadmap.stores.listing_snapshot import (
    IncrementalListing,
    intake_listing,
    lane_listing,
    lane_snapshot_dirs,
)
from devops_cli.roadmap.stores.store import Change, ChangeKind, GitHubState, Item, RoadmapStore
from devops_cli.roadmap.trust import is_person_comment
from devops_cli.roadmap.watch_row import watch_round
from devops_cli.roadmap.work_span import failed_result, work_span
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.server.service import (
    LaneJob,
    LaneWaker,
    StateRecord,
    TriggerBatch,
    keep_state_record,
    read_state_record,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_ROW_INTERVAL_SECONDS,
    ROADMAP_ROW_QUEUE_ITEMS,
    ROADMAP_ROW_SECONDS,
    emit,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.tracer import trace_span

if TYPE_CHECKING:
    from devops_cli.config.settings import RoadmapConfig, RowIntervalConfig
    from devops_cli.roadmap.intake.intake_model import IntakeModel
    from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

_QUEUES_LOCK = threading.Lock()
"""Held while a row's queue size is written to `queues.json`, which the Service's lanes share."""

_LANES_KEY = "service.lanes"
"""The setting that puts rows into a shared lane of the Service (#5553)."""


def parse_due_tuple(output: str) -> tuple[str, ...]:
    """Extract due job names from 'Due: ...' output."""
    for line in output.splitlines():
        if line.startswith("Due:"):
            content = line[4:].strip()
            if not content or content in ("(none)", "none", "()"):
                return ()
            cleaned = content.strip("()[]")
            parts = [p.strip().strip("'\"") for p in cleaned.split(",") if p.strip().strip("'\"")]
            return tuple(parts)
    return ()


@dataclass(frozen=True)
class JobOutcome:
    """Outcome of running one roadmap job: whether it placed a P0 or a P1 item (intake, #9817),
    whether it set an item Ready (refine), and the project files that the default branch of the
    repository lacks (stage, #4629). A later row of the round reads the outcome, so `missing` is
    the record that can start the onboarding of the repository (#4664). An outcome that set an
    item Ready stamps `stage_due` (#4796). `queue` is the size of the queue of the row, which the
    runner counted from the listing that its round read, or None when it read no listing: the
    round records it for the backlog rule of the row (#5470). `checked_urgent` says that the
    alternatives check wrote the check of a P0 or a P1 item, so refine can take it at once
    (#9817)."""

    placed_urgent: bool = False
    checked_urgent: bool = False
    set_ready: bool = False
    missing: tuple[str, ...] = ()
    queue: int | None = None


@dataclass(frozen=True)
class DueCheck:
    """What a row's due rule judges at a poll or a webhook (#1360): the changes made at or after
    the row's last success (none before its first), the time, that last success, the
    repository's data directory, which holds `schedule.json`, and the read of the number of the
    repository's newest issue, which a rule calls only when it needs the number (#4540)."""

    changes: tuple[Change, ...]
    now: datetime
    last_success: datetime | None
    repo_dir: Path
    newest_issue: Callable[[], int | None] = lambda: None
    repo: str = ""


@dataclass(frozen=True)
class JobRow:
    """One row in the roadmap due table. A row with a `cadence` takes its interval from that
    section of the `roadmap` settings at each round, and not from `interval` (#5470)."""

    name: str
    interval: timedelta | None = None
    cadence: Callable[[RoadmapConfig], RowIntervalConfig] | None = None
    batch_keys: tuple[tuple[str, str, str], ...] = ()
    runner: Callable[..., JobOutcome] = field(default_factory=lambda: lambda **_: JobOutcome())
    needs_clone: bool = False
    first_run_due: bool = False
    due_rule: Callable[[DueCheck], bool] | None = None
    cross_job_predicate: Callable[[Mapping[str, JobOutcome]], bool] | None = None


def _resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    """Resolve data directory path defensively: `data_dir`, else `data.dir` of the loaded
    settings, which its variable or the config file sets (#2447)."""
    if data_dir is None:
        from devops_cli.core.repo import resolve_data_path

        data_dir = resolve_data_path(load_settings().data.dir)
    path = Path(data_dir).resolve()
    try:
        validate_no_path_traversal(path, label="Data directory")
    except SecurityError as exc:
        raise GitOperationError(str(exc)) from exc
    if is_forbidden_system_path(path):
        raise GitOperationError(f"Data directory resolves to forbidden system path: {path}")
    return path


def _record_success(
    repo: str,
    schedule_path: Path,
    job: str,
    at: datetime,
    *,
    valkey_client: ValkeyClient | None = None,
) -> None:
    """Record `at` as `job`'s last success in `roadmap:v1:sched:<repo>` (or local `schedule.json`
    fallback, #4565)."""
    from devops_cli.roadmap.state_stores import ScheduleStore

    ScheduleStore(client=valkey_client).record_success(repo, job, at, schedule_path)


_Queues = TypeAdapter(dict[str, int])


def _read_queues(record: Path) -> dict[str, int]:
    """The queue that the last round of each row counted, from `queues.json` (#5470). A missing
    file reads as empty: each row runs at its interval. A file that exists and can't be read
    raises, naming it and the remedy, as the schedule does (#4042)."""
    if not record.is_file():
        return {}
    try:
        return _Queues.validate_json(record.read_text(encoding="utf-8"), strict=True)
    except (OSError, MalformedRecordError) as exc:
        reason = str(exc).splitlines()[0][:200]
        raise RoadmapRunError(
            MESSAGES.roadmap.run_queues_unreadable.format(path=record, reason=reason),
            details={"path": str(record)},
        ) from exc


def _record_queue(record: Path, row: str, queue: int) -> None:
    """Record `queue` as the queue of `row` in `queues.json`, and keep the queue of each other row
    as the file holds it now: the lanes of the Service write the same file."""
    from devops_cli.output.file_writer import write_json_file

    with _QUEUES_LOCK:
        queues = _read_queues(record)
        queues[row] = queue
        write_json_file(record, queues, indent=2, atomic=True)


@dataclass(frozen=True)
class _Cadences:
    """The cadence of each row of a round that has one (#5470): its section of the `roadmap`
    settings, read at the start of the round, so a change of the settings needs no restart, and
    the queue that the last round of each row recorded in `record`."""

    record: Path
    sections: Mapping[str, RowIntervalConfig] = field(default_factory=dict)
    queues: Mapping[str, int] = field(default_factory=dict)

    @classmethod
    def read(cls, rows: Sequence[JobRow], repo_dir: Path) -> _Cadences:
        """The cadences of `rows`. A table with no row that has a cadence, such as the lane of
        `watch`, reads no settings and no record."""
        record = repo_dir / CONST_ROADMAP_ROW_QUEUES_FILENAME
        cadenced = [(row.name, row.cadence) for row in rows if row.cadence is not None]
        if not cadenced:
            return cls(record)
        roadmap = load_settings().roadmap
        sections = {name: cadence(roadmap) for name, cadence in cadenced if cadence is not None}
        return cls(record, sections, _read_queues(record))

    def interval(self, row: JobRow) -> timedelta | None:
        """The interval of `row` in this round: the minutes of its section for its last recorded
        queue, or its fixed `interval` when it has no cadence."""
        section = self.sections.get(row.name)
        if section is None:
            return row.interval
        return timedelta(minutes=section.minutes_for(self.queues.get(row.name)))

    def keep(self, repo: str, row: str, queue: int | None) -> None:
        """Record the queue that a successful round of `row` counted, log it with the interval
        that the next round uses, and send both gauges. A row with no cadence, and an outcome
        with no queue, keep the last record and send nothing."""
        section = self.sections.get(row)
        if section is None or queue is None:
            return
        _record_queue(self.record, row, queue)
        minutes = section.minutes_for(queue)
        texts = MESSAGES.roadmap
        line = (
            texts.run_row_queue_backlog.format(
                row=row,
                repo=repo,
                queue=queue,
                threshold=section.backlog_threshold,
                minutes=minutes,
            )
            if isinstance(section, RowCadenceConfig) and section.in_backlog(queue)
            else texts.run_row_queue.format(row=row, repo=repo, queue=queue, minutes=minutes)
        )
        logger.info(line, extra={"repo": repo})
        labels = {"repo": repo, "row": row}
        emit(ROADMAP_ROW_QUEUE_ITEMS, queue, labels)
        emit(ROADMAP_ROW_INTERVAL_SECONDS, minutes * 60, labels)


def _get_session_login() -> str:
    """Account login of the process GitHub identity."""
    from devops_cli.github.session import get_github_session

    return get_github_session().login


def _commit_author() -> tuple[str, str]:
    """The name and email the job clone commits as: the session's login, and the email GitHub
    links to that account, `<id>+<login>@users.noreply.github.com` (a GitHub App's bot too)."""
    from devops_cli.github.session import get_github_session

    session = get_github_session()
    return session.login, session.commit_email


def _current_actor(store: RoadmapStore) -> str | None:
    """The actor whose writes should be dropped from triggers to prevent self-triggering."""
    actor = getattr(store, "actor", None) or getattr(store, "_actor", None)
    if actor:
        return str(actor)
    return _get_session_login()


def _resolve_roadmap_repo_path(
    base_dir: Path,
    repo: str,
    leaf_filename: str,
    *,
    error_cls: type[GitOperationError] = GitOperationError,
) -> Path:
    """Safely validate repository format and resolve path under <base_dir>/roadmap/<owner>/<name>/<leaf>."""
    parts = repo.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise error_cls(f"Invalid repository format (expected 'owner/name'): {repo}")
    owner, name = parts
    if owner.startswith(("/", "\\", ".")) or name.startswith(("/", "\\", ".")):
        raise error_cls(f"Invalid repository slug components: '{repo}'")
    root = (base_dir / "roadmap").resolve()
    target = safe_resolve_subpath(root, Path(owner) / name / leaf_filename, error_cls=error_cls)
    if is_forbidden_system_path(target):
        raise error_cls(f"Target path resolves to forbidden system path: {target}")
    return target


_CONFIGURED_CLONES: set[Path] = set()


def _git_subcommand_name(cmd: Sequence[str]) -> str:
    """First non-flag git subcommand word from `cmd` for `GitOperationError.operation`."""
    skip_next = False
    for arg in cmd[1:]:
        if skip_next:
            skip_next = False
            continue
        if arg in ("-c", "-C"):
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        return arg
    return cmd[1] if len(cmd) > 1 else "git"


def _default_branch(clone_dir: Path) -> str:
    """Fetch origin with pruning and `remote.origin.followRemoteHEAD=always`, then return origin's
    default branch from `refs/remotes/origin/HEAD` (#1366, #9217). Any git failure raises
    `subprocess.CalledProcessError`."""
    run_subprocess(
        [
            CONST_GIT_CLI,
            "-c",
            "remote.origin.followRemoteHEAD=always",
            "fetch",
            "--prune",
            "origin",
        ],
        cwd=clone_dir,
        check=True,
        quiet=True,
    )
    return (
        run_subprocess(
            [CONST_GIT_CLI, "symbolic-ref", "refs/remotes/origin/HEAD"],
            cwd=clone_dir,
            check=True,
            quiet=True,
        )
        .stdout.strip()
        .removeprefix("refs/remotes/origin/")
    )


def ensure_checkout(
    repo: str,
    data_dir: Path,
    remote_url: str | None = None,
    dirname: str = CONST_ROADMAP_RUN_CLONE_DIRNAME,
    *,
    blobless: bool = False,
) -> Path:
    """Clone the repository to <data dir>/roadmap/<owner>/<name>/<dirname>, update it, return its
    path. `clone` is the clone of `devops roadmap run`, `model-clone` the one of the commands of
    the model rows, and `lanes/<lane>` the one of each lane of the Service, so the update of one
    never touches the checkout of another (#1532, #5553). With `blobless`, a new clone
    takes no blob of the history (`--filter=blob:none`, ADR 0049): the checkout of the
    default branch fetches the blobs of its commit in one batch, and git fetches an older blob when
    a command reads it. A stage Job reads only the staged commit, so its clone is blobless (#5483).

    The clone rows (`needs_clone`) rely on this contract:

    - Origin is fetched with `--prune` and `-c remote.origin.followRemoteHEAD=always`, so the
      remote-tracking branches and `refs/remotes/origin/HEAD` match origin without an extra round
      trip (#9217). Tags follow git's defaults: the clone takes every tag, a later fetch takes each
      tag on a commit the clone then has, and the prune removes none.
    - HEAD is a named local branch, never detached, moved to origin's tip of its default branch
      (read with `symbolic-ref refs/remotes/origin/HEAD` and checked out with `checkout --force -B`);
      a tracked change a failed job left in the clone is discarded by `checkout --force`. Branches
      and origin's HEAD are read as full ref names, so no tag can shadow them.
    - `user.name` is the session's login, and `user.email` the email GitHub links to that
      account, `<id>+<login>@users.noreply.github.com`, written at clone time and on the first sync
      of each clone in a process.
    - A git command that exits non-zero raises `GitOperationError` naming the command and git's
      reason, credentials masked. A timeout or a missing `git` binary propagates as
      `run_subprocess` raises it.
    """
    clone_dir = _resolve_roadmap_repo_path(data_dir, repo, dirname, error_cls=GitOperationError)
    clone_dir.parent.mkdir(parents=True, exist_ok=True)
    url = remote_url or CONST_GITHUB_CLONE_URL.format(repo=repo)
    resolved_clone = clone_dir.resolve()
    try:
        is_new = not (clone_dir / ".git").exists()
        if is_new:
            filters = ["--filter=blob:none"] if blobless else []
            run_subprocess(
                [CONST_GIT_CLI, "clone", *filters, url, str(clone_dir)], check=True, quiet=True
            )
        branch = _default_branch(clone_dir)
        run_subprocess(
            [CONST_GIT_CLI, "checkout", "--force", "-B", branch, f"refs/remotes/origin/{branch}"],
            cwd=clone_dir,
            check=True,
            quiet=True,
        )
        if is_new or resolved_clone not in _CONFIGURED_CLONES:
            name, email = _commit_author()
            for step in (("config", "user.name", name), ("config", "user.email", email)):
                run_subprocess([CONST_GIT_CLI, *step], cwd=clone_dir, check=True, quiet=True)
            _CONFIGURED_CLONES.add(resolved_clone)
    except subprocess.CalledProcessError as exc:
        reason = str(exc.stderr or exc.stdout or "").strip()
        raise GitOperationError(
            mask_secrets(f"{shlex.join(exc.cmd)} failed: {reason}"),
            operation=_git_subcommand_name(exc.cmd),
        ) from exc
    return clone_dir


def ensure_scan_worktree(
    clone_path: Path,
    head: str,
    *,
    pull: int | None = None,
    remote_ref: str | None = None,
) -> Path:
    """Create a detached worktree of `head` beside `clone_path` using relative gitdir paths
    (ADR 0076, #8730).

    The clone stays on its default branch. Using `--relative-paths` ensures the worktree's `.git`
    pointer resolves identically whether claim `roadmap-service-home` is mounted at `/home/devops`
    in the Service or read-only at `/repo` in the scan Job.
    """
    short = head.lower()[:12]
    worktree_dir = clone_path.parent / "scan-worktrees" / short
    ref_to_fetch = remote_ref or (f"refs/pull/{pull}/head" if pull is not None else head)
    try:
        run_subprocess(
            ["git", "-C", str(clone_path), "fetch", "--no-tags", "origin", ref_to_fetch],
            check=True,
            capture_output=True,
            text=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if worktree_dir.exists():
            run_subprocess(
                ["git", "-C", str(clone_path), "worktree", "remove", "--force", str(worktree_dir)],
                check=False,
                capture_output=True,
                text=True,
                timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
            )
            shutil.rmtree(worktree_dir, ignore_errors=True)
        run_subprocess(
            ["git", "-C", str(clone_path), "worktree", "prune"],
            check=False,
            capture_output=True,
            text=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        worktree_dir.parent.mkdir(parents=True, exist_ok=True)
        run_subprocess(
            [
                "git",
                "-C",
                str(clone_path),
                "worktree",
                "add",
                "--detach",
                "--relative-paths",
                str(worktree_dir),
                head,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
    except subprocess.CalledProcessError as exc:
        reason = str(exc.stderr or exc.stdout or "").strip()
        raise GitOperationError(
            mask_secrets(f"{shlex.join(exc.cmd)} failed: {reason}"),
            operation=_git_subcommand_name(exc.cmd),
        ) from exc
    return worktree_dir


def model_clone(repo: str) -> Path:
    """The clone `model-clone` of `repo`, cloned or updated: the clone that the commands of the
    model rows work in when a person gives no `--source` (#2654)."""
    return ensure_checkout(repo, _resolve_data_dir(), dirname=CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME)


def status_clone(repo: str, *, blobless: bool = False) -> Path:
    """The clone `clone` of `repo`, cloned or updated: the clone that `devops roadmap stage`
    works in when a person gives no `--source` (#4559). A stage Job asks for a `blobless` clone
    in its own pod (#5483). The stage row of the Service works in the clone of its lane (#5553)."""
    return ensure_checkout(repo, _resolve_data_dir(), blobless=blobless)


def _intake_due(check: DueCheck) -> bool:
    """Intake is due when an issue reopens, when its last round left a fresh candidate, or when
    the repository has an issue newer than the newest one that an intake round saw. The issue
    events report no opened issue, so the rule reads the newest issue, and only when nothing
    else makes intake due (#4540). A record with no newest issue makes no read. A record that
    can't be read makes intake due, so its run raises, naming the record."""
    from devops_cli.roadmap.state_stores import IntakeRecordStore, _read_local_intake_record

    if any(change.kind is ChangeKind.REOPENED for change in check.changes):
        return True
    record_path = check.repo_dir / CONST_ROADMAP_INTAKE_RECORD_FILENAME
    try:
        record = (
            IntakeRecordStore().read(check.repo, record_path)
            if check.repo
            else _read_local_intake_record(record_path)
        )
    except RoadmapRunError:
        return True
    if record.pending:
        return True
    if record.newest is None:
        return False
    newest = check.newest_issue()
    return newest is not None and newest > record.newest


def _refine_cross_job(outcomes: Mapping[str, JobOutcome]) -> bool:
    """Refinement is due in a round where intake placed a P0 or a P1 item."""
    intake_outcome = outcomes.get("intake")
    return intake_outcome is not None and intake_outcome.placed_urgent


def _outcome_of_failure(exc: Exception) -> JobOutcome:
    """What a failed job still did that the round follows: a refine run that failed for one
    item has set the others Ready, and the round stamps `stage_due` for them (#2659)."""
    if isinstance(exc, RoadmapRefineError):
        return JobOutcome(set_ready=exc.readied_count > 0)
    return JobOutcome()


def _apply_round(
    store: RoadmapStore,
    plan: IntakePlan,
    *,
    record: IntakeRecord,
    record_path: Path,
    repo: str,
    repo_dir: Path,
    now: datetime,
    valkey_client: ValkeyClient | None = None,
) -> JobOutcome:
    """Apply `plan`, keep the failed placements and placed flags in the intake record (#4061,
    #4565), and then fail the round if a placement failed: the record is written first, so a
    failure of another candidate does not lose it (#4042)."""
    from devops_cli.roadmap.state_stores import IntakeRecordStore

    del repo_dir
    start_candidate_counts(repo)
    applied = apply_intake(store, plan, repo=repo) if plan.has_writes else IntakeApplied()
    placed_p0 = applied.placed_urgent > 0
    settled = record.settled(plan, applied, now)
    if settled != record:
        IntakeRecordStore(client=valkey_client).write(repo, settled, record_path)
    raise_for_failed_placements(applied)
    return JobOutcome(placed_urgent=placed_p0)


def _restore_reopened_statuses(store: RoadmapStore, items: Sequence[Item]) -> None:
    """Write Status New through `write_status` for each open Item that has a Priority label, no
    `status/*` label, and no `owner/*` label (#8980)."""
    for item in items:
        if item.state is GitHubState.OPEN and item.status is None and item.owner is None:
            write_status(store, item, StatusFacts(needs_refine=True))


def _run_intake_adapter(
    store: RoadmapStore,
    *,
    repo: str,
    repo_dir: Path,
    now: datetime,
    model: IntakeModel | None = None,
    limit: int = DEFAULT_ROADMAP_INTAKE_LIMIT,
    valkey_client: ValkeyClient | None = None,
    **_: Any,
) -> JobOutcome:
    """Decide at most `limit` of `repo`'s candidates, fresh ones first, and place them (#1360).
    Any decided entry whose `placed` flag is clear is placed from the record before calling the
    model (#4565). The record keeps the newest issue as the round starts, so an issue that opens
    later makes intake due at the next poll (#4540)."""
    from devops_cli.config.constants import CONST_ROADMAP_PREMISE_CAP
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.intake.intake_model import build_intake_model
    from devops_cli.roadmap.state_stores import IntakeRecordStore
    from devops_cli.roadmap.steps.premise import run_premise

    intake_store = IntakeRecordStore(client=valkey_client)
    record_path = repo_dir / CONST_ROADMAP_INTAKE_RECORD_FILENAME
    record = intake_store.read(repo, record_path)
    replayed_numbers = tuple(
        number
        for number, entry in record.waiting.items()
        if not entry.placed and entry.placement is not None
    )
    record, replayed = apply_pending_placements(store, record, repo=repo)
    if replayed.placed > 0 or replayed.failed:
        intake_store.write(repo, record, record_path)
        raise_for_failed_placements(replayed)
    newest = store.newest_issue_number()
    plan = plan_intake(
        store,
        repo=repo,
        model=model or build_intake_model(),
        limit=limit,
        waiting=record.waiting,
        failed=record.failed,
        now=now,
    )
    after = record.after(plan, now, newest=newest, kept_placed=replayed_numbers)
    intake_store.write(repo, after, record_path)
    outcome = _apply_round(
        store,
        plan,
        record=after,
        record_path=record_path,
        repo=repo,
        repo_dir=repo_dir,
        now=now,
        valkey_client=valkey_client,
    )
    if replayed.placed_urgent > 0 and not outcome.placed_urgent:
        outcome = replace(outcome, placed_urgent=True)
    _restore_reopened_statuses(store, plan.reopened)
    premise_mode = load_settings().roadmap.premise.mode
    if premise_mode != "off":
        run_premise(store, repo=repo, mode=premise_mode, limit=CONST_ROADMAP_PREMISE_CAP, now=now)
    return replace(outcome, queue=plan.queue)


@dataclass(frozen=True)
class WebhookDelivery:
    """What a webhook delivery of a subscribed event carries that its scoped update reads: the
    repository, the event, its action, the number of the issue it is about and the numbers of the
    pull requests it names (ADR 0017). A delivery that names no issue number carries None, and one
    that names no pull request carries no number (#4413). A delivery of a comment carries its text
    and the time it was written, and the row that the text wakes reads them (#4415). A delivery of
    a release carries its release, and a release names no issue number (#4416)."""

    repo: str
    event: str
    action: str
    number: int | None = None
    pull_numbers: tuple[int, ...] = ()
    comment: str | None = None
    comment_at: datetime | None = None
    release: WebhookRelease | None = None


def _intake_one(
    store: RoadmapStore,
    delivery: WebhookDelivery,
    *,
    repo_dir: Path,
    now: datetime,
    model: IntakeModel | None = None,
    valkey_client: ValkeyClient | None = None,
    **_: Any,
) -> JobOutcome:
    """Decide and place the one issue `delivery` names, when it is a candidate, with intake's
    own decision code (ADR 0017). The record of what it decided is merged into the intake record
    before any placement, as the intake job writes it; an issue that is no candidate, such as
    an Item a person edited, is decided by no one and writes nothing. A delivery that names no
    issue number decides nothing."""
    from devops_cli.roadmap.intake.intake_model import build_intake_model
    from devops_cli.roadmap.state_stores import IntakeRecordStore

    if delivery.number is None:
        return JobOutcome()
    intake_store = IntakeRecordStore(client=valkey_client)
    record_path = repo_dir / CONST_ROADMAP_INTAKE_RECORD_FILENAME
    record = intake_store.read(delivery.repo, record_path)
    record, replayed = apply_pending_placements(store, record, repo=delivery.repo)
    if replayed.placed > 0 or replayed.failed:
        intake_store.write(delivery.repo, record, record_path)
        raise_for_failed_placements(replayed)
    plan = plan_intake(
        store,
        repo=delivery.repo,
        model=model or build_intake_model(),
        issues=(delivery.number,),
        waiting=record.waiting,
        failed=record.failed,
        now=now,
    )
    merged = record.merged(plan, now)
    if merged != record:
        intake_store.write(delivery.repo, merged, record_path)
    outcome = _apply_round(
        store,
        plan,
        record=merged,
        record_path=record_path,
        repo=delivery.repo,
        repo_dir=repo_dir,
        now=now,
        valkey_client=valkey_client,
    )
    if delivery.action == "reopened":
        _restore_reopened_statuses(store, plan.reopened)
    return outcome


def _watch_one(
    store: RoadmapStore,
    delivery: WebhookDelivery,
    *,
    repo_dir: Path,
    now: datetime,
    model: IntakeModel | None = None,
    **_: Any,
) -> JobOutcome:
    """Run the `watch` row scoped to the pull requests that `delivery` names (#4413). The ledger
    `watch.json` lies beside `schedule.json`, as the round of the row writes it, and a number that
    neither the store nor the ledger holds sends no request. The round writes no job's last
    success, so the poll of the row still judges every change since it."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    watch_round(
        store,
        repo=delivery.repo,
        ledger_path=repo_dir / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        repo_dir=repo_dir,
        now=now,
        pull_numbers=delivery.pull_numbers,
    )
    return JobOutcome()


def _release_one(
    store: RoadmapStore,
    delivery: WebhookDelivery,
    *,
    repo_dir: Path,
    now: datetime,
    **_: Any,
) -> JobOutcome:
    """Comment the version of the release that `delivery` carries on each closed issue of that
    release at once, with the ledger, the marker and the body of the `release_comments` row
    (#4416). The row keeps its round, which posts `Live since` once the images of the release run
    in the cluster and reconciles a delivery that never came. A delivery that carries no release
    comments nothing."""
    from devops_cli.config.constants import CONST_ROADMAP_RELEASE_LEDGER_FILENAME

    release = delivery.release
    if release is None:
        return JobOutcome()
    repo_dir.mkdir(parents=True, exist_ok=True)
    comment_one_release(
        store,
        GitHubReleaseFeed(delivery.repo),
        ReleaseInfo(
            tag=release.tag_name,
            url=release.html_url,
            published_at=release.published_at or now,
            draft=release.draft,
            prerelease=release.prerelease,
            body=release.body or "",
        ),
        ledger_path=repo_dir / CONST_ROADMAP_RELEASE_LEDGER_FILENAME,
        repo=delivery.repo,
        now=now,
    )
    return JobOutcome()


def _scoped_clone(repo: str, data_dir: Path, lane: str) -> Path:
    """The checkout of `lane` that a scoped runner reads, cloned or updated as the round of the lane
    does, so a comment runs on the working tree of its own lane (#5553, #4415)."""
    return ensure_checkout(repo, data_dir, dirname=lane_clone_dirname(lane))


def _refine_one(
    store: RoadmapStore,
    delivery: WebhookDelivery,
    *,
    clone_path: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Run the `refine` row for the one issue that `delivery` names, in the checkout of its lane
    (#4415). A person's reply is what the row reads, so the round narrows to that item and reads no
    other candidate; a delivery that names no issue number refines nothing."""
    if delivery.number is None:
        return JobOutcome()
    return _run_refine_adapter(
        store, repo=delivery.repo, clone_path=clone_path, item_number=delivery.number
    )


def _implement_one(
    store: RoadmapStore,
    delivery: WebhookDelivery,
    *,
    clone_path: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Run the `implement` row in the checkout of its lane, as a comment that a person wrote wakes
    it (#4415). The row keeps its own decisions: the rule `retry` of `clear_stops` clears the stop
    of an `implement: retry` comment, and the round submits the runner Job of an item that the
    comment made takeable."""
    return _run_implement_adapter(store, repo=delivery.repo, clone_path=clone_path)


def scoped_update_of(delivery: WebhookDelivery) -> ScopedUpdate | None:
    """The update that `delivery` runs at once (ADR 0017): the row of its event and action, or, for
    a delivery that carries a comment, the `implement` row when the comment asks for a retry and the
    `refine` row for any other comment (#4415). An event and action with no update keeps its
    delivery a hint that makes a whole round due."""
    if delivery.comment is not None:
        return _SCOPED_IMPLEMENT if comment_asks_retry(delivery.comment) else _SCOPED_REFINE
    return SCOPED_UPDATES.get((delivery.event, delivery.action))


def _job_clone(job: str, clone_path: Path | None) -> Path:
    """The clone `job` reads its repository in. A row that gives it none is a due-table error,
    never a reason to read the working directory instead (#1358)."""
    if clone_path is None:
        raise GitOperationError(
            MESSAGES.roadmap.run_job_needs_clone.format(job=job), operation="checkout"
        )
    return clone_path


def _run_refine_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    item_number: int | None = None,
    **_: Any,
) -> JobOutcome:
    """Run refine job and return JobOutcome; each item is written when it is done, so the stop
    of the Service loses at most the item in progress (#3631). The job fails, once the other
    items are written, when the model call or the write failed for any item. The stop ends the
    run, but the items that failed before it still fail the run (#2753). The outcome holds the
    items that the selection ordered as the queue of the row (#5470). The round acts as the
    account of the run, whose own comment answers no owner question (#3077). With `item_number`,
    the round reads the one item that a person's reply wakes (#4415). Each item runs in a trace of
    its own, linked to the row span (#9266)."""
    source = _job_clone("refine", clone_path)
    from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore

    if isinstance(store, GitHubRoadmapStore):
        store.set_clone_path(source)
    writer = RefineWriter(store, repo)
    try:
        plan = plan_refine(
            store,
            repo=repo,
            source=source,
            writer=writer,
            actor=_current_actor(store),
            item_number=item_number,
            item_traces=True,
        )
        writer.write_waiting(plan)
    except ServiceStoppingError:
        writer.end()
        writer.raise_for_failures()
        raise
    writer.end()
    writer.raise_for_failures()
    return JobOutcome(set_ready=writer.readied_count > 0, queue=plan.queue)


def _run_retitle_adapter(store: RoadmapStore, repo: str = "", **_: Any) -> JobOutcome:
    """Run the deterministic retitle rule sweep step (#5507): checks open items with no model call
    and no pod, recording `retitle.fault` for intake to rewrite."""
    run_retitle_step(store, repo=repo)
    return JobOutcome()


def _run_recover_adapter(
    store: RoadmapStore,
    repo: str = "",
    now: datetime | None = None,
    **_: Any,
) -> JobOutcome:
    """Free stale or ended item check-outs against Kubernetes unit status (#5524)."""
    from devops_cli.roadmap.checkout import recover_checkouts

    if repo:
        recover_checkouts(store, repo=repo, now=now)
    return JobOutcome()


def _run_stage_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Submit one stage Job for each Ready item that the selection takes, up to
    `roadmap.stage.jobs`, and recover the check-out of each stage Job that ended with no check-in
    (`stage_submit.py`). The Service plans no item: the stage Job does, so a rollout of the
    Service stops no plan (#4559). The row fails for a Status that it could not set. The outcome
    names the project files that the default branch lacks, such as `openspec/config.yaml`, for
    onboarding (#4629), and the open items that the filter names as the queue of the row (#5470)."""
    result = run_stage_round(store, repo=repo, source=_job_clone("stage", clone_path))
    logger.info(
        MESSAGES.roadmap.stage_round_log,
        repo,
        ",".join(f"#{found.number}:{found.end}" for found in result.recovered) or "none",
        ",".join(result.created) or "none",
        ",".join(result.existed) or "none",
        ",".join(result.deleted) or "none",
        result.running,
    )
    raise_for_failed(result.status_failed, summary=MESSAGES.roadmap.status_sync_failed)
    return JobOutcome(missing=result.plan.missing, queue=result.plan.queue)


def _run_cleanup_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    dry_run: bool = False,
    **_: Any,
) -> JobOutcome:
    """Delete the orphan, rejected and App-only branches, and judge the closed plan pull requests
    (`steps/cleanup.py`, #5026). The row calls no model. A dry run sends no request. The row fails,
    once the other writes are done, for an item whose write failed."""
    if dry_run:
        return JobOutcome()
    run_cleanup(store, repo=repo, source=_job_clone("cleanup", clone_path))
    return JobOutcome()


def _run_open_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    dry_run: bool = False,
    **_: Any,
) -> JobOutcome:
    """Run the open step for each pushed delivery branch that has no pull request, in the mode of
    `roadmap.open.mode` (#5974): `off` and a dry run send no request, `plan` logs each branch and
    writes nothing, and `on` opens the pull request of each. The row calls no model. Its queue is
    the count of the branches that the round found."""
    mode = load_settings().roadmap.open.mode
    if mode == "off" or dry_run:
        return JobOutcome()
    source = _job_clone("open", clone_path)
    base = default_branch(source, operation="roadmap.open")
    result = run_open_round(store, repo=repo, source=source, mode=mode, base=base)
    return JobOutcome(queue=len(result.candidates))


def _run_implement_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Submit the implement Job of one Staged or Planned item, report the Jobs that ended, and wait
    while a Job of the repository runs. The Service runs no step: the runner Job does (#2667)."""
    source = _job_clone("implement", clone_path)
    result = run_implement_round(store, repo=repo, source=source)
    logger.info(
        "The implement row of %s reported %d Job(s), cleared %d stop(s), waited %s, created %s",
        repo,
        len(result.reported),
        len(result.cleared),
        result.waiting,
        ",".join(result.created) or "none",
    )
    if result.left is not None:
        logger.info(MESSAGES.roadmap.implement_round_left.format(number=result.left))
    if result.created and result.effort:
        logger.info(MESSAGES.roadmap.implement_round_effort.format(effort=result.effort))
        if result.fallback:
            logger.info(MESSAGES.roadmap.implement_round_fallback)
    raise_for_failed(result.status_failed, summary=MESSAGES.roadmap.status_sync_failed)
    return JobOutcome(queue=len(result.created) + int(result.waiting))


def _run_watch_adapter(
    store: RoadmapStore,
    *,
    repo: str,
    repo_dir: Path | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
    data_dir: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Watch open plan and delivery pull requests with single-query GraphQL batching, back off
    failed heads for 30 minutes, and route lifecycle steps (ADR 0049; #5024)."""
    target_dir = repo_dir or (
        data_dir / repo.replace("/", "-")
        if data_dir
        else _resolve_data_dir() / "roadmap" / repo.replace("/", "-")
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    current_time = now or datetime.now(UTC)
    watch_round(
        store,
        repo=repo,
        ledger_path=target_dir / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        repo_dir=target_dir,
        now=current_time,
        dry_run=dry_run,
    )
    return JobOutcome()


def _run_release_comments_adapter(
    store: RoadmapStore,
    *,
    repo: str,
    repo_dir: Path,
    now: datetime,
    **_: Any,
) -> JobOutcome:
    """Comment the version on each closed issue of a recent release, and the time its images run
    in the cluster for the repository that publishes them (#2917, #7062). The row calls no model
    and needs no clone; its ledger `release_comments.json` lies beside `schedule.json`. For the
    repository of `CONST_ROADMAP_RELEASE_IMAGE_PREFIX`, it fails once both comments are posted
    when the cluster or the registry could not be read."""
    from devops_cli.config.constants import CONST_ROADMAP_RELEASE_LEDGER_FILENAME
    from devops_cli.http.egress import EgressLevel
    from devops_cli.http.entry import http_client
    from devops_cli.k8s.cluster_job_api import ClusterJobs

    ledger_path = repo_dir / CONST_ROADMAP_RELEASE_LEDGER_FILENAME
    feed = GitHubReleaseFeed(repo)
    if not publishes_release_images(repo):
        comment_releases(store, feed, ledger_path=ledger_path, now=now, repo=repo)
        return JobOutcome()

    with http_client(EgressLevel.PUBLIC) as client:
        comment_releases(
            store,
            feed,
            ledger_path=ledger_path,
            now=now,
            roll=lambda: cluster_digests(ClusterJobs()),
            client=client,
            repo=repo,
        )
    return JobOutcome()


def _run_alternatives_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    batch: Mapping[tuple[str, str, str], int] | None = None,
    **_: Any,
) -> JobOutcome:
    """Submit one `roadmap-alternatives` Workflow for each selected item without waiting (#4573).

    The Service pod makes no model call and writes no alternatives record, verdict block or
    comment. It keeps the coverage gauges and `brain-sync` over the listing that it read. A round
    with `CONST_ROADMAP_URGENT_PLACED_KEY` in `batch` selects from the fast lane of new P0 and P1
    items (#9817)."""
    result = run_alternatives_round(
        store,
        repo=repo,
        fast=CONST_ROADMAP_URGENT_PLACED_KEY in (batch or {}),
    )
    return JobOutcome(queue=result.plan.queue)


def _run_metrics_adapter(
    store: RoadmapStore,
    repo: str = "",
    clone_path: Path | None = None,
    now: datetime | None = None,
    repo_dir: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Collect the project metrics, walking the version tags of the job's clone of `repo` and
    counting the Items of `store`, into OTLP (#1358). The Items also give the age of the oldest
    Item of each state, which only this row asks for (#2919). The row keeps the `updated_at` and
    the label times of each open Item in `item-label-times.json` of `repo_dir`, the state
    directory that holds its `schedule.json`, so a new pod sends no label-event request for an
    Item whose `updated_at` the file holds, and it reads the label events of at most 20 Items a
    round (#3634). Then read the App webhook deliveries (`GET /app/hook/deliveries` with the App
    JWT) that got no 2xx answer since its last read, into the Service's gauge (#5017, #6012,
    #7038). The repository and its traffic are read once an hour, and the list of deliveries once
    an interval for all repositories, and the list names the repository of a delivery by its id
    (#4118). A failed collection, a failed read of the App deliveries and a missing clone fail the
    row (#4052); the status pages have rows of their own. The inbox of the repository gives one gauge for each counted kind, and a failed
    read of it sends none this round (#2968)."""
    from devops_cli.github.hook_deliveries import report_delivery_failures
    from devops_cli.github.item_label_times import item_label_times_path
    from devops_cli.github.metrics import (
        collect_project_metrics_report,
        emit_project_metrics_telemetry,
    )

    clone = _job_clone("metrics", clone_path)
    at = now or datetime.now(UTC)
    report = collect_project_metrics_report(
        root=clone,
        repo=repo or None,
        store=store,
        item_ages=True,
        label_times_record=item_label_times_path(repo_dir) if repo_dir is not None else None,
        workflow_runs=False,
        milestones=False,
    )
    from devops_cli.github.onboard.service_rows import configured_service_app

    emit_project_metrics_telemetry(report)
    if configured_service_app(load_settings(), owner=report.repo.partition("/")[0]) is not None:
        report_delivery_failures(report.repo, at, report.traffic.repo_id)
    _emit_inbox_gauges(store, report.repo, at)
    return JobOutcome()


def _emit_inbox_gauges(store: RoadmapStore, repo: str, now: datetime) -> None:
    """Send the count of each counted kind of the inbox of `repo` (#2968). A read that fails logs
    a warning and sends no count this round, and the other gauges of the row stay, as a failed
    read of the item ages does (#2919)."""
    settings = load_settings()
    try:
        inbox = read_inbox(
            store,
            repo=repo,
            now=now,
            planned_limit=settings.roadmap.stage.planned_limit,
            draft_days=settings.roadmap.inbox.draft_days,
            wait_days=settings.roadmap.inbox.wait_days,
        )
    except DevOpsCLIError as exc:
        logger.warning(
            "No inbox count is sent for %s this round, because its inbox could not be read: %s",
            repo,
            exc,
        )
        return
    emit_inbox_counts(inbox, repo=repo)


def _run_redeliver_adapter(
    *,
    repo: str,
    repo_dir: Path | None = None,
    now: datetime | None = None,
    data_dir: Path | None = None,
    **_: Any,
) -> JobOutcome:
    """Ask GitHub to redeliver failed App webhook deliveries with no later 2xx (#4560). The
    deliveries are the App's, so only the first repository of `service.repos` asks and keeps the
    ledger, and the row of each other repository sends nothing (#7925)."""
    from devops_cli.github.hook_redelivery import redeliver_failed_deliveries

    repos = load_settings().service.repos
    if repos and repo != repos[0]:
        return JobOutcome()
    target_dir = repo_dir or (
        data_dir / repo.replace("/", "-")
        if data_dir
        else _resolve_data_dir() / "roadmap" / repo.replace("/", "-")
    )
    redeliver_failed_deliveries(
        ledger_path=target_dir / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME,
        now=now or datetime.now(UTC),
    )
    return JobOutcome()


def _run_github_status_adapter(**_: Any) -> JobOutcome:
    """Read the GitHub status page and send its gauge into OTLP (#4052). The row needs no clone.
    A read that fails raises `ServiceStatusError`, so this row fails and no other row does."""
    from devops_cli.telemetry.service_status import (
        emit_service_status_telemetry,
        fetch_github_status,
    )

    emit_service_status_telemetry(fetch_github_status(), "github")
    return JobOutcome()


def _run_cloudflare_status_adapter(**_: Any) -> JobOutcome:
    """Read the Cloudflare status page and send its gauge into OTLP (#4052). The row needs no
    clone. A read that fails raises `ServiceStatusError`, so this row fails and no other row
    does."""
    from devops_cli.telemetry.service_status import (
        emit_service_status_telemetry,
        fetch_cloudflare_status,
    )

    emit_service_status_telemetry(fetch_cloudflare_status(), "cloudflare")
    return JobOutcome()


def _run_incident_adapter(
    *,
    repo: str = "",
    clone_path: Path | None = None,
    now: datetime | None = None,
    **_: Any,
) -> JobOutcome:
    """Run the repository triggers of the Service incident row in `roadmap.incident.mode` (`plan` by
    default, #5477) and feed 28-day SLO budget states read from `clone_path` (#7805). The step
    `devops roadmap step incident` of CronJob `roadmap-incident` evaluates the Alertmanager
    triggers outside the rounds, so the row reads no Alertmanager state (#9192, #9469)."""
    from devops_cli.roadmap.error_budget import ERROR_BUDGET_READ_ERRORS, read_slo_budgets
    from devops_cli.roadmap.incident import run_incident_job

    settings = load_settings()
    if not repo:
        return JobOutcome()
    budget_states: list[dict[str, Any]] = []
    if clone_path is not None:
        try:
            budget_states = [
                state.to_incident_dict()
                for state in read_slo_budgets(
                    clone_path,
                    repo=repo,
                    prometheus_url=settings.prometheus.url,
                    now=now,
                )
            ]
        except ERROR_BUDGET_READ_ERRORS as exc:
            logger.warning("Skipping SLO budget read for %s incident row: %s", repo, exc)
    run_incident_job(
        repo,
        config=settings.roadmap.incident,
        now=now,
        slo_budget_states=budget_states,
        include_global_triggers=False,
        include_slo_triggers=True,
    )
    return JobOutcome()


def _run_inherit_adapter(
    store: RoadmapStore,
    repo: str = "",
    now: datetime | None = None,
    dry_run: bool = False,
    **_: Any,
) -> JobOutcome:
    """Propagate inherited priority labels to open blockers (`steps/inherit.py`, #5510)."""
    if dry_run:
        return JobOutcome()
    result = run_inherit(store, repo=repo, now=now)
    if result.status == "stopped":
        raise RoadmapRunError(result.error or "Cycle detected in open blocked-by links")
    return JobOutcome()


def _run_onboard_adapter(
    store: RoadmapStore,
    repo: str = "",
    **_: Any,
) -> JobOutcome:
    """Check onboarding dependencies for a managed repository, write missing labels and a draft
    template PR without polling checks, and maintain one onboarding issue (#4664)."""
    from devops_cli.github.onboard.service_onboard import run_onboard_for_repo
    from devops_cli.github.session import get_github_session

    settings = load_settings()
    if not repo or repo not in settings.service.repos:
        return JobOutcome()
    run_onboard_for_repo(repo, session=get_github_session(), settings=settings)
    return JobOutcome()


NO_MODEL_ROWS: tuple[JobRow, ...] = (
    JobRow(
        name="recover",
        interval=timedelta(minutes=DEFAULT_ROADMAP_RECOVER_INTERVAL_MINUTES),
        runner=_run_recover_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="metrics",
        cadence=attrgetter("metrics"),
        runner=_run_metrics_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="implement",
        cadence=attrgetter("implement"),
        batch_keys=CONST_ROADMAP_STAGE_BATCH_KEYS,
        runner=_run_implement_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="watch",
        interval=timedelta(minutes=DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES),
        runner=_run_watch_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="retitle",
        interval=timedelta(minutes=DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES),
        batch_keys=CONST_ROADMAP_RETITLE_BATCH_KEYS,
        runner=_run_retitle_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="stage",
        cadence=attrgetter("stage"),
        batch_keys=CONST_ROADMAP_STAGE_BATCH_KEYS,
        runner=_run_stage_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="cleanup",
        interval=timedelta(minutes=DEFAULT_ROADMAP_CLEANUP_INTERVAL_MINUTES),
        batch_keys=CONST_ROADMAP_CLEANUP_BATCH_KEYS,
        runner=_run_cleanup_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="open",
        cadence=attrgetter("open"),
        runner=_run_open_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="release_comments",
        interval=timedelta(minutes=DEFAULT_ROADMAP_RELEASE_COMMENTS_INTERVAL_MINUTES),
        runner=_run_release_comments_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="redeliver",
        interval=timedelta(minutes=DEFAULT_ROADMAP_REDELIVER_INTERVAL_MINUTES),
        runner=_run_redeliver_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="onboard",
        interval=timedelta(minutes=DEFAULT_ROADMAP_ONBOARD_INTERVAL_MINUTES),
        runner=_run_onboard_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="incident",
        cadence=attrgetter("incident"),
        runner=_run_incident_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
    JobRow(
        name="inherit",
        interval=timedelta(minutes=DEFAULT_ROADMAP_INHERIT_INTERVAL_MINUTES),
        batch_keys=CONST_ROADMAP_INHERIT_BATCH_KEYS,
        runner=_run_inherit_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="github_status",
        interval=timedelta(minutes=DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES),
        runner=_run_github_status_adapter,
        first_run_due=True,
    ),
    JobRow(
        name="cloudflare_status",
        interval=timedelta(minutes=DEFAULT_ROADMAP_STATUS_PAGE_INTERVAL_MINUTES),
        runner=_run_cloudflare_status_adapter,
        first_run_due=True,
    ),
)
"""The rows that call no model: the one that refreshes the metrics, the one that submits the
implement Job, which only talks to the Kubernetes API and GitHub, the one that checks plan drift,
the one that watches open roadmap pull requests with single-query GraphQL batching and routes lifecycle steps (#5024),
the one that submits the stage Jobs, which talks to the Kubernetes API and GitHub and reads the clone (#4559),
the one that deletes the orphan, rejected and App-only branches (#5026),
the one that opens the pull request of a pushed delivery branch that has none (#5974),
the one that comments a release on its issues, which talks to GitHub, the registry and the Kubernetes API,
the one that evaluates the required-check, revert-commit and SLO-budget triggers of a repository and
reads no Alertmanager state (#9192, #9469),
and the two that read the GitHub and the Cloudflare status page, one row each, so a failed read fails its own row (#4052).
The model runs in the Job, so a slow model row never delays these rows (#2757, #2865).
`watch` follows `implement`, `stage` follows `watch`, `cleanup` follows `stage`, and `open` follows `cleanup`. `release_comments` and the two status reads come last."""

INTAKE_ROWS: tuple[JobRow, ...] = (
    JobRow(
        name="intake",
        cadence=attrgetter("intake"),
        batch_keys=CONST_ROADMAP_INTAKE_BATCH_KEYS,
        runner=_run_intake_adapter,
        first_run_due=True,
        due_rule=_intake_due,
    ),
)
"""The row that runs intake, in a lane of its own in the Service (#1534, #5553)."""

MODEL_ROWS: tuple[JobRow, ...] = (
    JobRow(
        name="refine",
        cadence=attrgetter("refine"),
        batch_keys=CONST_ROADMAP_REFINE_BATCH_KEYS,
        runner=_run_refine_adapter,
        needs_clone=True,
        first_run_due=True,
        cross_job_predicate=_refine_cross_job,
    ),
    JobRow(
        name="alternatives",
        cadence=attrgetter("alternatives"),
        batch_keys=CONST_ROADMAP_ALTERNATIVES_BATCH_KEYS,
        runner=_run_alternatives_adapter,
        needs_clone=True,
        first_run_due=True,
    ),
)
"""The rows in `MODEL_ROWS`: refine and alternatives (#2652; alternatives submits per-item
Workflows since #4573). A stage Job plans in a pod of its own, so stage holds no place in
`MODEL_ROWS` (#4559). The split row runs only as CronWorkflow `roadmap-split`, which starts in
`plan` mode, so it holds no place either (#8884)."""

DEFAULT_DUE_TABLE: tuple[JobRow, ...] = (*NO_MODEL_ROWS, *INTAKE_ROWS, *MODEL_ROWS)
"""Every row, the rows that call no model first: what `devops roadmap run` runs in one round. In
the Service, each row runs in a lane of its own by default (`service_lanes`, #5553)."""


def service_lanes(
    groups: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, tuple[JobRow, ...]]:
    """The lanes of the Service and the rows of each, in the order of `DEFAULT_DUE_TABLE` (#5553).
    Each row is a lane of its own, named after the row, unless a lane of `groups`, the setting
    `service.lanes`, names it. A lane of `groups` takes the place of its first row in the table,
    and its rows run in the order of the table. An unknown row, and a lane name that is the name
    of a row that the lane does not hold, raise `ConfigurationError`."""
    groups = groups or {}
    names = [row.name for row in DEFAULT_DUE_TABLE]
    owner: dict[str, str] = {}
    for group, members in groups.items():
        for member in members:
            if member not in names:
                raise ConfigurationError(
                    ERRORS.config.service_lane_row_unknown.format(
                        row=member, lane=group, rows=", ".join(names)
                    ),
                    key=_LANES_KEY,
                )
            owner[member] = group
        if group in names and owner.get(group) != group:
            raise ConfigurationError(
                ERRORS.config.service_lane_name_of_row.format(lane=group), key=_LANES_KEY
            )
    lanes: dict[str, tuple[JobRow, ...]] = {}
    for row in DEFAULT_DUE_TABLE:
        lane = owner.get(row.name, row.name)
        lanes[lane] = (*lanes.get(lane, ()), row)
    return lanes


@dataclass(frozen=True)
class LaneSpec:
    """One lane of the Service: its name, the rows of its lane in the order of the due table, and
    the clone directory that its worker uses (#3885). `service_jobs` builds the job of a lane from
    its spec, and the Service app keeps the specs on its state, so the job and the metadata of a
    lane cannot drift."""

    name: str
    table: tuple[JobRow, ...]
    clone_dirname: str


def lane_specs(groups: Mapping[str, Sequence[str]] | None = None) -> dict[str, LaneSpec]:
    """The `LaneSpec` of each lane of `service_lanes(groups)`, in the same order."""
    return {
        lane: LaneSpec(name=lane, table=rows, clone_dirname=lane_clone_dirname(lane))
        for lane, rows in service_lanes(groups).items()
    }


def lane_of_row(row: str, groups: Mapping[str, Sequence[str]] | None = None) -> str:
    """The name of the lane that runs `row`: the lane of `groups` that names it, else the row's
    own lane, which has its name (#5553)."""
    return next((lane for lane, rows in (groups or {}).items() if row in rows), row)


def lane_clone_dirname(lane: str) -> str:
    """The clone of the Service lane `lane` in the repository directory, `lanes/<lane>`, so no two
    lanes share a working tree (#5553)."""
    return f"{CONST_ROADMAP_RUN_LANES_DIRNAME}/{lane}"


@dataclass(frozen=True)
class ScopedUpdate:
    """The update that one subscribed event runs at once, scoped to its delivery: the job whose
    decision code it narrows, and its runner (ADR 0017). It runs on the lane of its job
    (`lane_of_row`), and `needs_clone` says that its runner reads the checkout of that lane, which
    `run_scoped_update` makes (#4415)."""

    job: str
    runner: Callable[..., JobOutcome]
    needs_clone: bool = False


_SCOPED_INTAKE = ScopedUpdate(job="intake", runner=_intake_one)

# The rows that a trusted comment wakes (#4415): the `implement` row for a retry command, whose own
# rule clears the stop, and the `refine` row for any other comment, which reads the reply. Both read
# the checkout of their lane.
_SCOPED_REFINE = ScopedUpdate(job="refine", runner=_refine_one, needs_clone=True)

_SCOPED_IMPLEMENT = ScopedUpdate(job="implement", runner=_implement_one, needs_clone=True)

# The actions of a pull request, a pull request review and a check suite that change the state or
# the checks of a staged draft. The watch row reads the checks and the label of each draft itself,
# so a scoped round carries no policy of the checks (#4413).
_SCOPED_WATCH_ACTIONS: tuple[tuple[str, str], ...] = (
    ("pull_request", "opened"),
    ("pull_request", "reopened"),
    ("pull_request", "synchronize"),
    ("pull_request", "closed"),
    ("pull_request", "labeled"),
    ("pull_request", "unlabeled"),
    ("pull_request", "ready_for_review"),
    ("pull_request_review", "submitted"),
    ("check_suite", "completed"),
)

_SCOPED_WATCH = ScopedUpdate(job="watch", runner=_watch_one)

# The row that comments the version of a release on its closed issues (#4416). It calls no model
# and needs no clone, and its round keeps the `Live since` pass.
_SCOPED_RELEASE = ScopedUpdate(job="release_comments", runner=_release_one)

SCOPED_UPDATES: Mapping[tuple[str, str], ScopedUpdate] = MappingProxyType(
    {
        **{("issues", action): _SCOPED_INTAKE for action in ("opened", "edited", "reopened")},
        **{key: _SCOPED_WATCH for key in _SCOPED_WATCH_ACTIONS},
        ("release", "published"): _SCOPED_RELEASE,
    }
)
"""The scoped update of each event and action that has one (ADR 0017). An event or action that
is not here keeps its delivery a hint that makes a whole round due."""


# The delivery that wakes the lanes of the two rows that a closed plan pull request makes due
# (#4414): the `implement` row sets `status/planned` and submits the runner Job of a merged plan,
# and the `stage` row records the rejection of an unmerged one and returns the item to New.
_CLOSED_PLAN: tuple[str, str] = ("pull_request", "closed")


def scoped_update_wakes_lanes(delivery: WebhookDelivery) -> bool:
    """Whether the lanes of `lanes_to_wake` run a round after the scoped update of
    `delivery` (#4412, #5553): after an edit, which changes the text that refine and retitle
    read, and after a closed plan pull request, which makes the `stage` and `implement` rows due
    in their lanes (#4414). A placement of a P0 or a P1 item wakes no lane with the key of its
    delivery: the Service wakes the alternatives lane with an internal key after the settle time
    (#9817). A lane whose rows the trigger does not make due runs a round that sends no
    request."""
    return (delivery.event, delivery.action) == _CLOSED_PLAN or delivery.action == "edited"


# Due stamps written by scoped or in-round jobs and consumed by downstream rows (#4412, #5555).
_DUE_STAMP_TARGETS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "watch": frozenset({"stage"}),
        "refine": frozenset({"stage"}),
    }
)


def routed_lanes(
    key: tuple[str, str, str],
    lanes: Iterable[str],
    groups: Mapping[str, Sequence[str]] | None = None,
) -> tuple[str, ...]:
    """The lanes of `lanes` whose rows declare `key` in their `batch_keys` (#5555)."""
    table_of = service_lanes(groups)
    return tuple(
        lane for lane in lanes if any(key in row.batch_keys for row in table_of.get(lane, ()))
    )


def lanes_to_wake(
    job: str,
    lanes: Iterable[str],
    groups: Mapping[str, Sequence[str]] | None = None,
    *,
    key: tuple[str, str, str] | None = None,
) -> tuple[str, ...]:
    """The lanes of `lanes` that the wake after a scoped update of `job` reaches (#4412, #5553,
    #5555): when `key` is given, only lanes holding a row other than `job` whose `batch_keys`
    declare `key` or whose due stamp targets `job`; otherwise every lane holding a row other than
    `job`."""
    table_of = service_lanes(groups)
    if key is None:
        return tuple(
            lane for lane in lanes if any(row.name != job for row in table_of.get(lane, ()))
        )
    stamped = _DUE_STAMP_TARGETS.get(job, frozenset())
    return tuple(
        lane
        for lane in lanes
        if any(
            row.name != job and (key in row.batch_keys or row.name in stamped)
            for row in table_of.get(lane, ())
        )
    )


def run_scoped_update(
    delivery: WebhookDelivery,
    store: RoadmapStore,
    *,
    data_dir: Path | str | None = None,
    now: datetime | None = None,
    model: IntakeModel | None = None,
    lane: str | None = None,
) -> JobOutcome | None:
    """Run the update scoped to `delivery` on `store`, the roadmap of its repository, or return
    None when its event and action have none (ADR 0017).

    The update reads the repository's intake record beside its `schedule.json` in `data_dir`,
    and writes no job's last success: the reconciling poll still judges every change made since
    each job's last round, so a scoped update never hides a change it did not handle. Its model
    and GitHub requests name its job as their row, as the job counter does (#4522). The counter
    names `lane`, the lane it runs on, or the default lane of its job. A runner that reads a
    checkout gets the clone of that lane, cloned or updated as its round does (#4415)."""
    update = scoped_update_of(delivery)
    if update is None:
        return None
    counted_lane = lane or lane_of_row(update.job)
    resolved = _resolve_data_dir(data_dir)
    schedule_path = _resolve_roadmap_repo_path(
        resolved,
        delivery.repo,
        CONST_ROADMAP_RUN_STATE_FILENAME,
        error_cls=GitOperationError,
    )
    try:
        clone_path = (
            _scoped_clone(delivery.repo, resolved, counted_lane) if update.needs_clone else None
        )
        with request_scope(row=update.job):
            outcome = update.runner(
                store,
                delivery,
                repo_dir=schedule_path.parent,
                now=now or datetime.now(UTC),
                model=model,
                clone_path=clone_path,
            )
    except Exception as exc:
        _count_job(delivery.repo, counted_lane, update.job, failed_result(exc))
        raise
    _count_job(delivery.repo, counted_lane, update.job, CONST_SERVICE_JOB_RESULT_SUCCESS)
    return outcome


def build_stub_table(
    runners: Mapping[str, Callable[..., JobOutcome]] | None = None,
    *,
    needs_clone: bool = False,
    include_refine: bool | None = None,
    include_metrics: bool | None = None,
    include_alternatives: bool | None = None,
    include_stage: bool | None = None,
    include_implement: bool | None = None,
    include_watch: bool | None = None,
    include_release_comments: bool | None = None,
) -> tuple[JobRow, ...]:
    """The due table's rows, in its order, each running `runners`' stub for its job: metrics,
    implement, watch, stage, cleanup, open, release_comments, github_status,
    cloudflare_status, intake, refine and alternatives.
    Intake is always in; the others are added when asked for or given a stub."""
    r = runners or {}
    add_refine = include_refine if include_refine is not None else ("refine" in r)
    add_metrics = include_metrics if include_metrics is not None else ("metrics" in r)
    add_stage = include_stage if include_stage is not None else ("stage" in r)
    add_implement = include_implement if include_implement is not None else ("implement" in r)
    add_watch = include_watch if include_watch is not None else ("watch" in r)
    add_release_comments = (
        include_release_comments
        if include_release_comments is not None
        else ("release_comments" in r)
    )
    add_alternatives = (
        include_alternatives if include_alternatives is not None else ("alternatives" in r)
    )
    kept = {
        "recover": "recover" in r,
        "metrics": add_metrics,
        "refine": add_refine,
        "retitle": "retitle" in r,
        "stage": add_stage,
        "implement": add_implement,
        "watch": add_watch,
        "release_comments": add_release_comments,
        "onboard": "onboard" in r,
        "incident": "incident" in r,
        "inherit": "inherit" in r,
        "github_status": "github_status" in r,
        "cloudflare_status": "cloudflare_status" in r,
        "open": "open" in r,
        "cleanup": "cleanup" in r,
        "redeliver": "redeliver" in r,
        "alternatives": add_alternatives,
    }
    return tuple(
        replace(
            row,
            runner=r.get(row.name, lambda **_: JobOutcome()),
            needs_clone=needs_clone and row.needs_clone,
        )
        for row in DEFAULT_DUE_TABLE
        if kept.get(row.name, True)
    )


def _batch_matches(
    batch_counts: Mapping[tuple[str, str, str], int],
    row: JobRow,
) -> bool:
    """Whether any trigger key in batch matches row's registered batch keys."""
    return any(key in batch_counts for key in row.batch_keys)


def _is_interval_due(
    row: JobRow,
    last_run: datetime | None,
    now: datetime,
    interval: timedelta | None,
) -> bool:
    """Whether row is due by `interval`, its interval in this round."""
    if last_run is None:
        return row.first_run_due
    if interval is None:
        return False
    return (now - last_run) >= interval


def _oldest_cutoff(
    rows: Sequence[JobRow],
    schedule: Mapping[str, datetime],
    now: datetime,
) -> datetime:
    """The oldest last success among the rows with a due rule: one read covers every row's
    changes."""
    cutoffs = [schedule.get(row.name, now) for row in rows if row.due_rule is not None]
    return min(cutoffs, default=now)


@dataclass(frozen=True)
class _Poll:
    """What every row of one round is judged by: the schedule, the batch, the changes read, the
    time, the repository's data directory, the read of its newest issue, which reads nothing
    in a round with no trigger, and the interval of each row in this round (#5470). A row that
    `intervals` does not name has its fixed `interval`."""

    schedule: Mapping[str, datetime]
    batch: Mapping[tuple[str, str, str], int]
    changes: Sequence[Change]
    now: datetime
    repo_dir: Path
    newest_issue: Callable[[], int | None] = lambda: None
    intervals: Mapping[str, timedelta | None] = field(default_factory=dict)
    repo: str = ""

    def is_due(self, row: JobRow) -> bool:
        """Whether `row` is due before any other row runs: by its interval, a hint in the
        batch, or its due rule over the changes since its own last success. Due marks
        (`refine_due`, `stage_due`) are gone (#4565, ADR 0049)."""
        last = self.schedule.get(row.name)
        interval = self.intervals.get(row.name, row.interval)
        if _is_interval_due(row, last, self.now, interval) or _batch_matches(self.batch, row):
            return True
        if row.due_rule is None:
            return False
        since = last or self.now
        mine = tuple(change for change in self.changes if change.at >= since)
        return row.due_rule(
            DueCheck(mine, self.now, last, self.repo_dir, self.newest_issue, repo=self.repo)
        )


def _lane_reads_changes(rows: Sequence[JobRow]) -> bool:
    """Whether a row of the lane has a due rule: only a due rule judges changes."""
    return any(row.due_rule is not None for row in rows)


class PollCache:
    """The issue changes that one poll of a repository reads, shared by every lane of that poll
    (#3942).

    The lanes of a repository run on separate workers and each opens its own store, so only an
    object that the lane partials share can serve all lanes one request. The cache holds one
    entry for each repository, keyed by the time of the poll. A round of the next poll replaces
    the entry, so no event is hidden from the next poll. A lane whose cutoff is earlier than the
    cached cutoff sends a new read and replaces the entry: the one listing must hold every event
    at or after each lane's cutoff. The lock covers the read, so two lanes of one poll never
    send the same request.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, tuple[datetime, datetime, list[Change]]] = {}

    def changes_since(
        self,
        repo: str,
        poll: datetime,
        cutoff: datetime,
        read: Callable[[datetime], list[Change]],
    ) -> list[Change]:
        """The changes at or after `cutoff` for the poll at `poll`, from the cached listing of
        `repo` when it covers `cutoff`, else from `read(cutoff)`."""
        with self._lock:
            entry = self._entries.get(repo)
            if entry is not None and entry[0] == poll and entry[1] <= cutoff:
                return [change for change in entry[2] if change.at >= cutoff]
            changes = read(cutoff)
            self._entries[repo] = (poll, cutoff, changes)
            return changes


def _fetch_filtered_changes(
    rows: Sequence[JobRow],
    schedule: Mapping[str, datetime],
    store: RoadmapStore,
    current_time: datetime,
    *,
    repo: str,
    poll: datetime,
    cache: PollCache | None,
) -> list[Change]:
    """Fetch recent store changes excluding writes authored by the current session, which the
    store leaves out before it reads any job record (#1361). Only a due rule judges changes, so
    a lane with no row that has one, such as the lane of `metrics`, reads none. The lanes of one
    poll share the read through `cache` (#3942)."""
    if not _lane_reads_changes(rows):
        return []
    cutoff = _oldest_cutoff(rows, schedule, current_time)
    actor = _current_actor(store)
    if cache is None:
        return store.changes_since(cutoff, except_actor=actor)
    return cache.changes_since(
        repo, poll, cutoff, lambda since: store.changes_since(since, except_actor=actor)
    )


def _simulate_dry_run(rows: Sequence[JobRow], initially_due: Mapping[str, bool]) -> tuple[str, ...]:
    """Simulate due jobs without executing them."""
    due_list: list[str] = []
    simulated_outcomes: dict[str, JobOutcome] = {}
    for row in rows:
        is_due = initially_due[row.name]
        if not is_due and row.cross_job_predicate is not None:
            is_due = row.cross_job_predicate(simulated_outcomes)
        if is_due:
            due_list.append(row.name)
            simulated_outcomes[row.name] = JobOutcome()
    return tuple(due_list)


_FailedRounds = TypeAdapter(
    list[
        tuple[str, str, int, str, list[str], datetime | None]
        | tuple[str, str, int, str, list[str]]
        | tuple[str, str, int, str]
    ]
)
"""A ledger record: each repository and job with the rounds it failed in a row, the input of the
last, the class of each round's error and the time of the next probe round (#4065). A record
written before the retry time holds entries of five fields, and one written before the causes
(#3493) holds entries of four; both load with no retry time, so they keep the rule of the input
digest, and the causes of the second read as `unknown`."""
_KeptRounds = TypeAdapter(list[tuple[str, str, int, str, list[str], datetime | None]])
"""The record that the ledger writes: each entry holds its causes and its retry time."""


class FailureLedger:
    """How many rounds in a row each roadmap job failed, and the input it failed on (#2161).

    A job that fails `limit` rounds in a row does not run until its input is not the one it
    failed on, or until its retry time (#4065). Without a `limit`, the ledger reads the setting
    `service.max_failed_rounds` (#4802). New input is a webhook trigger, a change to an
    item the job reads, or a comment of a person (#2754). The retry time is the time of the last
    failed round plus `RETRY_AFTER` of the failure class of that round: after it, the job runs one
    probe round. A failed probe round sets a new retry time, and a success clears the job's
    record. A poll alone brings no new input, so a failing job costs one round for each wait and
    not one for each round. With a `record`, the ledger is kept in that file at each change and
    read back when the ledger is made, so a restart of the Service keeps it (#2474). The Service's
    /metrics shows each job that failed its limit of rounds in a row, with the class of its last
    failure (#2475).

    The ledger also holds the cause of each failed round: the value of its failure class, for the
    log line that suspends a job. The record keeps the causes, so a restart does not make them
    `unknown` (#3493). A record from before the causes or before the retry time loads, and its
    entry keeps the rule of the input digest alone.
    """

    def __init__(
        self,
        limit: int | None = None,
        record: Path | None = None,
        *,
        client: ValkeyClient | None = None,
    ) -> None:
        if limit is None:
            limit = load_settings().service.max_failed_rounds
        self._limit = limit
        self._record: Path | None = None
        self._client = client
        self._lock = threading.Lock()
        self._failed: dict[tuple[str, str], tuple[int, str, datetime | None]] = {}
        self._causes: dict[tuple[str, str], deque[str]] = {}
        self._labels: dict[tuple[str, str], str] = {}
        if record is not None:
            self.keep_in(record)

    def _active_client(self) -> ValkeyClient | None:
        from devops_cli.roadmap.state_stores import active_state_client

        return active_state_client(self._client)

    def keep_in(self, record: Path) -> None:
        """Read the failed rounds that `record` kept, and keep each later change there when
        `valkey-roadmap` is not configured. A Service pod calls it when it takes the rows (#6058,
        #4565)."""
        if self._active_client() is not None:
            with self._lock:
                self._record = record
            return
        kept = read_state_record(record, _FailedRounds, [])
        limit = self._limit
        with self._lock:
            self._record = record
            for entry in kept:
                repo, job, rounds, failed_on = entry[:4]
                retry_at = entry[5] if len(entry) == 6 else None
                self._failed[(repo, job)] = (rounds, failed_on, retry_at)
                if len(entry) >= 5:
                    self._causes[(repo, job)] = deque(entry[4][-limit:], maxlen=limit)
            for repo, job in self._failed:
                self._report_locked(repo, job)

    @property
    def limit(self) -> int:
        """How many failed rounds in a row suspend a job."""
        return self._limit

    def suspended(
        self, repo: str, job: str, current: str, now: datetime, *, item: int | None = None
    ) -> bool:
        """Whether `job` (or `(job, item)`) failed `limit` rounds in a row on this same input and
        `now` is before its retry time. An entry with no retry time is suspended until its input
        changes."""
        from devops_cli.roadmap.state_stores import failure_entry_prefix, read_failure_entry

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            if client is not None:
                rounds, failed_on, causes, retry_at = read_failure_entry(client, repo, job, item)
                if rounds > 0 and failed_on is not None:
                    self._failed[(repo, entry_name)] = (rounds, failed_on, retry_at)
                    self._causes[(repo, entry_name)] = deque(
                        causes[-self._limit :], maxlen=self._limit
                    )
                else:
                    self._failed.pop((repo, entry_name), None)
                    self._causes.pop((repo, entry_name), None)
            else:
                rounds, failed_on, retry_at = self._failed.get((repo, entry_name), (0, None, None))
            if rounds < self._limit or failed_on != current:
                return False
            if retry_at is None:
                return True
            if item is None:
                self._report_locked(repo, job, now)
            return now < retry_at

    def holds_failure(self, repo: str, job: str, *, item: int | None = None) -> bool:
        """Whether `job` (or `(job, item)`) failed a round that no success has cleared since."""
        from devops_cli.roadmap.state_stores import failure_entry_prefix, read_failure_entry

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            if client is not None:
                rounds, _, _, _ = read_failure_entry(client, repo, job, item)
                return rounds > 0
            return (repo, entry_name) in self._failed

    def retry_at(self, repo: str, job: str, *, item: int | None = None) -> datetime | None:
        """The time of the next probe round of `job`, or None when it has none."""
        from devops_cli.roadmap.state_stores import failure_entry_prefix, read_failure_entry

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            if client is not None:
                _, _, _, retry = read_failure_entry(client, repo, job, item)
                return retry
            return self._failed.get((repo, entry_name), (0, None, None))[2]

    def failed(
        self,
        repo: str,
        job: str,
        current: str,
        cause: str,
        now: datetime,
        *,
        item: int | None = None,
    ) -> int:
        """Count a failed round at `now` on `current` with its `cause`, the value of its failure
        class; the rounds in a row, which restart at 1 when the input is not the one of the last
        failure. From the limit on, the retry time is `now` plus the wait of the class."""
        from devops_cli.roadmap.state_stores import (
            failure_entry_prefix,
            read_failure_entry,
            record_failure_entry,
        )

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            if client is not None:
                prev_rounds, failed_on, prev_causes, _ = read_failure_entry(client, repo, job, item)
                reset_count = prev_rounds >= self._limit and failed_on != current
                next_rounds = 1 if reset_count else prev_rounds + 1
                retry_at = now + retry_after(cause) if next_rounds >= self._limit else None
                causes_list = [cause] if reset_count else [*prev_causes, cause][-self._limit :]
                rounds = record_failure_entry(
                    client,
                    repo,
                    job,
                    current=current,
                    cause=cause,
                    limit=self._limit,
                    retry_at=retry_at,
                    reset_count=reset_count,
                    causes=causes_list,
                    item=item,
                )
                self._failed[(repo, entry_name)] = (rounds, current, retry_at)
                self._causes[(repo, entry_name)] = deque(causes_list, maxlen=self._limit)
                if item is None:
                    self._report_locked(repo, job, now)
                return rounds
            rounds, failed_on, _ = self._failed.get((repo, entry_name), (0, None, None))
            rounds = rounds + 1 if failed_on == current or rounds < self._limit else 1
            retry_at = now + retry_after(cause) if rounds >= self._limit else None
            self._failed[(repo, entry_name)] = (rounds, current, retry_at)
            causes = self._causes.get((repo, entry_name), deque(maxlen=self._limit))
            if rounds == 1:
                causes.clear()
            causes.append(cause)
            self._causes[(repo, entry_name)] = causes
            self._keep_locked()
            if item is None:
                self._report_locked(repo, job, now)
            return rounds

    def causes(self, repo: str, job: str, *, item: int | None = None) -> tuple[str, ...]:
        """The cause of each of the last rounds in a row that `job` failed, oldest first. A round
        that a process before the last restart counted has the cause `unknown`."""
        from devops_cli.roadmap.state_stores import failure_entry_prefix, read_failure_entry

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            if client is not None:
                rounds, _, known_list, _ = read_failure_entry(client, repo, job, item)
                known = tuple(known_list[-self._limit :])
            else:
                rounds, _, _ = self._failed.get((repo, entry_name), (0, None, None))
                known = tuple(self._causes.get((repo, entry_name), ()))
            return (CONST_SERVICE_CAUSE_UNKNOWN,) * (min(rounds, self._limit) - len(known)) + known

    def succeeded(self, repo: str, job: str, *, item: int | None = None) -> None:
        """Clear the record of `job` (or `(job, item)`)."""
        from devops_cli.roadmap.state_stores import clear_failure_entry, failure_entry_prefix

        client = self._active_client()
        entry_name = failure_entry_prefix(job, item)
        with self._lock:
            self._causes.pop((repo, entry_name), None)
            if client is not None:
                existed = clear_failure_entry(client, repo, job, item)
                local_existed = self._failed.pop((repo, entry_name), None) is not None
                if (existed or local_existed) and item is None:
                    self._report_locked(repo, job)
                return
            if self._failed.pop((repo, entry_name), None) is not None:
                self._keep_locked()
                if item is None:
                    self._report_locked(repo, job)

    def _class_label_locked(self, repo: str, job: str) -> str:
        """The failure class of the last round of `job` as the `class` label of its gauges: the
        last cause when it is a class, else `unknown`; the caller holds the lock."""
        known = self._causes.get((repo, job))
        last = known[-1] if known else CONST_SERVICE_CAUSE_UNKNOWN
        try:
            return FailureClass(last).value
        except ValueError:
            return CONST_SERVICE_CAUSE_UNKNOWN

    def _report_locked(self, repo: str, job: str, now: datetime | None = None) -> None:
        """Show on the Service's /metrics whether `job` failed its limit of rounds in a row, with
        the class of its last failure, and the seconds before its next probe round as of `now`
        (0 without `now`, or without a retry time). The series of the class that the job had
        before is set to 0, as the metrics hold no call that removes a series. The caller holds
        the lock, or the ledger is still being made."""
        key = (repo, job)
        entry = self._failed.get(key)
        before = self._labels.get(key)
        label = None if entry is None else self._class_label_locked(repo, job)
        if before is not None and before != label:
            self._set_gauges(repo, job, before, 0.0, 0.0)
        if entry is None or label is None:
            self._labels.pop(key, None)
            return
        rounds, _, retry_at = entry
        seconds = 0.0 if retry_at is None or now is None else (retry_at - now).total_seconds()
        self._labels[key] = label
        self._set_gauges(repo, job, label, 1.0 if rounds >= self._limit else 0.0, max(0.0, seconds))

    @staticmethod
    def _set_gauges(repo: str, job: str, label: str, suspended: float, seconds: float) -> None:
        labels = {"repo": repo, "row": job, "class": label}
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_JOB_SUSPENDED, suspended, labels=labels)
        GLOBAL_METRICS.set_gauge(
            CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS, seconds, labels=labels
        )

    def _keep_locked(self) -> None:
        """Write the ledger to its record, if it has one; the caller holds the lock."""
        if self._record is not None:
            kept = [
                (repo, job, rounds, failed_on, list(self._causes.get((repo, job), ())), retry_at)
                for (repo, job), (rounds, failed_on, retry_at) in self._failed.items()
            ]
            keep_state_record(
                self._record, StateRecord.LEDGER, _KeptRounds.dump_python(kept, mode="json")
            )


def service_state_dir(data_dir: Path | str | None = None) -> Path:
    """Where the Service keeps what a restart must not clear (#2474): the `roadmap` directory of
    the data directory, which holds each repository's `schedule.json`, on the Service's volume."""
    return _resolve_data_dir(data_dir) / "roadmap"


def _has_push(batch: Mapping[tuple[str, str, str], int]) -> bool:
    """Whether the batch holds a trigger other than a poll, such as a webhook delivery."""
    return any(key[0] != CONST_SERVICE_SOURCE_POLL for key in batch)


def _round_input(
    changes: Sequence[Change],
    batch: Mapping[tuple[str, str, str], int],
    at: datetime,
    comment_at: datetime | None = None,
) -> str:
    """What the round's jobs read, as one digest a ledger record can keep: the changes since the
    oldest last success and, when the batch holds a trigger other than a poll, the time of the
    round, so such a trigger is new input to every job. A poll alone brings no new input: a
    suspended row runs one probe round at its retry time, which `FailureLedger` keeps (#4065), and
    not each hour (#9203). A row that failed a round also holds `comment_at`, when the newest
    comment of a person was made, so that person's answer is new input for it (#2754). A row with
    no such comment has the digest it had before."""
    seen = [(change.kind.value, change.number, change.at.isoformat()) for change in changes]
    parts: list[Any] = [seen, at.isoformat() if _has_push(batch) else None]
    if comment_at is not None:
        parts.append(comment_at.isoformat())
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def _row_inputs(
    rows: Sequence[JobRow],
    changes: Sequence[Change],
    batch: Mapping[tuple[str, str, str], int],
    at: datetime,
    comment_stamps: Mapping[str, datetime],
) -> dict[str, str]:
    """The input of each row in the round: the input of the round, and for a row in
    `comment_stamps` also the time of that comment of a person (#2754)."""
    return {
        row.name: _round_input(changes, batch, at, comment_stamps.get(row.name)) for row in rows
    }


_COMMENT_WINDOW = DEFAULT_GH_REST_PER_PAGE
"""How many of the newest comments of a repository a round reads for a comment of a person: one
page of the listing, so the read is one request (#2754)."""


def _person_comment_stamps(
    rows: Sequence[JobRow],
    initially_due: Mapping[str, bool],
    schedule: Mapping[str, datetime],
    failures: FailureLedger,
    batch: Mapping[tuple[str, str, str], int],
    repo: str,
    store: RoadmapStore,
) -> dict[str, datetime]:
    """For each row that may run in the round and failed a round before, when the newest comment
    of a person was made, unless that comment is older than the row's last success: the new input
    that a person's answer gives to a suspended row (#2754).

    One read serves all those rows: the comments of the repository, newest first, from the oldest
    last success among them (from the first comment when one never succeeded), up to the first
    comment of a person. The read stops at the newest `_COMMENT_WINDOW` comments. A person's
    comment that more comments than that have followed counts as no comment, so the row has the
    input it had before and runs again once. A comment older than a row's own last success is no
    input for it, so what a row holds never depends on the other rows that set the start of the
    read.

    The round reads nothing when a webhook started it, since the time of such a round is already
    new input for every row, and when no row that may run failed a round. A read that fails
    raises, as the read of the changes does."""
    if _has_push(batch):
        return {}
    failed = [
        row.name
        for row in rows
        if (initially_due[row.name] or row.cross_job_predicate is not None)
        and failures.holds_failure(repo, row.name)
    ]
    if not failed:
        return {}
    lasts = {name: schedule.get(name) for name in failed}
    known = [last for last in lasts.values() if last is not None]
    since = min(known) if len(known) == len(lasts) else None
    actor = _current_actor(store)
    newest = next(
        (
            c.created_at
            for c in islice(store.comments_since(since), _COMMENT_WINDOW)
            if is_person_comment(c, actor)
        ),
        None,
    )
    if newest is None:
        return {}
    return {name: newest for name, last in lasts.items() if last is None or newest >= last}


def _count_failure(
    failures: FailureLedger,
    repo: str,
    job: str,
    current: str,
    exc: BaseException,
    now: datetime,
) -> None:
    """Count a failed round of `job` at `now`, and log once when it reaches the limit. A round
    that the stop of the Service ends is not at fault, so it leaves the count as it was (#2753).
    The cause is the value of the failure class of `exc`. An error that is no `DevOpsCLIError`
    is `ci_infra`, as `retry_after` reads an unknown record (#4065)."""
    if ended_by_stop(exc):
        return
    klass = failure_class_of(exc) if isinstance(exc, DevOpsCLIError) else FailureClass.CI_INFRA
    rounds = failures.failed(repo, job, current, klass.value, now)
    retry_at = failures.retry_at(repo, job)
    if rounds == failures.limit and retry_at is not None:
        message = MESSAGES.serve.job_suspended.format(
            job=job,
            repo=repo,
            rounds=rounds,
            causes=", ".join(failures.causes(repo, job)),
            failure_class=klass.value,
            retry_at=retry_at.isoformat(),
        )
        logger.warning(message, extra={"repo": repo})


def identity_refused(exc: BaseException) -> bool:
    """Whether `exc`, or a member of the failures it groups, says GitHub refused the Service's
    identity: HTTP 401, or 403 with an account suspension (#2161)."""
    if isinstance(exc, RoadmapRunError) and isinstance(exc.__cause__, BaseExceptionGroup):
        return any(identity_refused(sub) for sub in exc.__cause__.exceptions)
    if isinstance(exc, BaseExceptionGroup):
        return any(identity_refused(sub) for sub in exc.exceptions)
    return isinstance(exc, GitHubUnauthenticatedError) or (
        exc.__cause__ is not None and identity_refused(exc.__cause__)
    )


def _format_error_line(exc: BaseException) -> str:
    """The first line of an exception's message, masked and capped at 256 chars. The numbers of
    the failed items of an error that has them follow the cut, so a long reason of the first item
    hides no other item (#4535)."""
    lines = str(exc).strip().splitlines()
    first = mask_secrets(lines[0] if lines else type(exc).__name__)[:256]
    items: Sequence[int] = getattr(exc, "failed_items", ())
    if not items:
        return first
    return f"{first} (failed items: {', '.join(f'#{number}' for number in items)})"


@contextlib.contextmanager
def _round_step(repo: str, lane: str | None, step: StepName) -> Iterator[None]:
    """Open a child span `service.step <step>` and emit `devops_cli_roadmap_step_seconds` under
    row `round` and `lane` for a step that runs outside the rows of a lane round (#9199)."""
    attrs: dict[str, Any] = {"service.repo": repo, "service.step": step.value}
    if lane is not None:
        attrs["service.lane"] = lane
    with (
        observe_step(repo, ROUND_ROW, step, lane=lane),
        trace_span(f"service.step {step.value}", attrs),
    ):
        yield


@contextlib.contextmanager
def _row_span(repo: str, row_name: str) -> Iterator[None]:
    """Run one due row in a `service.row <name>` span, the root of a trace of its own that links
    to the span of its round (#5415, #9266). A stop of the Service ends the span with no error
    status (#9282)."""
    attrs: dict[str, Any] = {
        "service.repo": repo,
        "service.row": row_name,
    }
    with work_span(f"service.row {row_name}", attrs) as span:
        yield
        span.set_attribute("service.result", CONST_SERVICE_JOB_RESULT_SUCCESS)


def _count_job(repo: str, lane: str | None, row: str, result: str) -> None:
    """Count one job that ended under its repository, lane, row and result (#3495). A run with
    no lane, such as one of the command line, counts no job."""
    if lane is not None:
        GLOBAL_METRICS.increment_counter(
            CONST_SERVICE_METRIC_JOBS,
            labels={"repo": repo, "lane": lane, "row": row, "result": result},
        )


def _observe_row(repo: str, lane: str | None, row: str, started: float | None, result: str) -> None:
    """Send the seconds that a row ran, since `started` on the monotonic clock, under its
    repository, row and result, and its lane in a round of the Service (#4058, #5553). The run of
    the command line sends it too, with no lane. A row that failed before its runner started,
    such as in its clone, has no `started` and sends nothing."""
    if started is None:
        return
    labels = {"repo": repo, "row": row, "result": result}
    if lane is not None:
        labels["lane"] = lane
    emit(ROADMAP_ROW_SECONDS, clock.monotonic() - started, labels)


def _ignore_row(row: str, outcome: JobOutcome) -> None:
    """The `after_row` hook of a round that needs none."""


def _execute_due_rows(
    rows: Sequence[JobRow],
    initially_due: Mapping[str, bool],
    store: RoadmapStore,
    repo: str,
    base_data: Path,
    remote_url: str | None,
    changes: Sequence[Change],
    active_batch: Mapping[tuple[str, str, str], int],
    schedule_path: Path,
    current_time: datetime,
    clone_dirname: str,
    failures: FailureLedger,
    lane: str | None,
    comment_stamps: Mapping[str, datetime],
    cadences: _Cadences,
    after_row: Callable[[str, JobOutcome], None],
    subjects: Sequence[int] = (),
) -> tuple[str, ...]:
    """Execute all due jobs in order with failure tracking, the clone rows in `clone_dirname`.
    Each runner also gets the repository's data directory and the round's time. With the
    `failures` ledger, a job that failed its limit of rounds in a row on the same input does not
    run (#2161). The input of a row in `comment_stamps` also holds the time of that comment of a
    person (#2754). A refusal of the identity ends the round at once: no later job sends a
    request. Each row runs in the request scope of its name, so its GitHub requests count under
    it (#2475). Once the Service stops, no due row starts: the round ends with the stop, and the
    rows it did not start stay due for the next pod (#4485). A row whose outcome set an item Ready,
    also a failed one, stamps `stage_due` (#2659, #4796). A row with a cadence that succeeds keeps
    the queue of its outcome in `cadences` (#5470). `after_row` gets the name and the outcome of
    each row that succeeded, after the round counted it (#9817)."""
    succeeded_jobs: list[str] = []
    failed_jobs: list[str] = []
    outcomes: dict[str, JobOutcome] = {}
    clone_path: Path | None = None
    clone_error: Exception | None = None
    clone_jobs: list[str] = []
    error_entries: list[tuple[list[str], Exception]] = []
    stop: ServiceStoppingError | None = None
    inputs = _row_inputs(rows, changes, active_batch, current_time, comment_stamps)
    ordered_rows = (
        tuple(sorted(rows, key=lambda r: not _batch_matches(active_batch, r))) if subjects else rows
    )

    for row in ordered_rows:
        is_due = initially_due[row.name] or (
            row.cross_job_predicate is not None and row.cross_job_predicate(outcomes)
        )
        if not is_due or failures.suspended(repo, row.name, inputs[row.name], current_time):
            continue
        if service_stopping():
            stop = stop_before(f"row {row.name}")
            break

        if row.needs_clone and clone_error is not None:
            failed_jobs.append(row.name)
            clone_jobs.append(row.name)
            _count_job(repo, lane, row.name, failed_result(clone_error))
            continue

        started: float | None = None
        try:
            with _row_span(repo, row.name), step_scope(row=row.name):
                if row.needs_clone and clone_path is None:
                    clone_path = ensure_checkout(repo, base_data, remote_url, clone_dirname)

                started = clock.monotonic()
                with request_scope(row=row.name):
                    outcome = row.runner(
                        store=store,
                        clone_path=clone_path,
                        changes=changes,
                        batch=active_batch,
                        repo=repo,
                        repo_dir=schedule_path.parent,
                        now=current_time,
                        subjects=tuple(subjects),
                    )
            outcomes[row.name] = outcome or JobOutcome()
            cadences.keep(repo, row.name, outcomes[row.name].queue)
            succeeded_jobs.append(row.name)
            _record_success(repo, schedule_path, row.name, current_time)
            failures.succeeded(repo, row.name)
            _count_job(repo, lane, row.name, CONST_SERVICE_JOB_RESULT_SUCCESS)
            _observe_row(repo, lane, row.name, started, CONST_SERVICE_JOB_RESULT_SUCCESS)
        except Exception as exc:  # noqa: BLE001
            failed_jobs.append(row.name)
            _count_job(repo, lane, row.name, failed_result(exc))
            _observe_row(repo, lane, row.name, started, failed_result(exc))
            outcomes[row.name] = _outcome_of_failure(exc)
            _count_failure(failures, repo, row.name, inputs[row.name], exc, current_time)
            if row.needs_clone and clone_path is None:
                clone_error = exc
                clone_jobs.append(row.name)
                error_entries.append((clone_jobs, exc))
            else:
                error_entries.append(([row.name], exc))
            if identity_refused(exc):
                break
        else:
            after_row(row.name, outcomes[row.name])

    _raise_for_rows(failed_jobs, error_entries, stop)
    return tuple(succeeded_jobs)


def _raise_for_rows(
    failed_jobs: list[str],
    error_entries: Sequence[tuple[list[str], Exception]],
    stop: ServiceStoppingError | None,
) -> None:
    """Raise the error of a round whose rows failed, which names each row and groups their
    errors as its cause. Else raise the stop that ended the round before a row started."""
    if not failed_jobs:
        if stop is not None:
            raise stop
        return
    error_parts: list[str] = []
    exceptions: list[Exception] = []
    for job_names, entry_exc in error_entries:
        entry_exc.add_note(", ".join(job_names))
        error_parts.append(f"{', '.join(job_names)}: {_format_error_line(entry_exc)}")
        exceptions.append(entry_exc)

    msg = f"Roadmap jobs failed: {'; '.join(error_parts)}"
    cause = ExceptionGroup("Roadmap jobs failed", exceptions)
    raise RoadmapRunError(msg, failed_jobs=failed_jobs) from cause


def run_due_jobs(
    repo: str,
    store: RoadmapStore,
    batch: Mapping[tuple[str, str, str], int] | TriggerBatch | None = None,
    *,
    table: Sequence[JobRow] | None = None,
    data_dir: Path | str | None = None,
    remote_url: str | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
    clone_dirname: str = CONST_ROADMAP_RUN_CLONE_DIRNAME,
    failures: FailureLedger | None = None,
    lane: str | None = None,
    polls: PollCache | None = None,
    after_row: Callable[[str, JobOutcome], None] | None = None,
) -> tuple[str, ...]:
    """Evaluate and execute due roadmap jobs, the clone rows in `clone_dirname`. `after_row` gets
    the name and the outcome of each row that succeeded (#9817).

    With no trigger in the batch, rows are judged on no changes, which reads nothing; a round
    whose rows are all not due reads no more than its changes and the newest issue (#4540).
    Each row is judged by `schedule.json` as the round found it, and each success is written as
    it happens. When a row that may run failed a round before, a round that only polls reads the
    newest comments of the repository once, for a comment of a person is new input for such a
    row (#2754).
    """
    from devops_cli.roadmap.state_stores import ScheduleStore

    current_time = now or datetime.now(UTC)
    base_data = _resolve_data_dir(data_dir)
    schedule_path = _resolve_roadmap_repo_path(
        base_data, repo, CONST_ROADMAP_RUN_STATE_FILENAME, error_cls=GitOperationError
    )
    schedule = ScheduleStore().read(repo, schedule_path)
    rows = table if table is not None else DEFAULT_DUE_TABLE
    cadences = _Cadences.read(rows, schedule_path.parent)

    batch_counts = batch.counts if isinstance(batch, TriggerBatch) else dict(batch or {})
    active_batch = {k: v for k, v in batch_counts.items() if v > 0}

    quiet = _Poll(
        schedule,
        active_batch,
        (),
        current_time,
        schedule_path.parent,
        intervals={row.name: cadences.interval(row) for row in rows},
        repo=repo,
    )
    if not active_batch and not any(quiet.is_due(row) for row in rows):
        return ()

    poll = batch.first_at if isinstance(batch, TriggerBatch) else current_time
    subjects = tuple(sorted(batch.subjects)) if isinstance(batch, TriggerBatch) else ()
    with step_scope(row=ROUND_ROW, lane=lane):
        with _round_step(repo, lane, StepName.CHANGES):
            changes = _fetch_filtered_changes(
                rows, schedule, store, current_time, repo=repo, poll=poll, cache=polls
            )

        def _read_newest_issue() -> int | None:
            with _round_step(repo, lane, StepName.NEWEST_ISSUE):
                return store.newest_issue_number()

        polled = replace(quiet, changes=changes, newest_issue=cache(_read_newest_issue))
        initially_due = {row.name: polled.is_due(row) for row in rows}
        if not any(initially_due.values()):
            return ()

        if dry_run:
            return _simulate_dry_run(rows, initially_due)

        ledger = failures or FailureLedger()
        with _round_step(repo, lane, StepName.COMMENT_STAMPS):
            comment_stamps = _person_comment_stamps(
                rows, initially_due, schedule, ledger, active_batch, repo, store
            )
        return _execute_due_rows(
            rows,
            initially_due,
            store,
            repo,
            base_data,
            remote_url,
            changes,
            active_batch,
            schedule_path,
            current_time,
            clone_dirname,
            ledger,
            lane,
            comment_stamps,
            cadences,
            subjects=subjects,
            after_row=after_row or _ignore_row,
        )


def repository_is_idle(store: RoadmapStore) -> bool:
    """Whether `store` holds no open issue and no open pull request (#3672)."""
    return not store.open_items() and not store.open_pulls()


def _waking_after(
    repo: str, wake: Callable[[str, tuple[str, str, str]], None] | None
) -> Callable[[str, JobOutcome], None] | None:
    """The `after_row` hook that wakes the lanes of refine when the alternatives check wrote the
    check of a P0 or a P1 item, or None when the lane has no `wake` (#9817)."""
    if wake is None:
        return None

    def after_row(row: str, outcome: JobOutcome) -> None:
        if outcome.checked_urgent:
            wake(repo, CONST_ROADMAP_URGENT_CHECKED_KEY)

    return after_row


def service_job(
    batch: TriggerBatch,
    *,
    table: Sequence[JobRow],
    lane: str,
    failures: FailureLedger | None = None,
    listing: IncrementalListing | None = None,
    polls: PollCache | None = None,
    idle: Callable[[str, bool], None] | None = None,
    wake: Callable[[str, tuple[str, str, str]], None] | None = None,
) -> None:
    """Service mode adapter that runs the due roadmap jobs of the lane `lane`, `table`, for a
    coalesced trigger batch, on the roadmap store of the batch's repository, counting its failed
    rounds in `failures`. `idle` receives whether the repository has no open work after the
    round (#3672); that read counts under the row `idle_check` (#6012). The clone rows work in
    the clone of the lane, `lanes/<lane>`, so no two lanes share a working tree (#5553). The store reads every issue through `listing` when one is
    given, else the whole listing. The store reads no repository file: a repository needs no
    roadmap configuration (ADR 0042). Before any row runs, `listing` drops the record of each
    number that a delivery of the batch says left the repository (`TriggerBatch.left`), with no
    GitHub read, so no row of the lane selects it (#7337). After a row whose outcome says that it
    checked a P0 or a P1 item, `wake` gets the repository and the internal key that makes refine
    due (#9817)."""
    from devops_cli.roadmap.stores import store as roadmap_store

    repo = batch.repo
    if listing is not None:
        for number in sorted(batch.left):
            listing.drop(repo, number)
            logger.warning(
                "#%d is no issue of %s now: a delivery says that it left. The lane %s leaves it "
                "out.",
                number,
                repo,
                lane,
            )
    store = roadmap_store.get_roadmap_store(repo, listing=listing)
    run_due_jobs(
        repo,
        store,
        batch=batch,
        table=table,
        clone_dirname=lane_clone_dirname(lane),
        failures=failures,
        lane=lane,
        polls=polls,
        after_row=_waking_after(repo, wake),
    )
    if idle is not None:
        with (
            step_scope(row=ROUND_ROW, lane=lane),
            _round_step(repo, lane, StepName.IDLE_CHECK),
            request_scope(row=CONST_GITHUB_REQUEST_ROW_IDLE_CHECK),
        ):
            idle(repo, repository_is_idle(store))


def service_jobs(
    state_dir: Path,
    lanes: Mapping[str, Sequence[str]] | None = None,
    idle: Callable[[str, bool], None] | None = None,
    failures: FailureLedger | None = None,
    waker: LaneWaker | None = None,
) -> Mapping[str, LaneJob]:
    """Each lane's job, which `devops serve --service` runs in one worker per lane of each
    repository (#1532): one lane for each row, unless `lanes`, else the setting `service.lanes`,
    puts rows into a shared lane (`service_lanes`, #5553). Every lane of every repository shares
    one ledger of failed rounds, kept in `state_dir`, so a restart keeps it (#2474): `failures`,
    else a ledger that reads its record now. A pod that waits for the Lease of the rows gives a
    ledger that reads its record when the pod takes the rows (#6058). The lane
    that holds `intake` reads every issue through the listing snapshot in `state_dir`, as the
    scoped intake of a delivery does (#3670); its rounds and the scoped updates run one at a time
    on its worker, so one writer keeps the snapshot of each repository. Each other lane has its
    own snapshot file, which only its worker writes (#4854). The lanes of a repository share one
    parsed snapshot in the process, so a lane parses and writes the listing only when it changed
    (#8211). Only the
    lane of `intake` reads the open work of the repository for `idle` after its round: each lane
    runs a round for each trigger, so one read gives the state that a read in each lane gave, at
    one request in place of one for each lane (#6012). With a `waker`, a lane wakes the lanes whose
    rows declare an internal key, after the row of the lane checked a P0 or a P1 item (#9817)."""
    groups = load_settings().service.lanes if lanes is None else lanes
    if failures is None:
        failures = FailureLedger(record=state_dir / CONST_SERVICE_FAILURES_FILENAME)
    cache = PollCache()
    jobs: dict[str, LaneJob] = {}
    specs = lane_specs(groups)

    def wake(repo: str, key: tuple[str, str, str]) -> None:
        if waker is not None:
            waker.wake(repo, key, routed_lanes(key, tuple(specs), groups))

    for lane, spec in specs.items():
        triage = any(row.name == _SCOPED_INTAKE.job for row in spec.table)
        jobs[lane] = partial(
            service_job,
            table=spec.table,
            lane=spec.name,
            failures=failures,
            listing=intake_listing(state_dir) if triage else lane_listing(state_dir, lane),
            polls=cache,
            idle=idle if triage else None,
            wake=wake if waker is not None else None,
        )
    return jobs


def _report_unremoved(function: Callable[..., Any], path: str, error: BaseException) -> None:
    """Log a path of a retired lane that the start of the Service could not remove."""
    logger.warning(MESSAGES.roadmap.run_lane_state_unremoved.format(path=path, error=error))


def retire_lane_state(
    state_dir: Path, repos: Sequence[str], lanes: Mapping[str, Sequence[str]] | None = None
) -> tuple[Path, ...]:
    """Remove the clones and the snapshots of the lanes that the Service does not run, and give
    the paths it removed (#5553): in the directory of each repository of `repos`, each clone
    under `lanes/` whose lane is not a lane of `lanes` (`service_lanes`) and the clones of the
    three earlier lanes; in `state_dir`, each snapshot directory `listing-<name>` whose lane is
    not a lane. They are caches: a lane clones again, and reads the whole listing once. A path
    that cannot be removed goes to the log, and the rest go on."""
    running = set(service_lanes(lanes))
    retired: list[Path] = []
    for repo in repos:
        repo_dir = _resolve_roadmap_repo_path(
            state_dir.parent, repo, CONST_ROADMAP_RUN_STATE_FILENAME, error_cls=GitOperationError
        ).parent
        lanes_dir = repo_dir / CONST_ROADMAP_RUN_LANES_DIRNAME
        clones = [repo_dir / name for name in CONST_ROADMAP_RUN_RETIRED_CLONE_DIRNAMES]
        if lanes_dir.is_dir():
            clones += [path for path in lanes_dir.iterdir() if path.name not in running]
        retired += [path for path in clones if path.is_dir()]
    retired += [path for lane, path in lane_snapshot_dirs(state_dir).items() if lane not in running]
    for path in retired:
        shutil.rmtree(path, onexc=_report_unremoved)
    return tuple(retired)


__all__ = [
    "DEFAULT_DUE_TABLE",
    "INTAKE_ROWS",
    "MODEL_ROWS",
    "NO_MODEL_ROWS",
    "SCOPED_UPDATES",
    "FailureLedger",
    "JobOutcome",
    "JobRow",
    "LaneSpec",
    "ScopedUpdate",
    "WebhookDelivery",
    "build_stub_table",
    "ensure_checkout",
    "identity_refused",
    "lane_clone_dirname",
    "lane_of_row",
    "lane_specs",
    "lanes_to_wake",
    "model_clone",
    "parse_due_tuple",
    "retire_lane_state",
    "routed_lanes",
    "run_due_jobs",
    "run_scoped_update",
    "scoped_update_of",
    "scoped_update_wakes_lanes",
    "service_job",
    "service_jobs",
    "service_lanes",
    "service_state_dir",
]
