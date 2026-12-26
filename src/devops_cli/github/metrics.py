"""Project metrics and engineering velocity analytics subsystem.

Provides analysis and aggregations for:
- Release frequency and cadence (intervals in days between releases).
- Commits and merged pull requests per release.
- CI quality gate checks and workflow run pass rates.
- Roadmap Items counted by release, state, type and priority.
- Open issues grouped by taxonomy label (type, scope).
- OpenTelemetry instrumentation for Prometheus export and Grafana visualization.
"""

from __future__ import annotations

import datetime
import json
import logging
import math
import re
import subprocess
import threading
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import quote

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest

from cachetools import TTLCache
from pydantic import BaseModel, Field, TypeAdapter

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import (
    CONST_GITHUB_TRAFFIC_CACHE_SIZE,
    CONST_ROADMAP_TYPE_LABEL_PREFIX,
    CONST_VALKEY_ROADMAP_PREFIX,
    BrainStore,
)
from devops_cli.config.defaults import (
    DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES,
    DEFAULT_PROJECT_METRICS_RELEASE_LIMIT,
)
from devops_cli.config.settings import load_settings, setting_default
from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_worktree_root, get_repo_origin_name
from devops_cli.exceptions.git import (
    GitHubNotAnIssueError,
    GitHubOperationError,
    GitOperationError,
)
from devops_cli.github.client import GhCliClient, PullStatus
from devops_cli.github.error_classifier import is_gh_refused_by_token
from devops_cli.github.item_label_times import (
    ItemLabelTimesRecord,
    KeptItemLabelTimes,
    keep_item_label_times,
    read_item_label_times,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.roadmap.dependencies import items_with_open_dependency
from devops_cli.roadmap.explain import waits_behind_throttle
from devops_cli.roadmap.implement.implement import effort_filter
from devops_cli.roadmap.phase import (
    ACTIVE_PHASES,
    Phase,
    find_running_units,
    is_stalled,
)
from devops_cli.roadmap.phase import (
    phase as derive_phase,
)
from devops_cli.roadmap.phase import (
    phase_age as derive_phase_age,
)
from devops_cli.roadmap.stage.stage import STOP_THE_RUN, StageFilter, parse_filters
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.store import (
    Change,
    ChangeKind,
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    RoadmapStore,
    field_label,
)
from devops_cli.roadmap.stores.visibility import SWEEP_USER, configured_valkey_user
from devops_cli.telemetry.instruments import (
    PROJECT_COMMITS,
    PROJECT_ITEM_LABELS,
    PROJECT_ITEMS,
    PROJECT_PRS,
    PROJECT_STARS,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_CLONES_UNIQUES,
    PROJECT_TRAFFIC_PATHS,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_VIEWS,
    PROJECT_TRAFFIC_VIEWS_UNIQUES,
    ROADMAP_AGING_ITEMS,
    ROADMAP_CLAIM_AGE,
    ROADMAP_CLAIMS,
    ROADMAP_ITEM_AGE,
    ROADMAP_ITEMS,
    ROADMAP_OLDEST_ITEM,
    ROADMAP_PARKED_ITEMS,
    ROADMAP_STALLED_ITEMS,
    emit,
)
from devops_cli.valkey.tiered import TieredMapping

METRICS_ROW_GITHUB_REQUEST_BUDGET: Final[int] = 4
"""The GitHub requests that one metrics-row round may send for one page of each listing, so a
new read or an extra page fails the offline test (#3794, #3941)."""

logger = logging.getLogger(__name__)

_PR_NUMBER_RE = re.compile(r"\(#(\d+)\)")
_CLOSING_REF_RE = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)", re.IGNORECASE
)
"""A closing keyword of GitHub and the issue it closes, as a commit footer writes it."""


class ReleaseCadenceMetric(BaseModel):
    """Metrics tracking velocity, cadence, and volume for a single release."""

    tag: str
    published_at: str
    days_since_prev: float = 0.0
    commit_count: int = 0
    pr_count: int = 0


class WorkflowRunMetric(BaseModel):
    """Metrics tracking CI workflow runs and pass rate."""

    workflow: str
    total_runs: int = 0
    passed: int = 0
    failed: int = 0
    other: int = 0
    pass_rate: float = 100.0


class MilestoneMetric(BaseModel):
    """Metrics tracking items and completion status per milestone."""

    milestone: str
    state: str = "open"
    open_items: int = 0
    closed_items: int = 0
    total_items: int = 0
    completion_rate: float = 0.0


class ItemCountMetric(BaseModel):
    """The roadmap Items that share a release, a state, a type and a priority.

    A value is empty when the Item has none: no release closed it, or it has no `type/*` label.
    Every Item holds a Priority.
    """

    release: str = ""
    state: str
    type: str = ""
    priority: str = ""
    count: int

    def labels(self) -> dict[str, str]:
        """The labels of this count on the `PROJECT_ITEMS` gauge."""
        return {label: getattr(self, label) for label in PROJECT_ITEM_LABELS}


class LabelTaxonomyMetric(BaseModel):
    """Metrics tracking items categorized by taxonomy label."""

    category: str
    label: str
    count: int = 0


class TrafficReferrerMetric(BaseModel):
    """Metrics tracking traffic referral sources."""

    referrer: str
    count: int = 0
    uniques: int = 0


class TrafficPathMetric(BaseModel):
    """Metrics tracking popular content paths."""

    path: str
    title: str = ""
    count: int = 0
    uniques: int = 0


class TrafficSummaryMetric(BaseModel):
    """Consolidated GitHub repository traffic and engagement analytics.

    `traffic_collected` is false when the process did not ask for the views, clones, referrers
    and paths, because its token cannot read them: the totals then hold 0 and mean "unknown"
    (#2752). `repo_id` is the id that GitHub gives the repository, which names it in the list of
    App webhook deliveries, or 0 when the read of the repository gave no answer (#4118)."""

    traffic_collected: bool = True
    views_count: int = 0
    views_uniques: int = 0
    clones_count: int = 0
    clones_uniques: int = 0
    stars: int = 0
    forks: int = 0
    open_issues: int = 0
    repo_id: int = 0
    referrers: list[TrafficReferrerMetric] = Field(default_factory=list)
    paths: list[TrafficPathMetric] = Field(default_factory=list)


class ItemAgeMetric(BaseModel):
    """The age of the oldest open roadmap Item in one pipeline phase (#2919, #5495).

    `number` is the issue of that Item. A phase with no Item has the number 0 and the age 0.
    """

    phase: str
    number: int = 0
    age_seconds: float = 0.0


class ItemPhaseMetric(BaseModel):
    """The item count, stalled count, parked count and aging count for one pipeline phase
    (#5495, #9202, #9702)."""

    phase: str
    count: int = 0
    stalled_count: int = 0
    parked_count: int = 0
    aging_count: int | None = None


_AGING_WINDOW_DAYS: Final[int] = 7


def nearest_rank_percentile(values: Sequence[float], percentile: int) -> float | None:
    """Nearest-rank `percentile` (1..100) of `values`, or None when `values` is empty (#9702)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (percentile * len(ordered) + 99) // 100
    return ordered[rank - 1]


def _is_aging(item: Item, now: datetime.datetime, aging_p85_seconds: float | None) -> bool:
    """Whether an open `item` is older than the 7-day completed-issue lead time p85 (#9702)."""
    return (
        aging_p85_seconds is not None
        and item.created_at is not None
        and _age_seconds(now, item.created_at) > aging_p85_seconds
    )


def _completed_issue_lead_time_p85_seconds(
    all_items: Iterable[Item], now: datetime.datetime
) -> float | None:
    """The 85th percentile lead time in seconds of issues closed as completed in the last 7 days,
    or None when the window holds no completed issue (#9702)."""
    window_start = now - datetime.timedelta(days=_AGING_WINDOW_DAYS)
    lead_times = [
        _age_seconds(item.closed_at, item.created_at)
        for item in all_items
        if item.state is GitHubState.CLOSED
        and item.state_reason == CloseReason.COMPLETED
        and item.created_at is not None
        and item.closed_at is not None
        and window_start < item.closed_at <= now
    ]
    return nearest_rank_percentile(lead_times, 85)


class ProjectMetricsReport(BaseModel):
    """Consolidated project engineering metrics report."""

    repo: str
    generated_at: str
    total_releases: int = 0
    average_cadence_days: float = 0.0
    releases: list[ReleaseCadenceMetric] = Field(default_factory=list)
    workflow_runs: list[WorkflowRunMetric] = Field(default_factory=list)
    milestones: list[MilestoneMetric] = Field(default_factory=list)
    items: list[ItemCountMetric] = Field(default_factory=list)
    taxonomy_labels: list[LabelTaxonomyMetric] = Field(default_factory=list)
    traffic: TrafficSummaryMetric = Field(default_factory=TrafficSummaryMetric)
    # The age of the oldest Item of each phase. Empty when the report did not read the label events.
    item_ages: list[ItemAgeMetric] = Field(default_factory=list)
    # The item count, stalled count and parked count of each phase, or None when label events
    # were not read or failed (#5495, #9202, #10259).
    item_phases: list[ItemPhaseMetric] | None = None
    # The age of the oldest claim, or None when the report did not read the label events.
    claim_age_seconds: float | None = None
    # The open items of each claimant kind, or empty when the report did not read the items
    # (#4579).
    claims: dict[str, int] = Field(default_factory=dict)


def parse_tag_datetime(date_str: str) -> datetime.datetime:
    """Parse git or ISO date string into UTC datetime object."""
    cleaned = date_str.strip()
    try:
        dt = datetime.datetime.fromisoformat(cleaned)
        return dt.astimezone(datetime.UTC)
    except ValueError:
        return datetime.datetime.now(datetime.UTC)


def _git_output(root: Path, *args: str, timeout: float) -> str | None:
    """The standard output of a local read of `git` in `root`, through the process seam, or None
    when git is missing, fails or runs out of time; the warning gives the cause, and the seam's
    error names a missing program (#1538) or a missing folder `root` (#11129)."""
    try:
        done = run_subprocess(
            [BIN_GIT, *args], cwd=root, timeout=timeout, local_read=True, quiet=True
        )
    except subprocess.TimeoutExpired as err:
        logger.warning("git %s timed out: %s", args[0], err)
        return None
    if done.returncode != 0:
        logger.warning("git %s failed: %s", args[0], done.stderr.strip())
        return None
    return done.stdout


def get_git_tag_entries(root: Path) -> list[tuple[str, datetime.datetime]]:
    """Return release git tags sorted chronologically by creation date. The name has no prefix:
    `%(refname:short)` writes `tags/<name>` for a tag whose name a branch has too (#9290)."""
    output = _git_output(
        root, "tag", "-l", "v*", "--format=%(refname:lstrip=2)|%(creatordate:iso8601)", timeout=15
    )
    if output is None:
        return []

    entries: list[tuple[str, datetime.datetime]] = []
    for line in output.splitlines():
        if "|" not in line:
            continue
        tag, raw_date = line.split("|", 1)
        tag = tag.strip()
        if not tag:
            continue
        entries.append((tag, parse_tag_datetime(raw_date)))

    entries.sort(key=lambda pair: pair[1])
    return entries


def count_bullet_commits(body: str) -> int:
    """Count bulleted commit items embedded within a squash merge commit message."""
    bullets = [
        line.strip()
        for line in body.splitlines()
        if line.strip().startswith("* ") and len(line.strip()) > 4
    ]
    return len(bullets)


def extract_commits_and_prs(root: Path, prev_tag: str | None, tag: str) -> tuple[int, int]:
    """Calculate commits count and merged pull requests count between two tags."""
    rev_range = f"{prev_tag}..{tag}" if prev_tag else tag
    count = _git_output(root, "rev-list", "--count", rev_range, timeout=10)
    try:
        commit_count = int(count.strip() or "0") if count is not None else 1
    except ValueError:
        commit_count = 1
    body = _git_output(root, "log", "--pretty=format:%s%n%b", rev_range, timeout=15) or ""

    bullet_count = count_bullet_commits(body)
    effective_commits = max(commit_count, bullet_count)
    prs = set(_PR_NUMBER_RE.findall(body))
    return effective_commits, len(prs)


_HISTORY_FORMAT: Final[str] = "--format=%H%x00%P%x00%D%x00%B%x1e"
"""One record of the history of `get_item_releases`: the hash, the parents, the decorations and the
message of a commit. The NUL byte and the record separator cannot occur in a commit message."""
_HISTORY_TIMEOUT_SECONDS: Final[int] = 30
_TAG_DECORATION_PREFIX: Final[str] = "tag: "


def _tag_commits(
    records: Mapping[str, tuple[list[str], list[int]]], tagged: Mapping[str, list[str]]
) -> dict[str, str]:
    """The commit of each `v*` tag, from the decorations of the history."""
    return {tag: commit for commit, tags in tagged.items() for tag in tags if commit in records}


def get_item_releases(
    root: Path, tag_entries: Sequence[tuple[str, datetime.datetime]] | None = None
) -> dict[int, str]:
    """The first `v*` tag whose commits close each issue with a closing keyword (#2702).

    release-please copies the `Closes #<issue>` footer of each squash commit into the release
    commit of the tag, so the history of the git repository at `root` gives the release of each
    closed issue with no GitHub call. One `git log` reads the commits that every `v*` tag reaches,
    with their parents (#9195). Then the tags, in the order of their creation, each take the
    commits that they reach and no earlier tag reached, as the range between two tags gave them,
    and the closing references of those commits belong to the tag. A commit that no tag reaches
    releases no issue. `tag_entries` is the list of `get_git_tag_entries`, when the caller has it.
    """
    entries = get_git_tag_entries(root) if tag_entries is None else list(tag_entries)
    if not entries:
        return {}
    made_at = {tag: index for index, (tag, _) in enumerate(entries)}
    output = _git_output(
        root,
        "log",
        "--decorate-refs=refs/tags/v*",
        "--tags=v*",
        _HISTORY_FORMAT,
        timeout=_HISTORY_TIMEOUT_SECONDS,
    )
    records: dict[str, tuple[list[str], list[int]]] = {}
    tagged: dict[str, list[str]] = {}
    for record in (output or "").split("\x1e"):
        parts = record.lstrip("\n").split("\x00", 3)
        if len(parts) != 4:
            continue
        commit, raw_parents, refs, body = parts
        records[commit] = (
            raw_parents.split(),
            [int(number) for number in _CLOSING_REF_RE.findall(body)],
        )
        # A name of a ref holds no space, so ", " ends one decoration and a comma may be in a name.
        tags = [
            ref.strip().removeprefix(_TAG_DECORATION_PREFIX)
            for ref in refs.split(", ")
            if ref.strip().startswith(_TAG_DECORATION_PREFIX)
        ]
        tagged[commit] = [tag for tag in tags if tag in made_at]

    releases: dict[int, str] = {}
    reached: set[str] = set()
    for tag, commit in sorted(_tag_commits(records, tagged).items(), key=lambda t: made_at[t[0]]):
        stack = [commit]
        while stack:
            current = stack.pop()
            if current in reached or current not in records:
                continue
            reached.add(current)
            parents, numbers = records[current]
            for number in numbers:
                releases.setdefault(number, tag)
            stack.extend(parents)
    return releases


def get_release_cadence_metrics(
    root: Path,
    limit: int = 10,
    tag_entries: Sequence[tuple[str, datetime.datetime]] | None = None,
) -> list[ReleaseCadenceMetric]:
    """Compute release frequency, interval cadence, and PR counts across releases.

    The walk reads git only for the newest `limit` tags: the tag before them gives its name and
    its date, and nothing else (#9195). `tag_entries` is the list of `get_git_tag_entries`, when
    the caller has it."""
    entries = get_git_tag_entries(root) if tag_entries is None else list(tag_entries)
    if not entries:
        return []

    first_kept = max(0, len(entries) - limit) if limit > 0 else 0
    metrics: list[ReleaseCadenceMetric] = []
    for idx in range(first_kept, len(entries)):
        tag, dt = entries[idx]
        prev_dt = entries[idx - 1][1] if idx > 0 else dt
        prev_tag = entries[idx - 1][0] if idx > 0 else None
        interval_days = round((dt - prev_dt).total_seconds() / 86400.0, 1) if idx > 0 else 0.0
        commits, prs = extract_commits_and_prs(root, prev_tag, tag)
        metrics.append(
            ReleaseCadenceMetric(
                tag=tag,
                published_at=dt.strftime("%Y-%m-%d"),
                days_since_prev=interval_days,
                commit_count=commits,
                pr_count=prs,
            )
        )

    # Return latest releases first
    return list(reversed(metrics))


def calculate_pass_rate(passed: int, failed: int) -> float:
    """Calculate pass rate percentage bounded between 0 and 100."""
    total = passed + failed
    if total <= 0:
        return 100.0
    return round((passed / total) * 100.0, 1)


def classify_workflow_conclusion(
    conclusion: str,
) -> tuple[int, int, int]:
    """Map workflow run conclusion to (passed, failed, other) deltas."""
    if conclusion == "success":
        return 1, 0, 0
    if conclusion in ("failure", "timed_out", "startup_failure"):
        return 0, 1, 0
    return 0, 0, 1


def get_ci_workflow_metrics(
    repo: str, limit: int = 50, session: GitHubSession | None = None
) -> list[WorkflowRunMetric]:
    """Collect CI workflow runs and calculate pass/fail rates per workflow."""
    active_session = session if session is not None else get_github_session()
    endpoint = f"/repos/{quote(repo, safe='/')}/actions/runs?per_page={min(limit, 100)}"
    try:
        data = active_session.rest("GET", endpoint)
    except Exception as err:  # noqa: BLE001
        logger.warning("Failed to query GitHub Actions runs for %s: %s", repo, err)
        return []

    runs = data.get("workflow_runs", []) if isinstance(data, dict) else []
    aggregates: dict[str, dict[str, int]] = {}

    for run in runs:
        name = run.get("name") or "Workflow"
        conclusion = str(run.get("conclusion") or "").lower()
        passed_delta, failed_delta, other_delta = classify_workflow_conclusion(conclusion)

        if name not in aggregates:
            aggregates[name] = {"total": 0, "passed": 0, "failed": 0, "other": 0}

        entry = aggregates[name]
        entry["total"] += 1
        entry["passed"] += passed_delta
        entry["failed"] += failed_delta
        entry["other"] += other_delta

    results: list[WorkflowRunMetric] = []
    for name, stats in aggregates.items():
        results.append(
            WorkflowRunMetric(
                workflow=name,
                total_runs=stats["total"],
                passed=stats["passed"],
                failed=stats["failed"],
                other=stats["other"],
                pass_rate=calculate_pass_rate(stats["passed"], stats["failed"]),
            )
        )

    results.sort(key=lambda item: item.total_runs, reverse=True)
    return results


def build_milestone_metric(raw: dict[str, Any]) -> MilestoneMetric:
    """Transform raw GitHub milestone payload into MilestoneMetric model."""
    title = str(raw.get("title", ""))
    state = str(raw.get("state", "open"))
    open_c = int(raw.get("open_issues", 0))
    closed_c = int(raw.get("closed_issues", 0))
    total = open_c + closed_c
    if total > 0:
        completion = round((closed_c / total) * 100.0, 1)
    elif state == "closed":
        completion = 100.0
    else:
        completion = 0.0

    return MilestoneMetric(
        milestone=title,
        state=state,
        open_items=open_c,
        closed_items=closed_c,
        total_items=total,
        completion_rate=completion,
    )


def get_milestone_metrics(
    repo: str, milestone_filter: str | None = None, session: GitHubSession | None = None
) -> list[MilestoneMetric]:
    """Query milestones and calculate item counts and completion percentages."""
    active_session = session if session is not None else get_github_session()
    endpoint = f"/repos/{quote(repo, safe='/')}/milestones?state=all&per_page=100"
    try:
        payload = active_session.rest("GET", endpoint)
    except Exception as err:  # noqa: BLE001
        logger.warning("Failed to query milestones for %s: %s", repo, err)
        return []

    if not isinstance(payload, list):
        return []

    metrics: list[MilestoneMetric] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        m = build_milestone_metric(item)
        if milestone_filter and m.milestone != milestone_filter:
            continue
        metrics.append(m)

    metrics.sort(key=lambda m: m.milestone)
    return metrics


def _item_type(labels: Iterable[str]) -> str:
    """The `type/*` label of an item without its prefix, or empty when it has none."""
    return next(
        (
            label.removeprefix(CONST_ROADMAP_TYPE_LABEL_PREFIX)
            for label in labels
            if label.startswith(CONST_ROADMAP_TYPE_LABEL_PREFIX)
        ),
        "",
    )


def get_item_metrics(
    store: RoadmapStore,
    releases: Mapping[int, str] | None = None,
    milestone_filter: str | None = None,
) -> list[ItemCountMetric]:
    """Count the Items of `store`, open and closed, by release, state, type and priority
    (#2263, #2702): the issues that hold a `priority/*` label. `releases` maps an issue number
    to the tag that closed it (`get_item_releases`); an open Item has no release. Raises when
    the issues cannot be read, so a failed read is no empty roadmap."""
    released = releases or {}
    counts = Counter(
        (
            released.get(item.number, "") if item.state is GitHubState.CLOSED else "",
            item.state.value,
            _item_type(item.labels),
            item.priority or "",
        )
        for item in store.items()
        if milestone_filter is None or item.milestone == milestone_filter
    )
    return [
        ItemCountMetric(release=release, state=state, type=kind, priority=priority, count=count)
        for (release, state, kind, priority), count in sorted(counts.items())
    ]


_LabelTimes = dict[str, datetime.datetime]
"""The time each label of an Item was set, by label name."""
_MAX_ITEM_AGE_READS_PER_ROUND: Final[int] = 20
"""The most label-event reads that one metrics-row round sends for the open Items of a repository.
The Items that the cap defers keep their entry and wait for a later round (#3634)."""


def _utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _labeled_since(changes: Iterable[Change]) -> _LabelTimes:
    """The time each label was set last: its last labeled change, unless an unlabeled change of
    the same label followed it (#2919)."""
    since: _LabelTimes = {}
    for change in changes:
        if change.label is None:
            continue
        if change.kind is ChangeKind.LABELED:
            since[change.label] = change.at
        elif change.kind is ChangeKind.UNLABELED:
            since.pop(change.label, None)
    return since


def _entry_matches(item: Item, entry: KeptItemLabelTimes | None) -> bool:
    """Whether `entry` holds the label times of `item` at its current `updated_at` (#3634)."""
    return entry is not None and item.updated_at is not None and entry.updated_at == item.updated_at


def _last_read(item: Item, record: ItemLabelTimesRecord) -> float:
    """The `updated_at` that the entry of `item` holds, in epoch seconds, or minus infinity when
    the record holds no time of it: the order in which a round reads the Items (#3634)."""
    entry = record.items.get(item.number)
    if entry is None or entry.updated_at is None:
        return -math.inf
    return entry.updated_at.timestamp()


def _items_to_read(items: list[Item], record: ItemLabelTimesRecord) -> list[Item]:
    """The Items whose label events a round reads, at most `_MAX_ITEM_AGE_READS_PER_ROUND`, the
    oldest entry first: the Items that the record does not hold, then the Items whose `updated_at`
    moved, by the `updated_at` that their entry holds. An Item that the cap defers keeps its older
    entry, so in the next round it comes before the Items that this round reads, and Items that
    move in each round do not keep it out of the reads (#3634)."""
    stale = [item for item in items if not _entry_matches(item, record.items.get(item.number))]
    return sorted(stale, key=lambda item: _last_read(item, record))[:_MAX_ITEM_AGE_READS_PER_ROUND]


def _read_label_times(store: RoadmapStore, item: Item) -> _LabelTimes | None:
    """Read label times for `item`, or None when `item` left the repository (#7363)."""
    try:
        return _labeled_since(store.label_changes(item.number))
    except GitHubNotAnIssueError as gone:
        gone.require_issue(item.number)
        return None


def _label_times(
    store: RoadmapStore,
    items: list[Item],
    record: ItemLabelTimesRecord | None,
) -> tuple[dict[int, _LabelTimes], ItemLabelTimesRecord | None]:
    """The label times of each Item of `items`, and the record that a later round reads.

    A round with no `record` reads the label events of every Item and keeps none. With a record,
    an Item whose entry holds its current `updated_at` reuses the times of that entry. The round
    reads the other Items in the order of `_items_to_read`, at most
    `_MAX_ITEM_AGE_READS_PER_ROUND` of them. An Item that the cap defers keeps the times of its
    entry, an Item with no entry that the cap defers has no times in this round, and an Item that
    left the open list leaves the record (#3634).
    """
    if record is None:
        unrecorded = {
            item.number: lt for item in items if (lt := _read_label_times(store, item)) is not None
        }
        return unrecorded, None
    read_times = {
        item.number: lt
        for item in _items_to_read(items, record)
        if (lt := _read_label_times(store, item)) is not None
    }
    times: dict[int, _LabelTimes] = {}
    kept: dict[int, KeptItemLabelTimes] = {}
    for item in items:
        entry = record.items.get(item.number)
        if item.number in read_times:
            entry = KeptItemLabelTimes(
                updated_at=item.updated_at,
                times=read_times[item.number],
            )
        if entry is not None:
            kept[item.number] = entry
            times[item.number] = entry.times
    return times, ItemLabelTimesRecord(items=kept)


def _age_seconds(now: datetime.datetime, since: datetime.datetime) -> float:
    return max(0.0, (now - since).total_seconds())


def _labeled_at(item: Item, label: str, times: _LabelTimes) -> datetime.datetime | None:
    """When `label` was set on `item`, or None with a warning when its history holds no labeled
    event: that item then has no age this round (#2919)."""
    since = times.get(label)
    if since is None:
        logger.warning(
            "No labeled event of %s on #%d; no age is sent for it this round.", label, item.number
        )
    return since


def _phase_age_metric(
    phase_name: str,
    found: tuple[float, int] | None,
) -> ItemAgeMetric:
    """The age point of one phase: its oldest Item, or 0 and 0 when no Item is in it (#5495)."""
    if found is None:
        return ItemAgeMetric(phase=phase_name)
    age_seconds, number = found
    return ItemAgeMetric(phase=phase_name, number=number, age_seconds=age_seconds)


_PARKABLE_PHASES: Final[frozenset[str]] = frozenset({Phase.READY.value, Phase.PLANNED.value})
"""The phases whose Items a row can move: the stage row takes Ready Items and the implement row
takes Ready and Planned Items. An Item of another phase is never parked (#9202)."""


def _is_parked(
    item: Item, item_phase: str, stage_filter: StageFilter, implement_filter: StageFilter
) -> bool:
    """Whether an open Ready or Planned Item is parked: neither the stage filter nor the
    implement filter selects it, so no row can move it (#9202). `implement_filter` names the effort
    set of the implement row, so a Planned Item of another effort or of none is parked (#10047)."""
    return item_phase in _PARKABLE_PHASES and not (
        stage_filter.matches(item) or implement_filter.matches(item)
    )


def _drafted_pulls(store: RoadmapStore, items: Iterable[Item]) -> dict[int, PullStatus] | None:
    """The draft state of the pull request of each drafted delivery in `items`, by its number
    (#6559). The record cannot say whether such a pull request is still a draft: the watch row or
    the plan path marks it ready, and the review step makes it a draft again. One listing of the
    open pull requests gives all of them, and with no drafted delivery the round reads nothing. A
    pull request that is not open gives no state, so its item keeps the phase of its record."""
    wanted: set[int] = set()
    for item in items:
        pull = item.job_record.get(ImplementRecordKey.PR) or ""
        if item.job_record.get(ImplementRecordKey.RESULT) == ImplementResult.DRAFTED and (
            pull.isdecimal()
        ):
            wanted.add(int(pull))
    if not wanted:
        return None
    return {
        listed.number: PullStatus(state="open", draft=listed.draft)
        for listed in store.open_pulls()
        if listed.number in wanted
    }


def _stall_rules(stall_hours: int | None) -> tuple[int, StageFilter, StageFilter]:
    """The stall hours and the stage and implement filters that decide whether an item is stalled
    or parked. The metric and the list of `stalled_items` read them here, so they agree (#10590)."""
    settings = load_settings()
    hours = (
        stall_hours
        if stall_hours is not None
        else getattr(
            getattr(settings.roadmap, "stall", None),
            "hours",
            int(setting_default("roadmap.stall.hours")),
        )
    )
    stage_filter = parse_filters((), settings.roadmap.stage.filter)
    implement_filter = effort_filter(
        parse_filters((), settings.roadmap.implement.filter), settings.roadmap.implement.effort
    )
    return hours, stage_filter, implement_filter


_PARKED: Final[str] = "parked"
_STALLED: Final[str] = "stalled"


def _throttled_items(
    store: RoadmapStore,
    repo: str,
    items: list[Item],
    *,
    source: Path | None,
    pulls: Mapping[int, PullStatus] | None,
    running_units: Collection[int] | None,
    stage_filter: StageFilter,
    implement_filter: StageFilter,
    now: datetime.datetime,
) -> frozenset[int]:
    """The numbers of `items` that wait behind the stage or implement limit (#10771).

    The check is the one of `devops roadmap explain`: the stage and implement selection. With no
    `source`, there is no clone to select from, so no item waits behind the throttle.
    """
    if source is None:
        return frozenset()
    return waits_behind_throttle(
        store,
        repo=repo,
        source=source,
        items=items,
        stage_filters=stage_filter,
        implement_filters=implement_filter,
        pulls=pulls,
        running_units=running_units or (),
        now=now,
    )


def _stall_state(
    item: Item,
    item_phase: str,
    *,
    stage_filter: StageFilter,
    implement_filter: StageFilter,
    throttled: Collection[int],
    open_dependencies: Collection[int],
    running_units: Collection[int] | None,
    stall_hours: int,
    times: Mapping[int, _LabelTimes],
    pulls: Mapping[int, PullStatus] | None,
    now: datetime.datetime,
) -> str:
    """Whether `item` is `parked`, `stalled` or neither (""). The metric and the list of
    `stalled_items` both call this one check, so their counts agree (#10590, #10771, #10259). An
    item that waits behind the stage or implement throttle or on an open dependency is neither
    parked nor stalled."""
    if _is_parked(item, item_phase, stage_filter, implement_filter):
        return _PARKED
    if is_stalled(
        item,
        running_units=running_units,
        stall_hours=stall_hours,
        times=times,
        pulls=pulls,
        now=now,
        waits_for_throttle=item.number in throttled,
        has_open_dependency=item.number in open_dependencies,
    ):
        return _STALLED
    return ""


@dataclass(frozen=True)
class StalledItem:
    """An open item that the metric `devops_cli_roadmap_stalled_items` counts (#10590): its phase,
    the seconds of its phase age, and the filters that select it, which is why it is not parked."""

    item: Item
    phase: str
    age_seconds: float
    selected_by: tuple[str, ...]


def stalled_items(
    store: RoadmapStore,
    repo: str,
    clock: Callable[[], datetime.datetime],
    *,
    pulls: Mapping[int, PullStatus] | None = None,
    running_units: Collection[int] | None = None,
    stall_hours: int | None = None,
    source: Path | None = None,
) -> list[StalledItem]:
    """The open items that `get_item_age_metrics` counts as stalled, oldest first (#10590). The
    check is the one of the metric: not parked, and `is_stalled`. It reads the label events of
    each open item, with no record. Raises when they cannot be read.

    With `source`, the clone of the repository, an item that waits behind the stage or implement
    throttle is not stalled (#10771)."""
    now = clock()
    items = [item for item in store.items() if item.state is GitHubState.OPEN]
    if pulls is None:
        pulls = _drafted_pulls(store, items)
    times, _ = _label_times(store, items, None)
    hours, stage_filter, implement_filter = _stall_rules(stall_hours)
    units = running_units if running_units is not None else find_running_units(repo)
    throttled = _throttled_items(
        store,
        repo,
        items,
        source=source,
        pulls=pulls,
        running_units=units,
        stage_filter=stage_filter,
        implement_filter=implement_filter,
        now=now,
    )
    open_dependencies = items_with_open_dependency(store, items)
    found: list[StalledItem] = []
    for item in items:
        phase = derive_phase(item, pulls=pulls).value
        if (
            _stall_state(
                item,
                phase,
                stage_filter=stage_filter,
                implement_filter=implement_filter,
                throttled=throttled,
                open_dependencies=open_dependencies,
                running_units=units,
                stall_hours=hours,
                times=times,
                pulls=pulls,
                now=now,
            )
            != _STALLED
        ):
            continue
        selected = tuple(
            name
            for name, rule in (("stage", stage_filter), ("implement", implement_filter))
            if rule.matches(item)
        )
        age = derive_phase_age(item, times=times, pulls=pulls, now=now)
        found.append(StalledItem(item, phase, age, selected))
    return sorted(found, key=lambda stalled: (-stalled.age_seconds, stalled.item.number))


def get_item_age_metrics(
    store: RoadmapStore,
    repo: str,
    clock: Callable[[], datetime.datetime],
    *,
    pulls: Mapping[int, PullStatus] | None = None,
    running_units: Collection[int] | None = None,
    stall_hours: int | None = None,
    label_times_record: Path | None = None,
    source: Path | None = None,
) -> tuple[list[ItemAgeMetric], float, list[ItemPhaseMetric], dict[str, int]]:
    """The age of the oldest open roadmap Item in each pipeline phase, with its number, the age
    of the oldest claim, the item, stalled and parked counts of each phase, and the open items of
    each claimant kind, all at the time `clock` gives (#2919, #4579, #5495, #9202).

    The phase age of an Item is the clock minus the time of the event that set its phase. The
    store gives that time through `label_changes` or record timestamps. Raises when the label
    events of an Item cannot be read.

    A Ready or Planned Item that neither the stage filter nor the implement filter of the settings
    selects is parked: no row can move it, so it is not stalled (#9202). The implement filter holds
    the effort set `roadmap.implement.effort`, as the passes of the implement row do: an Item of
    another effort, or of none, is parked unless the stage filter selects it (#10047).

    With `label_times_record`, the round keeps the `updated_at` and the label times of each open
    Item in that file, reads no label events of an Item whose entry holds its current `updated_at`,
    and reads the label events of at most `_MAX_ITEM_AGE_READS_PER_ROUND` Items (#3634). With no
    path it reads every Item and keeps no record.

    With no `pulls`, the round reads the draft state of each drafted delivery from one listing of
    the open pull requests (`_drafted_pulls`, #6559).

    With `source`, the clone of the repository, an Item that waits behind the stage or implement
    throttle is not stalled (#10771).
    """
    now = clock()
    all_items = list(store.items())
    items = [item for item in all_items if item.state is GitHubState.OPEN]
    aging_p85_seconds = _completed_issue_lead_time_p85_seconds(all_items, now)
    if pulls is None:
        pulls = _drafted_pulls(store, items)
    held = read_item_label_times(label_times_record) if label_times_record is not None else None
    times, record = _label_times(store, items, held)
    hours, stage_filter, implement_filter = _stall_rules(stall_hours)
    units = running_units if running_units is not None else find_running_units(repo)
    throttled = _throttled_items(
        store,
        repo,
        items,
        source=source,
        pulls=pulls,
        running_units=units,
        stage_filter=stage_filter,
        implement_filter=implement_filter,
        now=now,
    )
    open_dependencies = items_with_open_dependency(store, items)

    oldest: dict[str, tuple[float, int]] = {}
    counts: dict[str, int] = {p.value: 0 for p in ACTIVE_PHASES}
    stalled_counts: dict[str, int] = {p.value: 0 for p in ACTIVE_PHASES}
    parked_counts: dict[str, int] = {p.value: 0 for p in ACTIVE_PHASES}
    aging_counts: dict[str, int] = {p.value: 0 for p in ACTIVE_PHASES}
    claims: list[datetime.datetime] = []

    for item in items:
        item_phase = derive_phase(item, pulls=pulls).value
        counts[item_phase] = counts.get(item_phase, 0) + 1
        aging_counts[item_phase] = aging_counts.get(item_phase, 0) + int(
            _is_aging(item, now, aging_p85_seconds)
        )
        age = derive_phase_age(item, times=times, pulls=pulls, now=now)
        state = _stall_state(
            item,
            item_phase,
            stage_filter=stage_filter,
            implement_filter=implement_filter,
            throttled=throttled,
            open_dependencies=open_dependencies,
            running_units=units,
            stall_hours=hours,
            times=times,
            pulls=pulls,
            now=now,
        )
        if state == _PARKED:
            parked_counts[item_phase] = parked_counts.get(item_phase, 0) + 1
        elif state == _STALLED:
            stalled_counts[item_phase] = stalled_counts.get(item_phase, 0) + 1

        if item_phase in oldest:
            prev_age, prev_num = oldest[item_phase]
            if age > prev_age or (age == prev_age and item.number < prev_num):
                oldest[item_phase] = (age, item.number)
        else:
            oldest[item_phase] = (age, item.number)

        if item.owner is not None and item.number in times:
            since = _labeled_at(item, field_label(ItemField.OWNER, item.owner), times[item.number])
            if since is not None:
                claims.append(since)

    item_ages = [_phase_age_metric(p.value, oldest.get(p.value)) for p in ACTIVE_PHASES]
    claim_age = max((_age_seconds(now, since) for since in claims), default=0.0)
    item_phases = [
        ItemPhaseMetric(
            phase=p.value,
            count=counts.get(p.value, 0),
            stalled_count=stalled_counts.get(p.value, 0),
            parked_count=parked_counts.get(p.value, 0),
            aging_count=(aging_counts.get(p.value, 0) if aging_p85_seconds is not None else None),
        )
        for p in ACTIVE_PHASES
        if counts.get(p.value, 0) > 0
    ]
    if label_times_record is not None and record is not None:
        keep_item_label_times(label_times_record, record)
    return item_ages, claim_age, item_phases, claimant_counts(items)


_CLAIMANTS: Final[tuple[str, ...]] = ("service", "agent", "human")
"""The claimant kinds of `ROADMAP_CLAIMS` (#4579). The owner field of an Item holds the same word
with a capital first letter."""


def claimant_counts(items: Iterable[Item]) -> dict[str, int]:
    """The open items of each claimant kind (#4579): one count for `service`, `agent` and `human`,
    and 0 for a kind that holds no open item. An item whose owner is no claimant kind counts
    none."""
    counts = dict.fromkeys(_CLAIMANTS, 0)
    for item in items:
        owner = item.owner
        if owner is not None and owner.lower() in counts:
            counts[owner.lower()] += 1
    return counts


def _read_item_ages(
    store: RoadmapStore,
    repo: str,
    clock: Callable[[], datetime.datetime],
    label_times_record: Path | None = None,
    *,
    source: Path | None = None,
) -> tuple[list[ItemAgeMetric], float | None, list[ItemPhaseMetric] | None, dict[str, int]]:
    """The item ages of one round. A failed read of the label events, or of the selection of the
    clone `source`, logs a warning and sends no age and no claim count this round, and the other
    sections of the report stay (#2919, #4579, #5495, #10771). An error of `STOP_THE_RUN` is no
    failed read: it leaves the function (#11128). `label_times_record` is the record of the label
    times of the repository, which the round keeps (#3634)."""
    try:
        return get_item_age_metrics(
            store, repo, clock, label_times_record=label_times_record, source=source
        )
    except STOP_THE_RUN:
        raise
    except (GitHubOperationError, GitOperationError) as exc:
        logger.warning(
            "No item age is sent for %s this round, because its label events or its selection "
            "could not be read: %s",
            repo,
            exc,
        )
        return [], None, None, {}


def get_label_taxonomy_metrics(store: RoadmapStore) -> list[LabelTaxonomyMetric]:
    """Count open Items categorized by taxonomy label prefixes (#3941)."""
    counts: Counter[tuple[str, str]] = Counter()
    for item in store.items():
        if item.state is not GitHubState.OPEN:
            continue
        for label in item.labels:
            if "/" in label:
                cat, _val = label.split("/", 1)
                counts[(cat, label)] += 1

    metrics = [
        LabelTaxonomyMetric(category=cat, label=label, count=cnt)
        for (cat, label), cnt in counts.items()
    ]
    metrics.sort(key=lambda x: (x.category, -x.count))
    return metrics


_refused_paths: set[str] = set()
"""The GitHub paths that answered this process with HTTP 403 "Resource not accessible by
integration": the token lacks the permission of the path and keeps lacking it until the process
restarts, so the collector does not ask again (#2752, #2626). A path holds the repository and the
endpoint."""
_TRAFFIC_PERMISSION = "administration: read"
"""The permission of the four traffic endpoints, which a refusal names (#4757)."""
_refused_integration_repos: set[str] = set()
"""The repositories whose traffic GitHub refused in this process, so the collector asks none of
their traffic endpoints again."""


def reset_refused_paths() -> None:
    """Forget the refused paths, as a new process knows none."""
    _refused_paths.clear()
    _refused_integration_repos.clear()


def _is_integration_refusal(err: Exception) -> bool:
    """Whether `err` indicates an HTTP 403 "Resource not accessible by integration"."""
    if isinstance(err, GitHubOperationError):
        stderr = str(err.details.get("stderr", ""))
        if is_gh_refused_by_token(stderr):
            return True
    return "Resource not accessible by integration" in str(err)


def _read_json(client: GhCliClient, path: str, what: str) -> Any | None:
    """The JSON that GitHub answers for `path`, or None when the path was refused before, or
    when the read fails: the failure is logged as a warning naming `what`. A refusal by the
    token is kept, so the path is asked once. An error of `STOP_THE_RUN`, such as a request window
    that `valkey-roadmap` does not answer for, goes on to the caller (#11128)."""
    if path in _refused_paths:
        return None
    try:
        return json.loads(client.api(path))
    except STOP_THE_RUN:
        raise
    except Exception as err:  # noqa: BLE001
        if _is_integration_refusal(err):
            _refused_paths.add(path)
        else:
            logger.warning("Failed to query %s: %s", what, err)
    return None


def _fetch_traffic_views(client: GhCliClient, repo: str) -> tuple[int, int] | None:
    """Fetch total 14-day pageviews count and unique visitors from GitHub traffic API, or None
    when the read gave no answer."""
    data = _read_json(client, f"repos/{repo}/traffic/views", f"traffic views for {repo}")
    if isinstance(data, dict):
        return int(data.get("count", 0)), int(data.get("uniques", 0))
    return None


def _fetch_traffic_clones(client: GhCliClient, repo: str) -> tuple[int, int] | None:
    """Fetch total 14-day git clones count and unique cloners from GitHub traffic API, or None
    when the read gave no answer."""
    data = _read_json(client, f"repos/{repo}/traffic/clones", f"traffic clones for {repo}")
    if isinstance(data, dict):
        return int(data.get("count", 0)), int(data.get("uniques", 0))
    return None


def _fetch_traffic_referrers(client: GhCliClient, repo: str) -> list[TrafficReferrerMetric] | None:
    """Fetch top referral domains from GitHub traffic API, or None when the read gave no answer."""
    data = _read_json(
        client, f"repos/{repo}/traffic/popular/referrers", f"traffic referrers for {repo}"
    )
    if not isinstance(data, list):
        return None
    return [
        TrafficReferrerMetric(
            referrer=str(item.get("referrer", "")),
            count=int(item.get("count", 0)),
            uniques=int(item.get("uniques", 0)),
        )
        for item in data
        if isinstance(item, dict) and "referrer" in item
    ]


def _fetch_traffic_paths(client: GhCliClient, repo: str) -> list[TrafficPathMetric] | None:
    """Fetch top viewed paths from GitHub traffic API, or None when the read gave no answer."""
    data = _read_json(client, f"repos/{repo}/traffic/popular/paths", f"popular paths for {repo}")
    if not isinstance(data, list):
        return None
    return [
        TrafficPathMetric(
            path=str(item.get("path", "")),
            title=str(item.get("title", "")),
            count=int(item.get("count", 0)),
            uniques=int(item.get("uniques", 0)),
        )
        for item in data
        if isinstance(item, dict) and "path" in item
    ]


def _fetch_repo_metadata(client: GhCliClient, repo: str) -> tuple[int, int, int, int] | None:
    """Fetch the stars, forks, open issues count and id of a repository, or None when the read
    gave no answer."""
    data = _read_json(client, f"repos/{repo}", f"repo metadata for {repo}")
    if isinstance(data, dict):
        return (
            int(data.get("stargazers_count", 0)),
            int(data.get("forks_count", 0)),
            int(data.get("open_issues_count", 0)),
            int(data.get("id", 0)),
        )
    return None


_traffic_reads: TTLCache[str, TrafficSummaryMetric] = TTLCache(
    maxsize=CONST_GITHUB_TRAFFIC_CACHE_SIZE,
    ttl=DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES * 60,
    timer=lambda: clock.monotonic(),
)
"""The last complete read of the repository and its traffic, by the key of the repository. A
round inside the hold sends these values again, and sends no GitHub request for them (#4118)."""
_shared_traffic_reads: TieredMapping[TrafficSummaryMetric] = TieredMapping(
    f"{CONST_VALKEY_ROADMAP_PREFIX}:traffic",
    TypeAdapter(TrafficSummaryMetric),
    ttl=DEFAULT_GITHUB_TRAFFIC_CACHE_MINUTES * 60,
    store=BrainStore.TRAFFIC,
    entries=CONST_GITHUB_TRAFFIC_CACHE_SIZE,
)
"""The same reads in the cache Valkey `valkey-devops`, which the pods of the metrics row share:
each round of the row runs in a new pod (#11664)."""
_traffic_reads_lock = threading.Lock()


def _held_traffic() -> MutableMapping[str, TrafficSummaryMetric]:
    """The mapping that holds the traffic reads of this process. Only the ACL user of the roadmap
    rows can write the data of a private repository to the shared cache (ADR 0071 item 8), so the
    process of another user or of none holds its reads in its memory."""
    return _shared_traffic_reads if configured_valkey_user() == SWEEP_USER else _traffic_reads


def reset_traffic_reads() -> None:
    """Forget the reads of the traffic that the memory of the process holds, as a new process
    holds none (#4118). `reset_tiered_mappings` does this for the shared reads."""
    with _traffic_reads_lock:
        _traffic_reads.clear()


def get_repository_traffic_metrics(repo: str) -> TrafficSummaryMetric:
    """Aggregate traffic, engagement, and metadata analytics for a GitHub repository.

    The four traffic endpoints need Administration read, which the installation token of the
    Service asks for (#4757). When GitHub refuses them, one warning names the repository and the
    permission, and the process asks for that traffic no more (#2752). The report then has
    `traffic_collected` false, and only the stars, forks and open issues.

    The process reads the repository and its traffic at most 1 time an hour, and a call inside
    that hour gives the values of the last read (#4118). The pods of the roadmap rows share that
    read (#11664); while the shared cache does not answer, each pod reads GitHub. A read that
    failed in part is not held, so the next call asks again.
    """
    key = RepoRef(repo).key
    with _traffic_reads_lock:
        held = _held_traffic().get(key)
    if held is not None:
        return held
    summary, complete = _read_repository_traffic(repo)
    if complete:
        with _traffic_reads_lock:
            _held_traffic()[key] = summary
    return summary


def _read_repository_traffic(repo: str) -> tuple[TrafficSummaryMetric, bool]:
    """The traffic summary of `repo` from GitHub, and whether every read gave an answer or a
    refusal by the token, so that the summary can be held."""
    client = GhCliClient()
    metadata = _fetch_repo_metadata(client, repo)
    stars, forks, open_issues, repo_id = metadata or (0, 0, 0, 0)
    if repo in _refused_integration_repos:
        return (
            TrafficSummaryMetric(
                traffic_collected=False,
                stars=stars,
                forks=forks,
                open_issues=open_issues,
                repo_id=repo_id,
            ),
            metadata is not None,
        )
    views = _fetch_traffic_views(client, repo)
    clones = _fetch_traffic_clones(client, repo)
    referrers = _fetch_traffic_referrers(client, repo)
    paths = _fetch_traffic_paths(client, repo)

    traffic_paths = {
        f"repos/{repo}/traffic/views",
        f"repos/{repo}/traffic/clones",
        f"repos/{repo}/traffic/popular/referrers",
        f"repos/{repo}/traffic/popular/paths",
    }
    if traffic_paths & _refused_paths:
        _refused_integration_repos.add(repo)
        logger.warning(
            "GitHub refused the traffic of %s: the token has no %s. The process asks for it no "
            "more until it restarts.",
            repo,
            _TRAFFIC_PERMISSION,
        )
        return (
            TrafficSummaryMetric(
                traffic_collected=False,
                stars=stars,
                forks=forks,
                open_issues=open_issues,
                repo_id=repo_id,
            ),
            metadata is not None,
        )

    views_count, views_uniques = views or (0, 0)
    clones_count, clones_uniques = clones or (0, 0)
    summary = TrafficSummaryMetric(
        views_count=views_count,
        views_uniques=views_uniques,
        clones_count=clones_count,
        clones_uniques=clones_uniques,
        stars=stars,
        forks=forks,
        open_issues=open_issues,
        repo_id=repo_id,
        referrers=referrers or [],
        paths=paths or [],
    )
    complete = None not in (metadata, views, clones, referrers, paths)
    return summary, complete


def collect_project_metrics_report(
    root: Path | None = None,
    repo: str | None = None,
    release_limit: int = DEFAULT_PROJECT_METRICS_RELEASE_LIMIT,
    ci_limit: int = 50,
    milestone_filter: str | None = None,
    store: RoadmapStore | None = None,
    item_ages: bool = False,
    clock: Callable[[], datetime.datetime] = _utc_now,
    session: GitHubSession | None = None,
    label_times_record: Path | None = None,
    workflow_runs: bool = True,
    milestones: bool = True,
    source: Path | None = None,
) -> ProjectMetricsReport:
    """Aggregate complete project metrics across releases, CI checks, milestones, and the
    roadmap's Items.

    The Items are read through `store`, the roadmap store of the job; without one, through the
    roadmap store of the repository. Issues that cannot be read raise.

    With `item_ages`, the report also holds the age of the oldest Item of each state and of the
    oldest claim, at the time `clock` gives. That reads the label events of each open Item whose
    `updated_at` moved since the record of its label times was written, so only the metrics row
    of the Service asks for it (#2919). With `label_times_record`, the round keeps that record,
    reads no label events of an Item whose entry holds its current `updated_at`, and reads the
    label events of at most `_MAX_ITEM_AGE_READS_PER_ROUND` Items (#3634).

    With `source`, the clone of the repository, the round does not count an Item that waits behind
    the stage or implement throttle as stalled (#10771).

    The releases are the `v*` tags of the git repository at `root`, taken as it is, so a clone
    nested in another checkout, as the roadmap jobs keep under the data directory, reports its
    own tags (#1358). Without `root` they are the tags of the working tree around the current
    directory (`find_worktree_root`).
    """
    project_root = root if root is not None else find_worktree_root()
    target_repo = repo or get_repo_origin_name(project_root) or "repository"
    now_str = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")

    roadmap = store if store is not None else roadmap_store.get_roadmap_store(target_repo)
    active_session = (
        session
        if session is not None
        else (getattr(roadmap, "_session", None) or get_github_session())
    )
    tag_entries = get_git_tag_entries(project_root)
    items = get_item_metrics(
        roadmap, get_item_releases(project_root, tag_entries), milestone_filter=milestone_filter
    )
    releases = get_release_cadence_metrics(
        project_root, limit=release_limit, tag_entries=tag_entries
    )
    workflow_run_metrics = (
        get_ci_workflow_metrics(target_repo, limit=ci_limit, session=active_session)
        if workflow_runs
        else []
    )
    milestone_metrics = (
        get_milestone_metrics(
            target_repo, milestone_filter=milestone_filter, session=active_session
        )
        if milestones
        else []
    )
    taxonomy_labels = get_label_taxonomy_metrics(roadmap)
    traffic = get_repository_traffic_metrics(target_repo)
    ages, claim_age, phases, claims = (
        _read_item_ages(roadmap, target_repo, clock, label_times_record, source=source)
        if item_ages
        else ([], None, None, {})
    )

    interval_sum = sum(r.days_since_prev for r in releases if r.days_since_prev > 0)
    interval_count = sum(1 for r in releases if r.days_since_prev > 0)
    avg_cadence = round(interval_sum / max(1, interval_count), 1)

    return ProjectMetricsReport(
        repo=target_repo,
        generated_at=now_str,
        total_releases=len(releases),
        average_cadence_days=avg_cadence,
        releases=releases,
        workflow_runs=workflow_run_metrics,
        milestones=milestone_metrics,
        items=items,
        taxonomy_labels=taxonomy_labels,
        traffic=traffic,
        item_ages=ages,
        item_phases=phases,
        claim_age_seconds=claim_age,
        claims=claims,
    )


def project_metrics_requests(
    repo: str,
    ci_limit: int = 50,
) -> list[PlannedRequest]:
    """Planned requests for collecting project velocity metrics."""
    from devops_cli.roadmap.request_plan import StoreRequests, planned_gh, planned_session_read

    requests: list[PlannedRequest] = []
    requests.extend(StoreRequests(repo).every_issue())
    requests.append(
        planned_session_read(
            f"/repos/{repo}/actions/runs?per_page={min(ci_limit, 100)}",
            f"repos/{repo}/actions/runs",
        )
    )
    requests.append(
        planned_session_read(
            f"/repos/{repo}/milestones?state=all&per_page=100",
            f"repos/{repo}/milestones",
        )
    )
    requests.append(planned_gh(["api", f"repos/{repo}"], f"repos/{repo}"))
    for endpoint in ("views", "clones", "popular/referrers", "popular/paths"):
        requests.append(
            planned_gh(
                ["api", f"repos/{repo}/traffic/{endpoint}"],
                f"repos/{repo}/traffic/{endpoint}",
            )
        )
    return requests


_sent_item_series: dict[str, set[tuple[tuple[str, str], ...]]] = {}
"""The labels of each items series that the last snapshot of each repository sent in this
process, by the `repo` label of the repository."""
_sent_phase_series: dict[str, set[str]] = {}
"""The phases that the last snapshot of each repository sent in this process, by the `repo` label
of the repository (#5495)."""
_sent_aging_phase_series: dict[str, set[str]] = {}
"""The phases for which the last snapshot sent `ROADMAP_AGING_ITEMS`, by `repo` (#9702)."""


def reset_sent_phase_series() -> None:
    """Forget the phase series sent, as a new process has sent none (#5495)."""
    _sent_phase_series.clear()
    _sent_aging_phase_series.clear()


def reset_sent_item_series() -> None:
    """Forget the items and phase series sent, as a new process has sent none (#2263, #5495)."""
    _sent_item_series.clear()
    _sent_phase_series.clear()
    _sent_aging_phase_series.clear()


def _emit_item_counts(repo: dict[str, str], items: list[ItemCountMetric]) -> None:
    """Send the item counts of one repository, and 0 once for each label set that the last
    snapshot of the same repository sent and this one lacks: Prometheus keeps the last sample
    of a series that stops, so `last_over_time` would keep counting the items that left that
    label set (#2263). The label sets of another repository get no 0 (#4690)."""
    series = {tuple(item.labels().items()) for item in items}
    for gone in _sent_item_series.get(repo["repo"], set()) - series:
        emit(PROJECT_ITEMS, 0.0, {**repo, **dict(gone)})
    for item in items:
        emit(PROJECT_ITEMS, float(item.count), {**repo, **item.labels()})
    _sent_item_series[repo["repo"]] = series


def _emit_item_phases(repo: dict[str, str], phases: list[ItemPhaseMetric]) -> None:
    """Send the item, stalled, parked and aging counts of each phase that holds open items, and
    0 once for each phase that emptied (#5495, #9202, #9702). Omit the aging gauge when a round
    has no 7-day completed-issue p85 (`aging_count` is None)."""
    current_phases = {p.phase for p in phases if p.count > 0}
    for gone in _sent_phase_series.get(repo["repo"], set()) - current_phases:
        emit(ROADMAP_ITEMS, 0.0, {**repo, "phase": gone})
        emit(ROADMAP_STALLED_ITEMS, 0.0, {**repo, "phase": gone})
        emit(ROADMAP_PARKED_ITEMS, 0.0, {**repo, "phase": gone})
    current_aging_phases = {p.phase for p in phases if p.count > 0 and p.aging_count is not None}
    if current_aging_phases:
        for gone in _sent_aging_phase_series.get(repo["repo"], set()) - current_aging_phases:
            emit(ROADMAP_AGING_ITEMS, 0.0, {**repo, "phase": gone})
    for p in phases:
        if p.count > 0:
            emit(ROADMAP_ITEMS, float(p.count), {**repo, "phase": p.phase})
            emit(ROADMAP_STALLED_ITEMS, float(p.stalled_count), {**repo, "phase": p.phase})
            emit(ROADMAP_PARKED_ITEMS, float(p.parked_count), {**repo, "phase": p.phase})
            if p.aging_count is not None:
                emit(ROADMAP_AGING_ITEMS, float(p.aging_count), {**repo, "phase": p.phase})
    _sent_phase_series[repo["repo"]] = current_phases
    if current_aging_phases:
        _sent_aging_phase_series[repo["repo"]] = current_aging_phases


def _emit_traffic(repo: dict[str, str], traffic: TrafficSummaryMetric) -> None:
    """Send the traffic gauges of one repository. A report that collected no traffic sends
    none, so a panel shows no data and not 0 visitors (#2752)."""
    emit(PROJECT_TRAFFIC_VIEWS, float(traffic.views_count), repo)
    emit(PROJECT_TRAFFIC_VIEWS_UNIQUES, float(traffic.views_uniques), repo)
    emit(PROJECT_TRAFFIC_CLONES, float(traffic.clones_count), repo)
    emit(PROJECT_TRAFFIC_CLONES_UNIQUES, float(traffic.clones_uniques), repo)
    for ref in traffic.referrers:
        emit(PROJECT_TRAFFIC_REFERRERS, float(ref.count), {**repo, "referrer": ref.referrer})
    for p in traffic.paths:
        emit(PROJECT_TRAFFIC_PATHS, float(p.count), {**repo, "path": p.path})


def _emit_item_ages(repo: dict[str, str], report: ProjectMetricsReport) -> None:
    """Send the age and the number of the oldest Item of each phase, the age of the oldest
    claim, and the count and stalled count of each phase (#2919, #5495). A report that read no
    label events sends none, so a panel shows no data and not 0."""
    for age in report.item_ages:
        labels = {**repo, "phase": age.phase}
        emit(ROADMAP_ITEM_AGE, age.age_seconds, labels)
        emit(ROADMAP_OLDEST_ITEM, float(age.number), labels)
    if report.claim_age_seconds is not None:
        emit(ROADMAP_CLAIM_AGE, report.claim_age_seconds, repo)
    if report.item_phases is not None:
        _emit_item_phases(repo, report.item_phases)
    for claimant, count in report.claims.items():
        emit(ROADMAP_CLAIMS, float(count), {**repo, "claimant": claimant})


def emit_project_metrics_telemetry(report: ProjectMetricsReport) -> None:
    """Emit project and engineering velocity metrics over OpenTelemetry to Prometheus.

    Each point carries the casefolded `owner/name` of the report as `repo` (ADR 0022). The
    metrics row of the Service sends the reports of several repositories from one process, and
    with no `repo` label they overwrote each other's series (#4690)."""
    repo = {"repo": RepoRef(report.repo).key}
    emit(PROJECT_STARS, float(report.traffic.stars), repo)
    if report.traffic.traffic_collected:
        _emit_traffic(repo, report.traffic)

    for rel in report.releases:
        release = {**repo, "release": rel.tag}
        emit(PROJECT_COMMITS, float(rel.commit_count), release)
        emit(PROJECT_PRS, float(rel.pr_count), release)

    _emit_item_counts(repo, report.items)
    _emit_item_ages(repo, report)


__all__ = [
    "METRICS_ROW_GITHUB_REQUEST_BUDGET",
    "ItemAgeMetric",
    "ItemCountMetric",
    "ItemPhaseMetric",
    "LabelTaxonomyMetric",
    "MilestoneMetric",
    "ProjectMetricsReport",
    "ReleaseCadenceMetric",
    "StalledItem",
    "TrafficPathMetric",
    "TrafficReferrerMetric",
    "TrafficSummaryMetric",
    "WorkflowRunMetric",
    "claimant_counts",
    "collect_project_metrics_report",
    "emit_project_metrics_telemetry",
    "get_ci_workflow_metrics",
    "get_item_age_metrics",
    "get_item_metrics",
    "get_item_releases",
    "get_label_taxonomy_metrics",
    "get_milestone_metrics",
    "get_release_cadence_metrics",
    "get_repository_traffic_metrics",
    "nearest_rank_percentile",
    "reset_refused_paths",
    "reset_sent_item_series",
    "reset_sent_phase_series",
    "reset_traffic_reads",
    "stalled_items",
]
