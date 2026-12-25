"""Select and execute due weekly project reviews and on-demand version reviews (#4736)."""

from __future__ import annotations

import json
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE, CONST_GITHUB_CLONE_URL
from devops_cli.config.defaults import DEFAULT_PROJECT_REVIEW_LOOKBACK_DAYS
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.store.client import StoreClient
from devops_cli.store.kinds import resolve_content_kind
from devops_cli.store.ops import build_client_from_settings

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient

_WEEK = timedelta(days=7)


@dataclass(frozen=True)
class DueReview:
    """One complete ISO week of one repository that has no entry in the window index."""

    repo: str
    week_id: str
    start: datetime
    end: datetime


def _iso_monday(moment: datetime) -> datetime:
    utc = moment.astimezone(UTC)
    return (utc - timedelta(days=utc.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _first_monday_at_or_after(moment: datetime) -> datetime:
    """Return the earliest Monday 00:00 UTC at or after `moment` so scans stay within retention."""
    utc = moment.astimezone(UTC)
    monday = _iso_monday(utc)
    return monday if monday >= utc else monday + _WEEK


def _iso_week_id(monday: datetime) -> str:
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}"


def _parse_iso_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def read_window_index(
    repo: str,
    *,
    store_client: StoreClient,
    is_private: bool,
) -> list[dict[str, str]]:
    """Read `<owner>/<name>/index.json` from the public or private project-review bucket."""
    data_kind = "project-review-private" if is_private else "project-review"
    spec = resolve_content_kind(data_kind)
    owner, _, name = repo.partition("/")
    key = f"{spec.prefix}{owner}/{name}/index.json"
    if store_client.head_object(spec.bucket, key) is None:
        return []
    raw = json.loads(store_client.get_bytes(spec.bucket, key).decode("utf-8"))
    if not isinstance(raw, list):
        return []
    return [
        {str(k): str(v) for k, v in item.items()}
        for item in raw
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    ]


def _oldest_index_start(entries: Sequence[Mapping[str, Any]]) -> datetime | None:
    starts = [
        parsed
        for entry in entries
        if (parsed := _parse_iso_datetime(entry.get("start"))) is not None
    ]
    return min(starts) if starts else None


def _due_weeks_for_repo(
    repo: str,
    entries: Sequence[Mapping[str, Any]],
    *,
    now_utc: datetime,
    lookback_days: int,
    created_at: datetime | None = None,
) -> list[DueReview]:
    current_monday = _iso_monday(now_utc)
    default_bound = now_utc - timedelta(days=lookback_days)
    oldest = _oldest_index_start(entries)
    scan_bound = min(default_bound, oldest) if oldest is not None else default_bound
    present_ids = {str(entry["id"]) for entry in entries if entry.get("id")}

    cursor = _first_monday_at_or_after(scan_bound)
    due: list[DueReview] = []
    while cursor < current_monday:
        week_id = _iso_week_id(cursor)
        # A repository has no commit at the start of a week that GitHub made it in or after, so
        # that week cannot run (#10558).
        if week_id not in present_ids and (created_at is None or cursor >= created_at):
            due.append(DueReview(repo=repo, week_id=week_id, start=cursor, end=cursor + _WEEK))
        cursor += _WEEK
    return due


def select_due_weeks(
    repos: Sequence[str],
    *,
    now: datetime,
    read_index: Callable[[str], Sequence[Mapping[str, Any]]],
    limit: int | None = None,
    lookback_days: int = DEFAULT_PROJECT_REVIEW_LOOKBACK_DAYS,
    created_at: Callable[[str], datetime | None] = lambda _repo: None,
) -> list[DueReview]:
    """Select missing complete ISO weeks across `repos`, oldest first, capped at `limit`. A week
    that starts before `created_at(repo)` is not due."""
    now_utc = now.astimezone(UTC)
    due: list[DueReview] = []
    for repo in repos:
        entries = read_index(repo)
        due.extend(
            _due_weeks_for_repo(
                repo,
                entries,
                now_utc=now_utc,
                lookback_days=lookback_days,
                created_at=created_at(repo),
            )
        )
    due.sort(key=lambda item: (item.start, item.repo, item.week_id))
    return due[:limit] if limit is not None else due


def collect_due_reviews(
    *,
    repos: Sequence[str],
    now: datetime,
    settings: Settings | None = None,
    gh: GitHubClient | None = None,
    store_client: StoreClient | None = None,
    limit: int | None = None,
) -> list[DueReview]:
    """Read each repository's window index from the content store and select due weeks."""
    cfg = settings or load_settings()
    client_gh = gh or get_github_session().client
    client_store = store_client or build_client_from_settings(cfg)
    effective_limit = cfg.roadmap.project_review.due_limit if limit is None else limit

    created: dict[str, datetime | None] = {}

    def _read(repo: str) -> list[dict[str, str]]:
        from devops_cli.github.request_scope import request_scope

        with request_scope(repo=repo, row="project_review"):
            facts = client_gh.get_repo_facts(repo)
            created[repo] = facts.created_at
            return read_window_index(repo, store_client=client_store, is_private=facts.private)

    return select_due_weeks(
        repos,
        now=now,
        read_index=_read,
        limit=effective_limit,
        created_at=lambda repo: created.get(repo),
    )


def _clone_full_history(repo: str, dest: Path, *, timeout_seconds: int) -> Path:
    clone_dir = dest / "repo"
    url = CONST_GITHUB_CLONE_URL.format(repo=repo)
    argv = (BIN_GIT, "clone", url, str(clone_dir))
    proc = run_subprocess(argv, check=False, quiet=True, timeout=timeout_seconds)
    if proc.returncode != 0:
        reason = mask_secrets((proc.stderr or proc.stdout or "").strip())
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_due_clone_failed.format(repo=repo, reason=reason)
        )
    return clone_dir


def _run_review_subprocess(
    *,
    clone_dir: Path,
    repo: str,
    window_flag: str,
    window_value: str,
    timeout_seconds: int,
    publish: bool,
    replace: bool,
) -> None:
    # `-P` keeps the clone of the reviewed repository off `sys.path`, so no module of it takes
    # the place of a dependency (#9923).
    argv = [
        sys.executable,
        "-P",
        "-m",
        CONST_DEVOPS_CLI_ENTRY_MODULE,
        "roadmap",
        "review",
        "run",
        window_flag,
        window_value,
        "--repo",
        repo,
    ]
    if publish:
        argv.append("--publish")
    if replace:
        argv.append("--replace")
    # The child is devops-cli itself, and it needs each credential of the parent: the GitHub App
    # key, the model key and the store keys. An isolated environment drops them, so the child
    # asks gh for a token, and the pod has no gh login (#9956). The pod names its config in
    # `DEVOPS_CLI_CONFIG`, so the child reads no config file of the clone.
    proc = run_subprocess(
        argv,
        cwd=clone_dir,
        check=False,
        quiet=True,
        timeout=timeout_seconds,
        isolate_env=False,
    )
    if proc.returncode != 0:
        reason = mask_secrets((proc.stderr or proc.stdout or "").strip())
        raise RoadmapReviewError(
            MESSAGES.roadmap.review_due_run_failed.format(
                repo=repo, window=window_value, reason=reason
            )
        )


def execute_due_review(
    item: DueReview,
    *,
    timeout_seconds: int,
    publish: bool = True,
    replace: bool = True,
    clone_dir: Path | None = None,
) -> None:
    """Clone `item.repo` with full history (unless `clone_dir` is provided) and run the week."""
    if clone_dir is not None:
        _run_review_subprocess(
            clone_dir=clone_dir,
            repo=item.repo,
            window_flag="--week",
            window_value=item.week_id,
            timeout_seconds=timeout_seconds,
            publish=publish,
            replace=replace,
        )
        return
    with tempfile.TemporaryDirectory(prefix="devops-project-review-") as tmpdir:
        repo_dir = _clone_full_history(item.repo, Path(tmpdir), timeout_seconds=timeout_seconds)
        _run_review_subprocess(
            clone_dir=repo_dir,
            repo=item.repo,
            window_flag="--week",
            window_value=item.week_id,
            timeout_seconds=timeout_seconds,
            publish=publish,
            replace=replace,
        )


def execute_version_review(
    *,
    repo: str,
    window: str,
    timeout_seconds: int,
    publish: bool = True,
    replace: bool = True,
) -> None:
    """Clone `repo` with full history and tags and run the version window `A..B`."""
    with tempfile.TemporaryDirectory(prefix="devops-project-review-") as tmpdir:
        repo_dir = _clone_full_history(repo, Path(tmpdir), timeout_seconds=timeout_seconds)
        _run_review_subprocess(
            clone_dir=repo_dir,
            repo=repo,
            window_flag="--version",
            window_value=window,
            timeout_seconds=timeout_seconds,
            publish=publish,
            replace=replace,
        )


def planned_due_reviews(
    repos: Sequence[str],
    *,
    window: str | None = None,
    run: bool = False,
) -> list[PlannedRequest]:
    """Build dry-run planned requests for `devops roadmap review due` without network calls."""
    if window:
        target = repos[0] if repos else "<repo>"
        return [
            PlannedRequest(
                method="git",
                target=f"clone {target} (full history and tags)",
                argv=(BIN_GIT, "clone", CONST_GITHUB_CLONE_URL.format(repo=target), "<tmp>/repo"),
            ),
            PlannedRequest(
                method="devops",
                target=f"roadmap review run --version {window} --repo {target} --publish --replace",
                argv=(
                    "devops",
                    "roadmap",
                    "review",
                    "run",
                    "--version",
                    window,
                    "--repo",
                    target,
                    "--publish",
                    "--replace",
                ),
            ),
        ]
    plans: list[PlannedRequest] = []
    for repo in repos:
        plans.append(
            PlannedRequest(
                method="GET",
                target=f"store index.json for {repo} (project-review)",
            )
        )
    if run:
        plans.append(
            PlannedRequest(
                method="devops",
                target="clone due repositories and run up to due_limit reviews with --publish --replace",
            )
        )
    return plans


__all__ = [
    "DueReview",
    "collect_due_reviews",
    "execute_due_review",
    "execute_version_review",
    "planned_due_reviews",
    "read_window_index",
    "select_due_weeks",
]
