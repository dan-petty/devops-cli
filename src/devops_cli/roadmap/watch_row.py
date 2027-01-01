"""The row `watch`: one row watches open plan and delivery pull requests,
batches status queries via GraphQL with REST fallback during quota holds, maintains a
ledger with 30-minute failed-head backoff, and routes lifecycle steps (ADR 0049; #5024).

A live unit holds a pull request: a runner Job that no round reported (`job_holds`), or the
check-out of a stage Job. The record keeps the name of a runner Job that ended, so that name alone
holds nothing. After the ledger is written, the row runs the fix-checks units of the repository:
it starts a fix Job for each bot pull request that `due_steps` routes to `fix_checks`, and reports
the fix Jobs that ended (`fix_checks_row.py`, #5027). A Kubernetes or a configuration error stops
only that round: the row logs and counts it and gives its result (#6018). When an exception ends the
round before the Job of a due pull request starts (#11665), or GitHub does not give the head of that
pull request (#11681), the ledger keeps no failed-head backoff for it. A delivery draft that a
fix Job repaired, or whose implement Job ended at the draft (#6559), and whose checks pass gets
the ready path of the step `fix-checks` once for each head, and only the ready path: a check that
fails between the two reads gives `skipped`. The row leaves a delivery draft whose implement Job
stopped. A delivery draft (`_delivery_draft`) whose failed or cancelled check, or conflict, has no
repair owner stops its item, once, through the stop flow of the implement Job: Status Blocked,
`implement.stopped`, the class, `implement.result` stopped, and one stop comment that names the
check or the conflict (#6559). A first cancelled check or a first failed check of class `ci_infra`
gets one new try: the row pushes one empty commit on the head branch and writes
`implement.cancel_try`, and stops the item when that push fails, when the branch holds a commit by
a person, or when such a check fails or is cancelled again on a later head (#11599, #11652). A
unit owns a failed check only in mode `on`, for a class in FIX_CHECK_CLASSES, while the unit of the
head and the check has not ended with no repair. A unit
whose last round was lost, as by the model gateway, keeps the check while an attempt is left, and
the stop after the last attempt names the class of the last round (#11284). After
`implement: retry`, the row owns a draft with a failed check again (`_retried_draft`), on the same
head and on each new one, so the end of its last unit stops the item again. The row decides the end
of a fix-conflict unit from `fix_conflict.units`, and a retry also restarts an ended fix-conflict
unit, so a draft with a conflict and a failed check gets one new fix-conflict Job and a second end
stops the item with the class of the last round (#11584). The row
judges the latest run of each check name (#5383), keeping a passed run of a check when a newer run
of that check is skipped (#8159). A green plan draft is marked ready only
when `draft_readiness` answers ready for the draft that `read_ready_draft` reads. The record can
hold one pull request as the plan and as the delivery of its item, and `read_draft` then judges it
as the delivery, so a task that is not ticked keeps it a draft; the row judges a refused head once
(#6123). A head that a `defects` review record holds is not judged (#11455).

A pull request is the plan of an item only when the record of the item names its number and its
head branch (`recorded_plan`, #7347). The GraphQL read gives the head branch of each open pull
request. The REST round and the read of the plans that are no more open read the pull request
first, and write for the item only when the head branch is the recorded branch. When a fix unit
would be due, the row reads the authors of the head branch in its clone, by the rule of the guard
of the fix Jobs, and starts no fix Job for a branch with a commit by a person. It then posts one
comment that says why no fix round runs (#11293). The row reads the open pull requests with REST in
the same round when the answer to the open pull request query holds an error that is not the
missing permission for a commit status, or holds `data: null` (#12367).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote

from pydantic import BaseModel, Field
from pydantic import ValidationError as MalformedRecordError

from devops_cli.config.constants import (
    CONST_FAIL_TO_PASS_CHECK_NAME,
    CONST_OPENSPEC_ARCHIVE_DIR,
    CONST_OPENSPEC_ARCHIVED_DIR_RE,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_GRAPHQL_BUDGET_FLOOR,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import (
    ConfigurationError,
    DevOpsCLIError,
    GitHubFileNotFoundError,
    GitHubNotAnIssueError,
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitOperationError,
    RoadmapRunError,
)
from devops_cli.exceptions.k8s import KubernetesError
from devops_cli.exceptions.roadmap import HeadMovedError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.check_verdict import (
    CheckBucket,
    CheckVerdictSummary,
    PRCheckItem,
    _resolve_bucket,
    latest_run_of_each_check,
    no_checks_reported,
    read_check_runs,
)
from devops_cli.github.client import GitHubClient, PullStatus
from devops_cli.github.merge_readiness import merge_conflict, read_changed_files
from devops_cli.github.rate_limiter import GRAPHQL_RATE_LIMIT_SELECTION, get_github_rate_limiter
from devops_cli.github.review_records import open_defect_lenses, read_pr_review_records
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.clone_git import branch_person_author
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.failure import (
    FailureClass,
    FailureEvidence,
    classify_failure,
    failure_lines,
    left_action,
)
from devops_cli.roadmap.fix_checks_row import (
    FixChecksRound,
    FixConflictDue,
    FixDue,
    conflict_unit_ended,
    conflict_units_ended,
    last_conflict_failure,
    round_failed,
    run_fix_checks_round,
    run_fix_conflict_round,
)
from devops_cli.roadmap.grounding import ChangedFilesRead, plan_issue
from devops_cli.roadmap.implement.implement_pull import Answer, Readiness
from devops_cli.roadmap.job_result import (
    WATCH_STOP,
    RoadmapJob,
    item_effort,
    log_job_result,
    stop_names,
)
from devops_cli.roadmap.phases.publish import plan_workflows
from devops_cli.roadmap.planned import active_folders, folders_by_issue
from devops_cli.roadmap.pre_merge import read_pre_merge
from devops_cli.roadmap.release_feed import closing_numbers
from devops_cli.roadmap.renovate_repair import (
    OpenPullChecks,
    RenovateRepairRound,
    run_renovate_repair_round,
)
from devops_cli.roadmap.review_row import ReviewDue, ReviewRound, run_review_round
from devops_cli.roadmap.stage.stage import StageResult
from devops_cli.roadmap.stage.stage_size import missing_effort
from devops_cli.roadmap.status_sync import (
    StatusFacts,
    facts_of,
    job_holds,
    sync_status,
    write_status,
)
from devops_cli.roadmap.steps.fix_checks import (
    has_owner_label,
    last_failure,
    run_fix_checks,
    takes_ready_path,
    unit_ended,
)
from devops_cli.roadmap.steps.ready import (
    draft_readiness,
    mark_draft,
    mark_ready,
    read_ready_draft,
)
from devops_cli.roadmap.steps.review_state import (
    MAX_REVIEW_TRIES,
    REVIEW_FIX_CHECK,
    ReviewNext,
    ReviewTries,
    label_mismatch,
    review_head,
    review_next,
)
from devops_cli.roadmap.steps.watch import (
    DueStep,
    PRVerdict,
    WatchState,
    WatchVerdict,
    due_steps,
    fix_checks_check,
    increment_watch_cycles,
    is_app_bot_author,
    retry_check,
    review_due,
    unrepaired_check,
    verdict,
    watch_cycles,
)
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixChecksResult,
    FixConflictRecordKey,
    GitHubState,
    ImplementRecordKey,
    ImplementResult,
    ImplementStep,
    Item,
    ItemField,
    ReviewRecordKey,
    RoadmapStore,
    StageRecordKey,
    WatchRecordKey,
    recorded_plan,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_CONFLICTED_PULLS,
    ROADMAP_PERSON_CAUSE_INFLOW_TOTAL,
    emit,
    prime_counter,
)

logger = logging.getLogger(__name__)

# The operation name of the git reads that the row runs in its clone (#11293).
_OPERATION: Final[str] = "roadmap.watch"
_RETRY_COMMIT: Final[str] = "chore(roadmap): start one new try after a failed or cancelled check"

_HEAD_CHARS = 12

_OPEN_ROADMAP_PULLS_QUERY: Final[str] = (
    "\nquery OpenRoadmapPulls($owner: String!, $name: String!, $cursor: String) {\n"
    f"  {GRAPHQL_RATE_LIMIT_SELECTION}\n"
    """  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 100, after: $cursor) {
      nodes {
        number
        title
        body
        isDraft
        mergeable
        id
        autoMergeRequest {
          mergeMethod
        }
        createdAt
        headRefOid
        headRefName
        baseRefName
        isCrossRepository
        authorAssociation
        author {
          login
        }
        labels(first: 20) {
          nodes {
            name
          }
        }
        commits(last: 1) {
          nodes {
            commit {
              oid
              message
              statusCheckRollup {
                state
                contexts(first: 100) {
                  nodes {
                    __typename
                    ... on CheckRun {
                      name
                      status
                      conclusion
                      startedAt
                      completedAt
                    }
                    ... on StatusContext {
                      context
                      state
                      createdAt
                    }
                  }
                }
              }
            }
          }
        }
      }
      pageInfo {
        hasNextPage
        endCursor
      }
    }
  }
}
"""
)


class WatchLedgerEntry(BaseModel):
    """The cached state and backoff for one pull request."""

    head: str
    verdict: str
    next_read_at: str | None = None
    base: str = "main"
    ready_head: str | None = None
    pre_merge_head: str | None = None
    conflict_units: str | None = None
    review_head: str | None = None


class WatchLedger(BaseModel):
    """The watch row's ledger beside schedule.json (watch.json)."""

    pulls: dict[int, WatchLedgerEntry] = Field(default_factory=dict)

    @classmethod
    def read(cls, path: Path) -> WatchLedger:
        """Read ledger at path; returns empty ledger if missing."""
        if not path.exists():
            return cls()
        try:
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, MalformedRecordError) as exc:
            reason = str(exc).splitlines()[0][:200]
            raise RoadmapRunError(
                f"The watch ledger {path} can't be read ({reason})",
                details={"path": str(path)},
            ) from exc

    def write(self, path: Path) -> None:
        """Write ledger to path atomically."""
        from devops_cli.output.file_writer import write_json_file

        write_json_file(path, self.model_dump(mode="json"), indent=2, atomic=True)


@dataclass(frozen=True)
class WatchRoundResult:
    """Outcome of one round of the watch row."""

    watched: int = 0
    marked_ready: tuple[int, ...] = ()
    marked_draft: tuple[int, ...] = ()
    planned_draft: tuple[int, ...] = ()
    failed_heads: tuple[int, ...] = ()
    requests_sent: int = 0
    fix_checks: FixChecksRound = field(default_factory=FixChecksRound)
    fix_conflict: FixChecksRound = field(default_factory=FixChecksRound)
    review_due: tuple[int, ...] = ()
    reviews: ReviewRound = field(default_factory=ReviewRound)
    held_pre_merge: tuple[int, ...] = ()
    renovate: RenovateRepairRound = field(default_factory=RenovateRepairRound)

    def to_json(self) -> str:
        """One structured JSON result line for the watch round."""
        actions: list[dict[str, Any]] = [
            *({"action": "ready", "pull": pull} for pull in self.marked_ready),
            *(
                {"action": "draft", "pull": pull}
                for pull in (self.marked_draft or self.planned_draft)
            ),
        ]
        return json.dumps(
            {
                "job": "watch",
                "watched": self.watched,
                "marked_ready": list(self.marked_ready),
                "marked_draft": list(self.marked_draft),
                "planned_draft": list(self.planned_draft),
                "actions": actions,
            },
            sort_keys=True,
        )


def _resolve_context_bucket(node: Mapping[str, Any]) -> tuple[CheckBucket, str]:
    """Classify one GraphQL CheckRun or StatusContext node into `(bucket, state_str)`."""
    status = str(node.get("status") or "").lower()
    conclusion = str(node.get("conclusion") or "").lower()
    state = str(node.get("state") or "").lower()
    return _resolve_bucket(state, conclusion, status)


def _readable_contexts(commit: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The nodes of the rollup of a GraphQL `commit` that GitHub shows to the reader. GitHub gives
    `null` for a commit status, because the token of the App holds no `statuses` permission. The
    REST read leaves the statuses out too (`read_check_runs`, #12359)."""
    contexts = (commit.get("statusCheckRollup") or {}).get("contexts") or {}
    return [node for node in contexts.get("nodes") or () if node is not None]


def _latest_contexts(contexts_nodes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The nodes of the rollup with only the latest run of each check name, keeping a passed run
    over a newer skipped run (#5383, #8159). Each event of a pull request starts its checks in a
    new suite, so the rollup can hold an old cancelled run beside the newer run that replaced it;
    the REST read keeps the latest run alone, with `keep_passed` by the same rule
    (`latest_run_of_each_check`). A StatusContext node stays: the rollup holds the latest status of
    each context."""
    check_runs = [
        (index, node)
        for index, node in enumerate(contexts_nodes)
        if node.get("__typename") == "CheckRun"
    ]
    runs = [
        {
            "name": node.get("name"),
            "status": node.get("status"),
            "conclusion": node.get("conclusion"),
            "started_at": node.get("startedAt"),
            "completed_at": node.get("completedAt"),
            "index": index,
        }
        for index, node in check_runs
    ]
    keep_passed = {
        str(node.get("name") or "")
        for _, node in check_runs
        if _resolve_context_bucket(node)[0] is CheckBucket.PASS
    }
    kept = {run["index"] for run in latest_run_of_each_check(runs, keep_passed=keep_passed)}
    return [
        node
        for index, node in enumerate(contexts_nodes)
        if node.get("__typename") != "CheckRun" or index in kept
    ]


def _parse_contexts(contexts_nodes: Sequence[Mapping[str, Any]]) -> list[PRCheckItem]:
    """Parse GraphQL CheckRun and StatusContext nodes into PRCheckItems, the latest run of each
    check name only (`_latest_contexts`)."""
    items: list[PRCheckItem] = []
    for node in _latest_contexts(contexts_nodes):
        name = node.get("name") or node.get("context") or ""
        bucket, state_str = _resolve_context_bucket(node)
        items.append(PRCheckItem(name=name, state=state_str, bucket=bucket))
    return items


def _parse_mergeable(raw: Any) -> tuple[bool | None, str]:
    """Normalize GraphQL or REST mergeable state."""
    if isinstance(raw, bool):
        return raw, "clean" if raw else "dirty"
    if isinstance(raw, str):
        val = raw.upper()
        if val in ("MERGEABLE", "CLEAN"):
            return True, "clean"
        if val in ("CONFLICTING", "DIRTY"):
            return False, "dirty"
        if val == "BEHIND":
            return True, "behind"
    return None, "unknown"


def _graphql_on_hold() -> bool:
    """Whether the GraphQL quota is on hold (below budget floor)."""
    quota = get_github_rate_limiter().get_quota("graphql")
    return quota.is_valid() and (quota.remaining or 0) < DEFAULT_GH_GRAPHQL_BUDGET_FLOOR


def _delivers_an_item(
    store: RoadmapStore, body: str, base_ref: str, default_branch: str
) -> Item | None:
    """Whether a pull request into default_branch closes exactly one open Item."""
    if base_ref != default_branch:
        return None
    closed = closing_numbers(body)
    if len(closed) != 1:
        return None
    item = store.item(closed[0])
    if item is not None and item.state is GitHubState.OPEN:
        return item
    return None


def _is_plan_of(item: Item, pull_number: int, head_ref: str | None) -> bool:
    """Whether pull request `pull_number`, whose head branch is `head_ref`, is the plan of `item`:
    the record of the item names the number and the branch (`recorded_plan`)."""
    plan = recorded_plan(item)
    return plan is not None and plan.is_pull(pull_number, head_ref)


def _find_plan_item(store: RoadmapStore, pull_number: int, head_ref: str | None) -> Item | None:
    """The open item whose plan is pull request `pull_number` with the head branch `head_ref`.
    The recorded branch names its item, so at most one item has the plan."""
    for item in store.items():
        if item.state is GitHubState.OPEN and _is_plan_of(item, pull_number, head_ref):
            return item
    return None


def _is_commit_status_error(error: Any) -> bool:
    """Whether `error` is the refusal of the missing permission for commit statuses. The App
    holds no `statuses` permission, so GitHub gives `null` for a commit status and, in some
    answers, one field error with type `FORBIDDEN` and a `path` through `statusCheckRollup`
    (#12367). A malformed error matches nothing, so it takes the REST read."""
    if not isinstance(error, Mapping) or error.get("type") != "FORBIDDEN":
        return False
    path = error.get("path")
    return isinstance(path, list) and "statusCheckRollup" in path


def _require_full_answer(reply: Mapping[str, Any]) -> None:
    """Raise `GitHubOperationError` when one page of the open pull request query is partial: it
    holds an error that is not the missing permission for commit statuses, or its `data` is no
    mapping. `_process_poll` then warns and reads the pull requests with REST in the same round
    (#12367)."""
    errors = reply.get("errors")
    listed = errors if isinstance(errors, list) else [errors] if errors else []
    failed = [error for error in listed if not _is_commit_status_error(error)]
    if failed:
        first = failed[0] if isinstance(failed[0], Mapping) else {}
        raise GitHubOperationError(
            "partial GraphQL answer of the open pull request query: "
            f"{len(failed)} error(s), type {first.get('type')}, path {first.get('path')}, "
            f"message {first.get('message')}",
            operation=_OPERATION,
            details={"errors": len(failed)},
        )
    if not isinstance(reply.get("data"), Mapping):
        raise GitHubOperationError(
            "GraphQL answer of the open pull request query holds no data",
            operation=_OPERATION,
        )


def _read_open_pulls_graphql(owner: str, name: str) -> list[dict[str, Any]]:
    """Read open pull requests via one or paginated GraphQL queries."""
    client = get_github_session().client
    cursor: str | None = None
    all_nodes: list[dict[str, Any]] = []
    while True:
        variables = {"owner": owner, "name": name, "cursor": cursor}
        reply = client.graphql(_OPEN_ROADMAP_PULLS_QUERY, variables)
        _require_full_answer(reply)
        repo_data = reply["data"].get("repository", {})
        pr_conn = repo_data.get("pullRequests", {})
        nodes = pr_conn.get("nodes", [])
        if isinstance(nodes, list):
            all_nodes.extend(nodes)
        page_info = pr_conn.get("pageInfo", {})
        if page_info.get("hasNextPage") and page_info.get("endCursor"):
            cursor = page_info["endCursor"]
        else:
            break
    return all_nodes


@dataclass
class _WatchContext:
    store: RoadmapStore
    repo: str
    current_time: datetime
    recorded_pulls: dict[int, WatchLedgerEntry]
    marked_ready: list[int]
    failed_heads: list[int]
    clone: Path | None = None
    marked_draft: list[int] = field(default_factory=list[int])
    fix_due: list[FixDue] = field(default_factory=list[FixDue])
    conflict_due: list[FixConflictDue] = field(default_factory=list[FixConflictDue])
    review_due: list[int] = field(default_factory=list[int])
    review_due_details: dict[int, ReviewDue] = field(default_factory=dict[int, ReviewDue])
    held_pre_merge: list[int] = field(default_factory=list[int])
    open_pulls: list[OpenPullChecks] | None = None
    total_conflicted: int = 0
    watched_count: int = 0


def _failed_head_in_backoff(
    ctx: _WatchContext,
    pr_number: int,
    head_sha: str,
    base_ref: str,
) -> bool:
    """Count and record `pr_number` and return True when its failed head is in backoff (#6004)."""
    entry = ctx.recorded_pulls.get(pr_number)
    if (
        entry is not None
        and entry.verdict == PRVerdict.FAILED.value
        and entry.head == head_sha
        and entry.base == base_ref
        and entry.next_read_at
        and ctx.current_time < datetime.fromisoformat(entry.next_read_at)
    ):
        ctx.watched_count += 1
        ctx.failed_heads.append(pr_number)
        return True
    return False


def _has_live_unit(item: Item) -> bool:
    """Whether a Job holds the pull requests of `item`: a runner Job that no round reported
    (`job_holds`), or the check-out of a stage Job."""
    return job_holds(item) or bool(item.job_record.get(StageRecordKey.JOB))


def _record_verdict_entry(
    ctx: _WatchContext,
    pr_number: int,
    head_sha: str,
    base_ref: str,
    entry: WatchLedgerEntry | None,
    found: WatchVerdict | None,
) -> WatchLedgerEntry | None:
    """Update the watch ledger entry for `pr_number` and return any prior entry."""
    previous = ctx.recorded_pulls.get(pr_number)
    if found is None:
        return previous
    if found.verdict is PRVerdict.FAILED:
        ctx.failed_heads.append(pr_number)
        next_read_iso = (ctx.current_time + timedelta(minutes=30)).isoformat()
    else:
        next_read_iso = None
    ctx.recorded_pulls[pr_number] = WatchLedgerEntry(
        head=head_sha,
        verdict=found.verdict.value,
        next_read_at=next_read_iso,
        base=base_ref,
        ready_head=entry.ready_head if entry else None,
        pre_merge_head=entry.pre_merge_head if entry else None,
        conflict_units=entry.conflict_units if entry else None,
        review_head=entry.review_head if entry else None,
    )
    return previous


def _with_review_records(
    ctx: _WatchContext,
    state: WatchState,
    steps: tuple[DueStep, ...],
    pr_number: int,
    head_sha: str,
) -> tuple[WatchState, tuple[DueStep, ...]]:
    """`state` with the review records of the head when `steps` holds `DueStep.READY` for a draft,
    and the steps that the records give (ADR 0049; #11455). A failed read drops the ready step, so
    the row sends no ready mark. A head that a record holds is not judged: the ledger forgets it, so
    a later `clean` record of the lens lets the row judge the same head."""
    if DueStep.READY not in steps or not state.draft:
        return state, steps
    try:
        review_records = read_pr_review_records(ctx.repo, pr_number, head=head_sha)
    except (DevOpsCLIError, OSError) as exc:
        logger.warning(
            "The watch row cannot read the review records of %s#%d at %s: %s",
            ctx.repo,
            pr_number,
            head_sha[:12],
            exc,
        )
        return state, tuple(step for step in steps if step is not DueStep.READY)
    lenses = open_defect_lenses(review_records, head_sha)
    if lenses:
        logger.info(
            "The watch row leaves %s#%d a draft: the review records of %s hold open defects of %s.",
            ctx.repo,
            pr_number,
            head_sha[:12],
            ", ".join(lenses),
        )
        entry = ctx.recorded_pulls.get(pr_number)
        if entry is not None:
            entry.ready_head = None
    held = replace(state, review_records=review_records)
    return held, due_steps(held)


def _evaluate_pull(
    ctx: _WatchContext,
    *,
    pr_number: int,
    item: Item,
    is_plan: bool,
    head_sha: str,
    base_ref: str,
    is_draft: bool,
    mergeable: bool | None,
    mergeable_state: str,
    author: str,
    checks: CheckVerdictSummary,
    head_ref: str,
    author_association: str = "",
    is_cross_repository: bool = False,
    commit_message: str | None = None,
    labels: tuple[str, ...] = (),
    node_id: str = "",
    auto_merge: bool = False,
    title: str,
) -> None:
    """Evaluate one roadmap pull request and apply lifecycle steps. `labels` are the labels of the
    pull request: a verdict label other than `verdict/mergeable` holds the ready mark (#6024).
    `node_id`, `auto_merge` and `title` are the GraphQL node id, whether auto-merge is armed and the
    title of the pull request, which the hold of the steps before the merge reads (#8585, #11210).
    `head_ref` is the head branch of the pull request, which the read of a person's commit uses
    (#11293)."""
    if _failed_head_in_backoff(ctx, pr_number, head_sha, base_ref):
        return

    ctx.watched_count += 1
    has_live_unit = _has_live_unit(item)
    entry = ctx.recorded_pulls.get(pr_number)

    if mergeable is False and not is_draft and not is_plan:
        ctx.total_conflicted += 1

    is_bot = is_plan or is_app_bot_author(author)
    delivery = is_draft and _delivery_draft(item, pr_number, labels, checks)
    stopped = _stopped_delivery(item, pr_number)
    claimed = has_owner_label(labels) or has_owner_label(item.labels)
    settings = load_settings().roadmap
    conflict_ended = conflict_unit_ended(
        item.job_record,
        pr_number,
        base_ref,
        head_sha,
        settings.implement.continuations_per_item,
    )

    state = WatchState(
        pull=pr_number,
        head_sha=head_sha,
        draft=is_draft,
        base_ref=base_ref,
        mergeable=mergeable,
        mergeable_state=mergeable_state,
        commit_message=commit_message,
        checks=checks,
        author=author,
        author_association=author_association,
        is_cross_repository=is_cross_repository,
        is_bot=is_bot,
        is_plan=is_plan,
        has_live_unit=has_live_unit,
        labels=labels,
        delivery=delivery,
        repairs=settings.fix_checks.mode == "on",
        ended_checks=_ended_checks(
            item, pr_number, head_sha, checks, settings.implement.continuations_per_item
        )
        if delivery
        else frozenset(),
        stopped=stopped,
        claimed=claimed,
        conflict_repairs=settings.fix_conflict.mode == "on",
        conflict_ended=conflict_ended,
        review_head=review_head(item.job_record, pr_number),
        review=_review_next(ctx, item, pr_number, head_sha, labels, is_draft)
        if settings.review.mode == "on" and is_app_bot_author(author) and not claimed
        else None,
        draft_cycles=watch_cycles(item.job_record, pr_number),
    )

    v = verdict(state)
    steps = due_steps(state)
    state, steps = _with_review_records(ctx, state, steps, pr_number, head_sha)
    state, steps = _skip_person_branch_steps(
        ctx,
        state,
        steps,
        pull=pr_number,
        head_ref=head_ref,
        is_cross_repository=is_cross_repository,
    )
    # The Job refuses an author that is not the App. In the mode `on` its name changes with each try,
    # so a Job for such a pull request would start in each round (#5521).
    reviewed = settings.review.mode != "on" or state.review is not None
    if (
        reviewed
        and review_due(state)
        and not (is_plan and _delivers_on_plan(ctx.repo, item, state))
    ):
        ctx.review_due.append(pr_number)
        ctx.review_due_details[pr_number] = ReviewDue(
            pull=pr_number,
            head=head_sha,
            item=item.number,
            attempt=ReviewTries.read(item.job_record, pr_number, head_sha).last + 1,
        )
    findings = state.review is ReviewNext.FIX
    check = fix_checks_check(state) or (REVIEW_FIX_CHECK if findings else None)
    if DueStep.FIX_CHECKS in steps and check is not None:
        units = item.job_record.get(FixChecksRecordKey.UNITS)
        ctx.fix_due.append(FixDue(pr_number, head_sha, check, item.number, units))
    if DueStep.FIX_CONFLICT in steps:
        units = item.job_record.get(FixConflictRecordKey.UNITS)
        ctx.conflict_due.append(FixConflictDue(pr_number, base_ref, head_sha, item.number, units))
    if DueStep.STOP in steps and v is not None:
        _stop_unowned_draft(ctx, item, state, v, head_ref=head_ref)

    previous_entry = _record_verdict_entry(ctx, pr_number, head_sha, base_ref, entry, v)

    try:
        _hold_pre_merge(
            ctx,
            pr_number=pr_number,
            head_sha=head_sha,
            base_ref=base_ref,
            node_id=node_id,
            auto_merge=auto_merge,
            title=title,
        )
        _apply_due_steps(
            ctx,
            pr_number=pr_number,
            item=item,
            is_plan=is_plan,
            is_draft=is_draft,
            head_sha=head_sha,
            base_ref=base_ref,
            steps=steps,
            checks=checks,
            labels=labels,
            state=state,
        )
    except BaseException:
        if previous_entry is None:
            ctx.recorded_pulls.pop(pr_number, None)
        else:
            ctx.recorded_pulls[pr_number] = previous_entry
        raise


def _review_next(
    ctx: _WatchContext, item: Item, pull: int, head: str, labels: Sequence[str], draft: bool
) -> ReviewNext:
    """What the reviews say that head `head` needs next (`review_next`, #5521)."""
    settings = load_settings().roadmap
    ended = unit_ended(
        item.job_record, pull, head, REVIEW_FIX_CHECK, settings.implement.continuations_per_item
    )
    return review_next(
        item.job_record,
        labels,
        pull,
        head,
        draft=draft,
        repairs=settings.fix_checks.mode == "on" and not ended,
        now=ctx.current_time,
    )


def _delivers_on_plan(repo: str, item: Item, state: WatchState) -> bool:
    """Whether the implement Job delivers on this plan draft, so the delivery gets the reviews. A
    plan that was ready once waits for its merge, so each new head of it gets reviews (#5521)."""
    return (
        state.draft
        and not item.job_record.get(StageRecordKey.READY)
        and _plan_owned_by_implement(repo, item, state)
    )


def _delivery_draft(
    item: Item, pull: int, labels: Sequence[str], checks: CheckVerdictSummary
) -> bool:
    """Whether the draft `pull` is the delivery draft of `item` that the row hands off (#6559):
    the record names it as `implement.pr`, the ready path takes it (`takes_ready_path`: its
    implement Job ended at the draft or a fix Job repaired it, and no stop holds the item) or a
    retry gave it back to the row (`_retried_draft`), and no owner label on the pull request or the
    item claims it, as the step `fix-checks` reads a claim. The record decides, not the kind of the
    pull request: a Staged item can deliver on its plan pull request."""
    return (
        item.job_record.get(ImplementRecordKey.PR) == str(pull)
        and (takes_ready_path(item) or _retried_draft(item, checks))
        and not has_owner_label(labels)
        and not has_owner_label(item.labels)
    )


def _retried_draft(item: Item, checks: CheckVerdictSummary) -> bool:
    """Whether `implement: retry` gave the draft of `item` back to the row (#11284): the retry
    cleared the stop, and a check of the head failed or was cancelled. The implement row leaves out
    an item with such a check, so only the row can stop the item, on this head and on each later
    one. `implement.result` then says `stopped`, or it is empty or `skipped` after a stop of a Job
    that left no result. `yielded` says that the Job left the item to an agent or a person. The
    implement row takes a draft whose checks pass, also one with a conflict, when its branch holds
    only commits of the App, so the row does not stop a draft whose checks pass. A stop on record
    (`WatchState.stopped`) and a Job that no round reported (`has_live_unit`) still hold the
    draft."""
    return (
        item.job_record.get(ImplementRecordKey.RESULT) != ImplementResult.YIELDED
        and checks.fail_count + checks.cancel_count > 0
    )


def _stopped_delivery(item: Item, pull: int) -> bool:
    """Whether `pull` is the delivery or plan PR of an item that holds a stop (#6559, #5505). A
    person owns such a pull request until `implement: retry` clears the stop."""
    record = item.job_record
    return (
        record.get(ImplementRecordKey.PR) == str(pull) or record.get(StageRecordKey.PR) == str(pull)
    ) and bool(record.get(ImplementRecordKey.STOPPED))


def _ended_checks(
    item: Item, pull: int, head: str, checks: CheckVerdictSummary, extra: int
) -> frozenset[str]:
    """The checks of head `head` whose fix-checks unit ended with no repair (`unit_ended`)."""
    return frozenset(
        check.name
        for check in checks.items
        if unit_ended(item.job_record, pull, head, check.name, extra)
    )


def _push_retry_commit(ctx: _WatchContext, state: WatchState, head_ref: str) -> bool:
    """Push one empty commit on `head_ref` at the head of `state` to start each check again
    (#11599, #11652). Returns False when GitHub does not take the push, with a WARNING. The token
    has `contents: write` and no `actions: write`, so the row makes a new head instead of a re-run
    request."""
    try:
        session = get_github_session()
        parent = session.rest("GET", f"/repos/{ctx.repo}/git/commits/{state.head_sha}")
        tree = str(parent["tree"]["sha"])
        created = session.rest(
            "POST",
            f"/repos/{ctx.repo}/git/commits",
            body={
                "message": _RETRY_COMMIT,
                "tree": tree,
                "parents": [state.head_sha],
            },
        )
        new_sha = str(created["sha"])
        session.rest(
            "PATCH",
            f"/repos/{ctx.repo}/git/refs/heads/{quote(head_ref, safe='/')}",
            body={"sha": new_sha, "force": False},
        )
    except (GitHubOperationError, GitHubRateLimitError, OSError) as error:
        logger.warning(
            "Could not push a retry commit for %s#%d at %s: %s",
            ctx.repo,
            state.pull,
            state.head_sha[:12],
            error,
        )
        return False
    return True


def _retry_before_stop(ctx: _WatchContext, item: Item, state: WatchState, head_ref: str) -> bool:
    """Give a delivery draft one new try for a cancelled check or a failed check of class `ci_infra`
    (#11599, #11652): one empty commit on `head_ref`, then the mark `<pull>:<head sha>`. Returns
    True when the round must not stop the item: this round made the try, or the mark names the head
    of this round. Returns False when no check gets a try, when the mark names another head, when
    the branch holds a commit by a person, whose work the Service must not add to (#11293), and
    when the push failed: no new head starts the checks again then, so the item needs its stop."""
    if retry_check(state) is None:
        return False
    head_key = f"{state.pull}:{state.head_sha}"
    held = ctx.store.item(item.number) or item
    mark = held.job_record.get(ImplementRecordKey.CANCEL_TRY)
    if mark is not None:
        return mark == head_key
    if _person_branch_author(ctx, head_ref, state.is_cross_repository) is not None:
        return False
    if not head_ref or not _push_retry_commit(ctx, state, head_ref):
        return False
    ctx.store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: head_key}, unchanged=ItemField.STATUS)
    return True


def _stop_unowned_draft(
    ctx: _WatchContext, item: Item, state: WatchState, found: WatchVerdict, *, head_ref: str
) -> None:
    """Stop the item of a delivery draft that no actor takes (#6559). A failed or cancelled check
    or a conflict has a repair owner only when mode `on` lets a fix-checks unit repair, the class
    of the check is one of FIX_CHECK_CLASSES, and the unit of the head and the check has not ended
    with no repair; `due_steps` gives `stop` in each other case. A delivery draft with a cancelled
    check or a failed check of class `ci_infra` and no failed check of `FIX_CHECK_CLASSES` first gets
    one new try (`_retry_before_stop`): the row pushes one empty commit on the head branch and
    writes `implement.cancel_try`, and this function returns with no stop and no comment
    (#11599, #11652). The implement Job ended at the draft, so the item takes the stop flow that the
    Job gave it before: one stop comment that names the check or the conflict, Status Blocked,
    `implement.stopped`, the class and `implement.result` stopped. The stop holds the item, so the
    ready path no longer takes the draft (`takes_ready_path`) and the row stops it once. The stop
    then logs one `stopped` line of the recorded role: `implement` for a delivery draft, with the
    draft in `pull`, the name of `WATCH_STOP` and the step and error names, because the last line
    of the Job says `drafted` (#8183); `stage` for a plan draft that is not `implement.pr`, with
    the plan in `pull` and the name of `WATCH_STOP`, because a plan has no implement Job (#11558)."""
    if _retry_before_stop(ctx, item, state, head_ref):
        return
    texts = MESSAGES.roadmap
    check, klass, reason = _stop_cause(item, state, found)
    draft_cap_stop = not state.draft
    if draft_cap_stop:
        klass = FailureClass.NO_CHANGE_IN_FIX
    left = left_action(klass, None)
    step = texts.implement_step_names[ImplementStep.PULL_REQUEST]
    job_key = item.job_record.get(ImplementRecordKey.JOB) or str(item.number)
    ctx.store.job_comment(
        CommentTarget.issue(item.number),
        JobComment(
            job=CommentJob.IMPLEMENT,
            key=job_key,
            kind=CommentKind.EVENT,
            body=texts.watch_stop_comment.format(
                marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
                step=step,
                reason=reason,
                failure=failure_lines(klass, left=left),
            ),
            facts={
                "kind": "watch_stop",
                "pull": state.pull,
                "class": klass.value,
                "check": check or "",
            },
        ),
    )
    held = ctx.store.item(item.number) or item
    write_status(
        ctx.store,
        held,
        StatusFacts(stopped=True),
        marks={
            ImplementRecordKey.STOPPED: step,
            ImplementRecordKey.FAILURE: klass.value,
            ImplementRecordKey.LEFT_ACTION: left.value,
            ImplementRecordKey.CHECK: check,
            ImplementRecordKey.RESULT: ImplementResult.STOPPED.value,
            **(_review_stop_marks(held, state) if found.verdict is PRVerdict.READY else {}),
        },
    )
    if draft_cap_stop:
        emit(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, 1, {"repo": ctx.repo, "cause": "watch_cycles"})
    delivery = item.job_record.get(ImplementRecordKey.PR) == str(state.pull)
    if state.is_plan and not delivery:
        job, result, names = RoadmapJob.STAGE, StageResult.STOPPED.value, WATCH_STOP
    else:
        job = RoadmapJob.IMPLEMENT
        result = ImplementResult.STOPPED.value
        names = {**WATCH_STOP, **stop_names(ImplementStep.PULL_REQUEST, None)}
    log_job_result(
        job,
        ctx.repo,
        item.number,
        result,
        failure=klass,
        counts={"pull": state.pull},
        names=names,
        effort=item_effort(held),
    )


def _stop_cause(
    item: Item, state: WatchState, found: WatchVerdict
) -> tuple[str | None, FailureClass, str]:
    """The failed check, the class and the reason of a stop of the row. A fix round that had a
    failure class gives the class of the stop, and the reason names it (`last_failure`, #11284):
    the default classes say that the code failed or that the fix changed nothing, which is not true
    for a round that, for example, got no answer of the model. A conflict takes the class of its last
    fix-conflict round in the same way (`last_conflict_failure`, #11524). A cancelled check and a
    failed check of class `ci_infra` have no fix round (`fix_checks_check`), so they keep the class
    of `_stop_class`, and the reason names the one new try when the item used it (#11599, #11652).
    A verdict label that is not the label of the recorded verdict has its own class and reason: no
    fix round is the cause (`label_mismatch`, #11646)."""
    texts = MESSAGES.roadmap
    if found.verdict is PRVerdict.CONFLICT:
        reason = texts.watch_stop_conflict.format(pull=state.pull, base=state.base_ref)
        last = last_conflict_failure(item.job_record, state.pull, state.base_ref, state.head_sha)
        if last is None:
            return None, FailureClass.CONFLICT, reason
        return None, last, reason + _last_round(last, RoadmapJob.FIX_CONFLICT)
    reviewed = found.verdict is PRVerdict.READY
    if reviewed and state.review is ReviewNext.GIVE_UP:
        reason = texts.watch_stop_no_review.format(pull=state.pull, tries=MAX_REVIEW_TRIES)
        return None, FailureClass.PROVIDER, reason
    if reviewed and (
        mismatch := label_mismatch(item.job_record, state.labels, state.pull, state.head_sha)
    ):
        reason = texts.watch_stop_label.format(
            pull=state.pull,
            held=", ".join(f"`{name}`" for name in mismatch.held),
            verdict=mismatch.verdict,
            label=mismatch.label,
        )
        return None, FailureClass.VERDICT_MISMATCH, reason
    check = None if reviewed else unrepaired_check(state)
    unit = REVIEW_FIX_CHECK if reviewed else fix_checks_check(state) or ""
    last = last_failure(item.job_record, state.pull, state.head_sha, unit)
    if reviewed:
        klass = FailureClass.NO_CHANGE_IN_FIX
        text = texts.watch_stop_unfixed if last else texts.watch_stop_review
        reason = text.format(pull=state.pull)
    else:
        klass = _stop_class(state, check)
        reason = texts.watch_stop_check.format(pull=state.pull, check=check)
        tried = item.job_record.get(ImplementRecordKey.CANCEL_TRY) is not None
        if tried and retry_check(state) is not None:
            reason += texts.watch_stop_one_try
    if last is None:
        return check, klass, reason
    return check, last, reason + _last_round(last, RoadmapJob.FIX_CHECKS)


def _last_round(failure: FailureClass, job: RoadmapJob) -> str:
    """The sentences of a stop on the last fix round of `job`, which ended with `failure`."""
    return MESSAGES.roadmap.watch_stop_last_round.format(failure_class=failure.value, job=job.value)


def _review_stop_marks(item: Item, state: WatchState) -> dict[Any, str | None]:
    """The marks of a stop for the reviews of a head (#5521): the head, which then stops once, and
    a new start for the rounds and the tries, which a retry of a person needs."""
    tries = ReviewTries.read(item.job_record, state.pull, state.head_sha)
    return {
        ReviewRecordKey.STOPPED: f"{state.pull}:{state.head_sha}",
        ReviewRecordKey.ROUNDS: None,
        ReviewRecordKey.TRIES: tries.answer().text(state.pull, state.head_sha),
    }


def _stop_class(state: WatchState, check: str | None) -> FailureClass:
    """The class of the stop for `check`: `ci_infra` for a cancelled check, which is no failure of
    the code, else the class of its name, as the verdict reads it. A failed check of class
    `ci_infra` gets that class from its name (#11652)."""
    cancelled = any(
        item.name == check and item.bucket is CheckBucket.CANCEL
        for item in (state.checks.items if isinstance(state.checks, CheckVerdictSummary) else ())
    )
    if cancelled or check is None:
        return FailureClass.CI_INFRA
    return classify_failure(FailureEvidence(check=check))


def _person_branch_author(
    ctx: _WatchContext, head_ref: str, is_cross_repository: bool
) -> str | None:
    """The first author of the head branch that is not the App, or None when the branch has no
    such commit, when the row has no clone or the head branch, or when the pull request comes from
    a fork (#11293). A failed read logs a WARNING and gives None: a fix unit stays, and the guard
    of the Job's `prepare` container refuses the branch. The one new try goes on (#11652)."""
    if ctx.clone is None or not head_ref or is_cross_repository:
        return None
    try:
        return branch_person_author(ctx.clone, head_ref, operation=_OPERATION)
    except GitOperationError as error:
        logger.warning(
            "Could not read the authors of branch %s of %s: %s",
            head_ref,
            ctx.repo,
            error,
            exc_info=True,
        )
        return None


def _skip_person_branch_steps(
    ctx: _WatchContext,
    state: WatchState,
    steps: tuple[DueStep, ...],
    *,
    pull: int,
    head_ref: str,
    is_cross_repository: bool,
) -> tuple[WatchState, tuple[DueStep, ...]]:
    """`state` with the commit of a person on its head branch and its due steps again, and the one
    comment that says why no fix round runs (#11293). With no fix step or no person's commit, it
    gives `state` and `steps` unchanged."""
    if DueStep.FIX_CHECKS not in steps and DueStep.FIX_CONFLICT not in steps:
        return state, steps
    author = _person_branch_author(ctx, head_ref, is_cross_repository)
    if author is None:
        return state, steps
    state = replace(state, branch_author=author)
    _post_person_branch_comment(ctx, pull, head_ref, author)
    return state, due_steps(state)


def _post_person_branch_comment(ctx: _WatchContext, pull: int, branch: str, author: str) -> None:
    """Post or update the marked comment that says why no fix round runs on a branch with a commit
    by a person (#11293)."""
    post_client_job_comment(
        ctx.repo,
        pull,
        JobComment(
            job=CommentJob.WATCH_PERSON_BRANCH,
            key="person_branch",
            kind=CommentKind.STATE,
            body=MESSAGES.roadmap.watch_person_branch_comment.format(
                number=pull, branch=branch, author=author
            ),
        ),
        client=get_github_session().client,
    )


def _post_draft_readiness_comment(ctx: _WatchContext, pull: int, readiness: Readiness) -> None:
    """Post or update the marked draft-readiness reason comment on `pull` (#7223)."""
    note = MESSAGES.roadmap.watch_draft_readiness_comment.format(
        number=pull,
        repo=ctx.repo,
        answer=readiness.answer.value,
        reason=readiness.reason,
    )
    post_client_job_comment(
        ctx.repo,
        pull,
        JobComment(
            job=CommentJob.DRAFT_READINESS,
            key=CommentJob.DRAFT_READINESS.value,
            kind=CommentKind.STATE,
            body=note,
        ),
        client=get_github_session().client,
    )


def _ready_plan(
    ctx: _WatchContext,
    item: Item,
    pull: int,
    head: str,
    base_ref: str,
    checks: CheckVerdictSummary,
    labels: Sequence[str] = (),
) -> bool:
    """Mark the green plan draft `pull` ready, and record `stage.ready`; True when it marked it.
    A plan that needs a fix stays a draft. Then `draft_readiness` judges the draft that
    `read_ready_draft` reads (#6123): the record can hold one pull request as the plan and as the
    delivery of its item, and `read_draft` takes the kind from the record, so a delivery with a
    task that is not ticked stays a draft. The ledger keeps a refused head in `ready_head`, so the
    row judges that head once. A plan draft
    that is also the delivery of its item (`implement.pr`) takes the guards of the delivery ready
    path (`_delivery_held`): no stop, mode `on`, and no owner label on the pull request (`labels`)
    or the item (#6559). A pull request that merged, closed or got a new head after the read of the
    round is skipped: the next round judges it again (#9273)."""
    if item.job_record.get(StageRecordKey.NEEDS_FIX) == str(pull):
        return False
    if item.job_record.get(ImplementRecordKey.PR) == str(pull) and _delivery_held(item, labels):
        return False
    entry = ctx.recorded_pulls.get(pull)
    if entry is not None and entry.ready_head == head:
        return False
    fresh = get_github_session().client.get_pull_status(ctx.repo, pull)
    if not fresh.is_open_draft or fresh.head_sha != head:
        logger.info(
            "The watch row skips %s#%d: the round read head %s, and now the state is %s, the "
            "draft flag %s and the head %s.",
            ctx.repo,
            pull,
            head[:12],
            fresh.state,
            fresh.draft,
            fresh.head_sha[:12],
        )
        return False
    draft = read_ready_draft(ctx.repo, pull, store=ctx.store, status=fresh, checks=checks)
    if open_defect_lenses(draft.review_records, head):
        # The record came after the read of the row: the next round reads it and logs the lens.
        return False
    readiness = draft_readiness(draft)
    if readiness.answer is not Answer.READY:
        _post_draft_readiness_comment(ctx, pull, readiness)
        if entry is not None:
            entry.ready_head = head
        logger.info(
            "The watch row leaves %s#%d a draft: %s. %s",
            ctx.repo,
            pull,
            readiness.answer.value,
            readiness.reason,
        )
        return False
    # Fresh read: see whether another lane created a Job before this ready write.
    held = ctx.store.item(item.number, fresh=True)
    if held is None or _has_live_unit(held):
        # A row of another lane created a Job for the item after this row read it (#8001).
        return False
    try:
        mark_ready(ctx.repo, pull, expected_head=head, draft=draft)
    except HeadMovedError as moved:
        logger.info("The watch row skips %s#%d: %s", ctx.repo, pull, moved)
        return False
    ctx.store.set_marks(item, {StageRecordKey.READY: str(pull)})
    return True


def _delivery_held(item: Item, labels: Sequence[str]) -> bool:
    """Whether the delivery ready path leaves the delivery of `item` a draft (#6559): the item
    holds a stop, the mode of `roadmap.fix_checks.mode` is not `on`, or an owner label on the pull
    request (`labels`) or the item claims it, as the step `fix-checks` reads a claim."""
    return (
        bool(item.job_record.get(ImplementRecordKey.STOPPED))
        or load_settings().roadmap.fix_checks.mode != "on"
        or has_owner_label(labels)
        or has_owner_label(item.labels)
    )


def _ready_after_fix(ctx: _WatchContext, item: Item, pull: int, head: str) -> bool:
    """Run the ready path of the step `fix-checks` on a delivery draft that the path takes
    (`takes_ready_path`: a fix Job repaired it, or its implement Job ended at the draft) and whose
    checks pass, once for each head (#5027, #6559). The step marks the draft ready only when
    `draft_readiness` answers ready, and only in mode `on`; in mode `plan` it logs the plan. The
    step runs only the ready path: a check that fails after the read of the row gives `skipped`,
    with no repair and no comment (#6018)."""
    entry = ctx.recorded_pulls.get(pull)
    mode = load_settings().roadmap.fix_checks.mode
    if (
        mode == "off"
        or not takes_ready_path(item)
        or (entry is not None and entry.ready_head == head)
    ):
        return False
    report = run_fix_checks(
        ctx.store, ctx.repo, pull, head=head, confirm=mode == "on", ready_only=True
    )
    # The head counts as judged only once the path gave a report, so an error leaves it for the
    # next round (#6559). A review record that holds the head is no judgement of it (#11455).
    if entry is not None and not report.held_by_record:
        entry.ready_head = head
    logger.info("The ready path of fix-checks on %s#%d: %s", ctx.repo, pull, report.to_json())
    return report.result is FixChecksResult.READY


def _item_effort_passes(item: Item) -> bool:
    """Whether `item`'s effort label matches `roadmap.implement.effort` (#5505). An item whose
    effort the next implement round writes counts with that effort, because the checks of its plan
    can pass before that round (#11289)."""
    efforts = {value.casefold() for value in load_settings().roadmap.implement.effort}
    effort = item.effort or missing_effort(item)
    if effort and effort.casefold() in efforts:
        return True
    return any(
        lbl.startswith("effort/") and lbl.removeprefix("effort/").casefold() in efforts
        for lbl in item.labels
    )


def _plan_owned_by_implement(repo: str, item: Item, state: WatchState) -> bool:
    """Whether `due_jobs` routes the Staged `item` head to `implement`, not `ready` (#5505). Only
    for such a head, the row reads the `tasks.md` of the plan at the head: a plan that names a
    workflow file goes to G1, because implement writes the file only after the merge (#9265). A
    read that fails leaves the plan to implement for this round, and the round goes on: implement
    reads the plan again and holds an item whose unmerged plan names a workflow file (#9273)."""
    pull_status = PullStatus(
        state=state.state,
        draft=state.draft,
        merged=state.merged,
        head_sha=state.head_sha,
        base_ref=state.base_ref,
        mergeable=state.mergeable,
        mergeable_state=state.mergeable_state,
        author=state.author,
        labels=state.labels,
    )
    subject = DueSubject(
        item=item,
        pulls={state.pull: pull_status},
        watch_states=(state,),
        effort_passes=_item_effort_passes(item),
    )
    if Job.IMPLEMENT not in due_jobs(subject):
        return False
    try:
        names_workflow = bool(plan_workflows(repo, state.head_sha, item.number))
    except (GitHubOperationError, GitHubRateLimitError, OSError) as exc:
        logger.warning(
            "The watch row cannot read the plan of %s#%d at %s: %s",
            repo,
            state.pull,
            state.head_sha[:12],
            exc,
        )
        return True
    return Job.IMPLEMENT in due_jobs(replace(subject, plan_names_workflow=names_workflow))


def _draft_bot_pull(ctx: _WatchContext, item: Item, pull: int, head: str) -> bool:
    """Convert a ready bot PR to draft and increment `watch.cycles` (#5505). A head that moved after
    the read of the round skips the pull request: the next round judges the new head (#9273)."""
    try:
        mark_draft(ctx.repo, pull, expected_head=head)
    except HeadMovedError as moved:
        logger.info("The watch row skips %s#%d: %s", ctx.repo, pull, moved)
        return False
    next_cycles = increment_watch_cycles(item.job_record, pull)
    ctx.store.set_marks(item, {WatchRecordKey.CYCLES: next_cycles})
    ctx.marked_draft.append(pull)
    return True


_ARCHIVED_PLAN_DIR = re.compile(CONST_OPENSPEC_ARCHIVED_DIR_RE)


def _delivery_plan_merged(store: RoadmapStore, item: Item) -> bool:
    """Whether `item`'s plan is already merged onto the default branch (#8937)."""
    if bool(item.job_record.get(StageRecordKey.READY)):
        return True
    try:
        active = active_folders(store.repository_directories(CONST_OPENSPEC_CHANGES_DIR))
    except GitHubFileNotFoundError, GitHubOperationError, OSError:
        active = {}
    if item.number in active:
        return True
    try:
        archived = folders_by_issue(
            "\n".join(store.repository_directories(CONST_OPENSPEC_ARCHIVE_DIR)),
            _ARCHIVED_PLAN_DIR,
        )
    except GitHubFileNotFoundError, GitHubOperationError, OSError:
        archived = {}
    return item.number in archived


def _has_open_pull(store: RoadmapStore, item_number: int) -> bool:
    """Whether any open pull request on a branch names `item_number`."""
    return any(issue_of_branch(pull.head_ref) == item_number for pull in store.open_pulls())


def _apply_ready_step(
    ctx: _WatchContext,
    *,
    pr_number: int,
    item: Item,
    is_plan: bool,
    is_draft: bool,
    head_sha: str,
    base_ref: str,
    checks: CheckVerdictSummary,
    labels: Sequence[str],
    state: WatchState | None,
) -> None:
    """Apply `DueStep.READY` respecting `due_jobs` ownership for Staged plan items (#5505)."""
    if is_plan:
        # Only a draft needs the mark: a plan that is already ready waits for a person (#9273).
        if not is_draft or (state is not None and _plan_owned_by_implement(ctx.repo, item, state)):
            return
        if _ready_plan(ctx, item, pr_number, head_sha, base_ref, checks, labels):
            ctx.marked_ready.append(pr_number)
    elif is_draft and _ready_after_fix(ctx, item, pr_number, head_sha):
        ctx.marked_ready.append(pr_number)


def _evaluate_non_roadmap_conflict(
    ctx: _WatchContext,
    *,
    pr_number: int,
    head_sha: str,
    base_ref: str,
    default_branch: str,
    is_draft: bool,
    mergeable: bool | None,
    mergeable_state: str,
    author: str,
    head_ref: str,
    author_association: str = "",
    is_cross_repository: bool = False,
    commit_message: str | None = None,
) -> None:
    """Queue `fix-conflict` for a conflicting open same-repo pull request that has no roadmap item.
    A branch with a commit by a person queues no unit and gets one comment (#11293)."""
    if base_ref != default_branch or not merge_conflict(mergeable, mergeable_state):
        return
    settings = load_settings().roadmap
    entry = ctx.recorded_pulls.get(pr_number)
    units_text = entry.conflict_units if entry else None
    conflict_ended = conflict_units_ended(
        units_text,
        pr_number,
        base_ref,
        head_sha,
        settings.implement.continuations_per_item,
    )
    state = WatchState(
        pull=pr_number,
        head_sha=head_sha,
        draft=is_draft,
        base_ref=base_ref,
        mergeable=mergeable,
        mergeable_state=mergeable_state,
        commit_message=commit_message,
        author=author,
        author_association=author_association,
        is_cross_repository=is_cross_repository,
        conflict_repairs=settings.fix_conflict.mode == "on",
        conflict_ended=conflict_ended,
    )
    steps = due_steps(state)
    state, steps = _skip_person_branch_steps(
        ctx,
        state,
        steps,
        pull=pr_number,
        head_ref=head_ref,
        is_cross_repository=is_cross_repository,
    )
    if DueStep.FIX_CONFLICT not in steps:
        return
    ctx.conflict_due.append(FixConflictDue(pr_number, base_ref, head_sha, None, units_text))
    ctx.recorded_pulls[pr_number] = WatchLedgerEntry(
        head=head_sha,
        verdict=PRVerdict.CONFLICT.value,
        base=base_ref,
        ready_head=entry.ready_head if entry else None,
        pre_merge_head=entry.pre_merge_head if entry else None,
        conflict_units=units_text,
    )


def _apply_due_steps(
    ctx: _WatchContext,
    *,
    pr_number: int,
    item: Item,
    is_plan: bool,
    is_draft: bool,
    head_sha: str,
    base_ref: str,
    steps: Sequence[DueStep],
    checks: CheckVerdictSummary,
    labels: Sequence[str] = (),
    state: WatchState | None = None,
) -> None:
    """Execute side-effects for active DueSteps. `labels` are the labels of the pull request."""
    if DueStep.DRAFT in steps and not is_draft:
        _draft_bot_pull(ctx, item, pr_number, head_sha)
        return

    if DueStep.READY in steps:
        _apply_ready_step(
            ctx,
            pr_number=pr_number,
            item=item,
            is_plan=is_plan,
            is_draft=is_draft,
            head_sha=head_sha,
            base_ref=base_ref,
            checks=checks,
            labels=labels,
            state=state,
        )

    if DueStep.STATUS_SYNC in steps:
        pull_open = _has_open_pull(ctx.store, item.number)
        merged = is_plan or _delivery_plan_merged(ctx.store, item)
        sync_status(ctx.store, item, facts_of(item, plan_merged=merged, pull_open=pull_open))
        ctx.recorded_pulls.pop(pr_number, None)


def _pre_merge_details(
    client: GitHubClient, repo: str, changed: ChangedFilesRead, head: str
) -> tuple[str, ...]:
    """The line of each unfinished step before the merge of the change, and of each change folder
    whose `tasks.md` the row cannot read. A file list that cannot be read is one line that names
    the error."""
    if changed.error:
        return (changed.error,)
    details: list[str] = []
    for folder in read_pre_merge(client, repo, changed.files, head):
        if folder.error:
            details.append(f"`{folder.path}`: {folder.error}")
            continue
        details.extend(f"`{folder.path}`: {step.text}" for step in folder.steps)
    return tuple(details)


def _hold_pre_merge(
    ctx: _WatchContext,
    *,
    pr_number: int,
    head_sha: str,
    base_ref: str,
    node_id: str,
    auto_merge: bool,
    title: str,
) -> None:
    """Hold the merge of a pull request whose change names a step before the merge that has not run
    (#8585).

    A plan delivers nothing, so it is no part of the rule. The row identifies a plan pull request by
    its title (`plan_issue`), the same rule as `devops pr check-readiness`, and not by the item
    record, which stays true for a delivery on the plan branch (#11210). The row judges each head
    once and keeps it in `pre_merge_head`, but it reads the gate again on each round while auto-merge
    is armed, because an armed auto-merge merges with no readiness command. A `tasks.md` that cannot
    be read holds the pull request too: it cannot prove the plan clean. A file list that cannot be
    read names no step, so it holds only an armed auto-merge. The row turns off an armed auto-merge
    and keeps one comment that names each unfinished step, and it makes no merge request.
    """
    if plan_issue(title) is not None:
        return
    entry = ctx.recorded_pulls.get(pr_number)
    if entry is not None and entry.pre_merge_head == head_sha and not auto_merge:
        return
    owner, name = ctx.repo.split("/", 1)
    session = get_github_session()
    changed = read_changed_files(owner, name, base_ref, head_sha, session=session)
    details = _pre_merge_details(session.client, ctx.repo, changed, head_sha)
    if entry is not None:
        entry.pre_merge_head = head_sha
    if not details or (changed.error and not auto_merge):
        return
    if auto_merge:
        session.client.disable_auto_merge(node_id)
    post_client_job_comment(
        ctx.repo,
        pr_number,
        JobComment(
            job=CommentJob.PRE_MERGE,
            key=CommentJob.PRE_MERGE.value,
            kind=CommentKind.STATE,
            body=MESSAGES.roadmap.watch_pre_merge_comment.format(
                number=pr_number, head=head_sha[:_HEAD_CHARS], details="\n".join(details)
            ),
        ),
        client=session.client,
    )
    ctx.held_pre_merge.append(pr_number)


def _open_pull_checks(node: Mapping[str, Any]) -> OpenPullChecks:
    """The facts of one GraphQL pull request node that the Renovate repair round reads."""
    commit_nodes = (node.get("commits") or {}).get("nodes") or []
    commit = (commit_nodes[0].get("commit") or {}) if commit_nodes else {}
    contexts = _latest_contexts(_readable_contexts(commit))
    buckets = [(context, _resolve_context_bucket(context)[0]) for context in contexts]
    failed = [context for context, bucket in buckets if bucket is CheckBucket.FAIL]
    ends = [end for run in failed if (end := run.get("completedAt") or run.get("createdAt"))]
    created = node.get("createdAt")
    return OpenPullChecks(
        number=int(node["number"]),
        title=str(node.get("title") or ""),
        author=str((node.get("author") or {}).get("login") or ""),
        head_ref=str(node.get("headRefName") or ""),
        body=str(node.get("body") or ""),
        labels=tuple(
            str(label.get("name") or "") for label in (node.get("labels") or {}).get("nodes") or []
        ),
        created_at=datetime.fromisoformat(created) if created else None,
        failed=tuple(sorted({str(run.get("name") or run.get("context")) for run in failed})),
        failed_at=max(map(datetime.fromisoformat, ends)) if ends else None,
        pending=any(bucket is CheckBucket.PENDING for _, bucket in buckets),
    )


def _process_graphql_nodes(
    ctx: _WatchContext, nodes: list[dict[str, Any]], default_branch: str
) -> None:
    """Process pull request nodes retrieved via GraphQL."""
    for node in nodes:
        pr_number = int(node["number"])
        body = node.get("body") or ""
        base_ref = node.get("baseRefName") or default_branch
        is_draft = bool(node.get("isDraft"))
        head_sha = str(node.get("headRefOid") or "")
        author_login = (node.get("author") or {}).get("login", "")
        author_association = str(node.get("authorAssociation") or "")
        is_cross_repository = bool(node.get("isCrossRepository", False))
        commit_nodes = (node.get("commits") or {}).get("nodes") or []
        commit_node = commit_nodes[0].get("commit") if commit_nodes else {}
        commit_message = commit_node.get("message") if commit_node else None
        mergeable, mergeable_state = _parse_mergeable(node.get("mergeable"))
        head_ref = str(node.get("headRefName") or "")

        plan_item = _find_plan_item(ctx.store, pr_number, head_ref)
        delivery_item = _delivers_an_item(ctx.store, body, base_ref, default_branch)

        if plan_item is not None:
            item = plan_item
            is_plan = True
        elif delivery_item is not None:
            item = delivery_item
            is_plan = False
        else:
            _evaluate_non_roadmap_conflict(
                ctx,
                pr_number=pr_number,
                head_sha=head_sha,
                base_ref=base_ref,
                default_branch=default_branch,
                is_draft=is_draft,
                mergeable=mergeable,
                mergeable_state=mergeable_state,
                author=author_login,
                head_ref=head_ref,
                author_association=author_association,
                is_cross_repository=is_cross_repository,
                commit_message=commit_message,
            )
            continue

        contexts = _readable_contexts(commit_node or {})
        checks = CheckVerdictSummary(items=_parse_contexts(contexts) or [no_checks_reported()])

        label_nodes = (node.get("labels") or {}).get("nodes") or []
        labels = tuple(str(label.get("name") or "") for label in label_nodes)

        try:
            _evaluate_pull(
                ctx,
                pr_number=pr_number,
                item=item,
                is_plan=is_plan,
                head_sha=head_sha,
                base_ref=base_ref,
                is_draft=is_draft,
                mergeable=mergeable,
                mergeable_state=mergeable_state,
                author=author_login,
                head_ref=head_ref,
                author_association=author_association,
                is_cross_repository=is_cross_repository,
                checks=checks,
                commit_message=commit_message,
                labels=labels,
                node_id=str(node.get("id") or ""),
                auto_merge=bool(node.get("autoMergeRequest")),
                title=str(node.get("title") or ""),
            )
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item.number)
            continue


def _collect_rest_candidates(store: RoadmapStore) -> dict[int, tuple[Item | None, bool]]:
    """Gather candidate pull requests for REST processing."""
    candidates: dict[int, tuple[Item | None, bool]] = {}
    for item in store.items():
        plan = recorded_plan(item)
        if plan is not None and item.job_record.get(StageRecordKey.READY) != str(plan.pull):
            candidates[plan.pull] = (item, True)
    for listed in store.open_pulls():
        if listed.number not in candidates:
            candidates[listed.number] = (None, False)
    return candidates


def _resolve_rest_item(
    store: RoadmapStore,
    pr_number: int,
    pull_status: PullStatus,
    known_item: Item | None,
    is_plan_hint: bool,
    default_branch: str,
) -> tuple[Item, bool] | None:
    """Resolve the Item and plan indicator for a REST pull request."""
    if known_item is not None:
        return known_item, is_plan_hint
    plan_item = _find_plan_item(store, pr_number, pull_status.head_ref)
    if plan_item is not None:
        return plan_item, True
    delivery_item = _delivers_an_item(store, pull_status.body, pull_status.base_ref, default_branch)
    if delivery_item is not None:
        return delivery_item, False
    return None


def _record_closed_plan_rest(
    ctx: _WatchContext,
    pr_number: int,
    pull_status: PullStatus,
    known_item: Item | None,
    is_plan_hint: bool,
) -> None:
    """Record a closed stage plan PR during REST fallback, leaving out an item that left (#7363)."""
    if known_item is not None and is_plan_hint:
        try:
            ctx.store.set_marks(known_item, {StageRecordKey.READY: str(pr_number)})
            if pull_status.merged:
                sync_status(ctx.store, known_item, facts_of(known_item, plan_merged=True))
        except GitHubNotAnIssueError as gone:
            gone.require_issue(known_item.number)
        ctx.recorded_pulls.pop(pr_number, None)


def _process_rest_pulls(ctx: _WatchContext, default_branch: str) -> None:
    """Process roadmap pull requests via REST fallback. The row `stage` sets the Status of an item
    whose delivery pull request closed (`sync_statuses`)."""
    client = get_github_session().client
    owner, name = ctx.repo.split("/", 1)
    candidate_prs = _collect_rest_candidates(ctx.store)

    for pr_number, (known_item, is_plan_hint) in candidate_prs.items():
        pull_status: PullStatus = client.get_pull_status(ctx.repo, pr_number)
        # The record of the hinted item names the number. Only the head branch of the pull
        # request proves that it is the plan of that item (#7347).
        if known_item is not None and not _is_plan_of(known_item, pr_number, pull_status.head_ref):
            known_item, is_plan_hint = None, False
        if pull_status.state != "open":
            if known_item is not None and is_plan_hint:
                _record_closed_plan_rest(ctx, pr_number, pull_status, known_item, is_plan_hint)
            else:
                ctx.recorded_pulls.pop(pr_number, None)
            continue

        resolved = _resolve_rest_item(
            ctx.store, pr_number, pull_status, known_item, is_plan_hint, default_branch
        )
        pull_author = getattr(pull_status, "author", "") or ""
        if resolved is None:
            _evaluate_non_roadmap_conflict(
                ctx,
                pr_number=pr_number,
                head_sha=pull_status.head_sha,
                base_ref=pull_status.base_ref,
                default_branch=default_branch,
                is_draft=pull_status.draft,
                mergeable=pull_status.mergeable,
                mergeable_state=pull_status.mergeable_state,
                author=pull_author,
                head_ref=pull_status.head_ref,
                author_association=pull_status.author_association,
                is_cross_repository=pull_status.is_cross_repository,
            )
            continue
        item, is_plan = resolved

        if _failed_head_in_backoff(ctx, pr_number, pull_status.head_sha, pull_status.base_ref):
            continue

        checks = read_check_runs(
            owner,
            name,
            pull_status.head_sha,
            keep_passed=(CONST_FAIL_TO_PASS_CHECK_NAME,),
        )

        try:
            _evaluate_pull(
                ctx,
                pr_number=pr_number,
                item=item,
                is_plan=is_plan,
                head_sha=pull_status.head_sha,
                base_ref=pull_status.base_ref,
                is_draft=pull_status.draft,
                mergeable=pull_status.mergeable,
                mergeable_state=pull_status.mergeable_state,
                author=pull_author,
                head_ref=pull_status.head_ref,
                author_association=pull_status.author_association,
                is_cross_repository=pull_status.is_cross_repository,
                checks=checks,
                labels=pull_status.labels,
                node_id=pull_status.node_id,
                auto_merge=pull_status.auto_merge,
                title=pull_status.title,
            )
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item.number)
            continue


def _check_closed_stage_plans(ctx: _WatchContext) -> None:
    """Check recorded stage plan drafts that are no longer open. A pull request whose head branch
    is not the recorded branch is not the plan of the item, and the row sends no write for it
    (#7347)."""
    client = get_github_session().client
    for item in ctx.store.items():
        plan = recorded_plan(item)
        if plan is None or item.job_record.get(StageRecordKey.READY) == str(plan.pull):
            continue
        plan_pr = plan.pull
        try:
            plan_status = client.get_pull_status(ctx.repo, plan_pr)
        except (GitHubOperationError, GitHubRateLimitError, GitHubNotFoundError, OSError) as exc:
            logger.warning("Could not read pull status for plan PR #%d: %s", plan_pr, exc)
            continue
        if not plan.is_pull(plan_pr, plan_status.head_ref):
            continue
        if not plan_status.is_open_draft:
            try:
                ctx.store.set_marks(item, {StageRecordKey.READY: str(plan_pr)})
                if plan_status.merged:
                    sync_status(ctx.store, item, facts_of(item, plan_merged=True))
            except GitHubNotAnIssueError as gone:
                gone.require_issue(item.number)
                continue
            ctx.recorded_pulls.pop(plan_pr, None)


def _collect_closed_discard_reviews(ctx: _WatchContext) -> None:
    """Collect closed (unmerged) pull requests whose item holds `review.discard` for their head
    so the review launcher finishes the discard (#9129)."""
    client = get_github_session().client
    for item in ctx.store.items():
        discard = (item.job_record.get(ReviewRecordKey.DISCARD) or "").strip()
        if not discard:
            continue
        pull_text, sep, head = discard.partition(":")
        if not sep or not pull_text.isdecimal() or not head:
            continue
        pr_number = int(pull_text)
        if pr_number in ctx.review_due_details:
            continue
        try:
            status = client.get_pull_status(ctx.repo, pr_number)
        except (GitHubOperationError, GitHubRateLimitError, GitHubNotFoundError, OSError) as exc:
            logger.warning("Could not read pull status for discarded PR #%d: %s", pr_number, exc)
            continue
        if status.state.lower() != "closed" or status.merged or status.head_sha != head:
            continue
        ctx.review_due.append(pr_number)
        ctx.review_due_details[pr_number] = ReviewDue(pull=pr_number, head=head, item=item.number)


def _process_poll(ctx: _WatchContext, owner: str, name: str, default_branch: str) -> None:
    """Process the open pull requests of the repository, the reconciling round of the row: one
    GraphQL read, or the REST fallback while the quota is on hold (ADR 0049; #5024)."""
    use_graphql = not _graphql_on_hold()
    graphql_nodes: list[dict[str, Any]] | None = None
    if use_graphql:
        try:
            graphql_nodes = _read_open_pulls_graphql(owner, name)
        except (
            GitHubOperationError,
            GitHubRateLimitError,
            RoadmapRunError,
            OSError,
            KeyError,
        ) as exc:
            logger.warning("GraphQL query failed for %s (%s); falling back to REST", ctx.repo, exc)
            use_graphql = False

    if use_graphql and graphql_nodes is not None:
        ctx.open_pulls = [_open_pull_checks(node) for node in graphql_nodes]
        _process_graphql_nodes(ctx, graphql_nodes, default_branch)
    else:
        _process_rest_pulls(ctx, default_branch)
    _check_closed_stage_plans(ctx)
    _collect_closed_discard_reviews(ctx)


def _restore_due_fix_entries(
    ctx: _WatchContext, prior_pulls: Mapping[int, WatchLedgerEntry]
) -> None:
    """Restore the ledger entry that each due fix-checks pull request held before a poll that
    stopped, so the ledger keeps no new verdict, step mark or failed-head backoff for it, and the
    next round starts its `fix_checks` Job (#11633). A pull request that held no entry gets none."""
    for due in ctx.fix_due:
        prior = prior_pulls.get(due.pull)
        if prior is None:
            ctx.recorded_pulls.pop(due.pull, None)
        else:
            ctx.recorded_pulls[due.pull] = prior


def _run_fix_checks(ctx: _WatchContext, ledger_path: Path) -> FixChecksRound:
    """Start the due fix-checks Jobs. Each due pull request that got no Job, because an exception
    ended the round (#11665) or GitHub did not give its head (#11681), loses its new failed-head
    backoff, so the next round starts its Job. The poll was complete, so the entry keeps the marks
    of the steps that the poll made."""
    settled: set[int] = set()
    try:
        return run_fix_checks_round(
            ctx.repo, ctx.fix_due, now=ctx.current_time, store=ctx.store, settled=settled
        )
    except (KubernetesError, ConfigurationError) as error:
        return round_failed(ctx.repo, error)
    finally:
        missed = [
            entry
            for due in ctx.fix_due
            if due.pull not in settled and (entry := ctx.recorded_pulls.get(due.pull)) is not None
        ]
        for entry in missed:
            entry.next_read_at = None
        if missed:
            WatchLedger(pulls=ctx.recorded_pulls).write(ledger_path)


def _run_conflict_round(
    ctx: _WatchContext,
    default_branch: str,
    ledger_path: Path,
) -> FixChecksRound:
    """Launch due fix-conflict Jobs and persist unlinked conflict units to the ledger."""
    unlinked_units = {
        pr: entry.conflict_units for pr, entry in ctx.recorded_pulls.items() if entry.conflict_units
    }
    before_unlinked = dict(unlinked_units)
    try:
        conflicts = run_fix_conflict_round(
            ctx.repo,
            ctx.conflict_due,
            now=ctx.current_time,
            store=ctx.store,
            unlinked_units=unlinked_units,
        )
    except (KubernetesError, ConfigurationError) as error:
        conflicts = round_failed(ctx.repo, error, metric=None, label="fix-conflict")

    if unlinked_units != before_unlinked:
        for pr_num, units_text in unlinked_units.items():
            prior = ctx.recorded_pulls.get(pr_num)
            if prior is not None:
                ctx.recorded_pulls[pr_num] = prior.model_copy(update={"conflict_units": units_text})
            else:
                ctx.recorded_pulls[pr_num] = WatchLedgerEntry(
                    head="",
                    verdict=PRVerdict.CONFLICT.value,
                    base=default_branch,
                    conflict_units=units_text,
                )
        WatchLedger(pulls=ctx.recorded_pulls).write(ledger_path)
    return conflicts


def _record_review_tries(
    ctx: _WatchContext, due_reviews: Sequence[ReviewDue], reviews: ReviewRound
) -> None:
    """Record the start of each review Job on its item, so a Job that gives no verdict is followed
    by a limited number of others (#5521). A Job that already exists counts too: its start was not
    recorded."""
    for due in due_reviews:
        item = ctx.store.item(due.item) if due.job_name in reviews.started else None
        if item is not None:
            tries = ReviewTries.read(item.job_record, due.pull, due.head).start(ctx.current_time)
            text = tries.text(due.pull, due.head)
            ctx.store.set_marks(item, {ReviewRecordKey.TRIES: text})


def _run_review_launcher_round(ctx: _WatchContext, ledger_path: Path) -> ReviewRound:
    """Launch due review Jobs and persist started review heads to the ledger."""
    due_reviews = tuple(
        ctx.review_due_details[pull] for pull in ctx.review_due if pull in ctx.review_due_details
    )
    try:
        reviews = run_review_round(
            ctx.repo,
            due_reviews,
            now=ctx.current_time,
            recorded_pulls=ctx.recorded_pulls,
        )
    except (KubernetesError, ConfigurationError) as error:
        logger.warning("Review launcher round failed for %s: %s", ctx.repo, error)
        return ReviewRound()
    if reviews.started:
        mode = load_settings().roadmap.review.mode
        if mode == "on":
            _record_review_tries(ctx, due_reviews, reviews)
        if mode == "plan":
            started_names = set(reviews.started)
            for due in due_reviews:
                if due.job_name in started_names and due.pull not in ctx.recorded_pulls:
                    ctx.recorded_pulls[due.pull] = WatchLedgerEntry(
                        head=due.head,
                        verdict=PRVerdict.READY.value,
                        base="main",
                        review_head=due.head,
                    )
        WatchLedger(pulls=ctx.recorded_pulls).write(ledger_path)
    return reviews


def watch_round(
    store: RoadmapStore,
    *,
    repo: str,
    ledger_path: Path,
    clone: Path | None = None,
    repo_dir: Path | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
    dry_run_states: Sequence[WatchState] = (),
) -> WatchRoundResult:
    """Run one tick of the watch row (ADR 0049; #5024, #5505).

    Reads open roadmap pull requests using GraphQL (or REST with ETag during hold),
    tracks state in watch.json with 30-minute failed head backoff, and routes
    steps via due_steps(state). With a `clone`, it reads the authors of a head branch
    when a fix unit would be due, and starts no fix Job for a branch with a commit by a
    person (#11293).
    """
    if dry_run:
        planned = tuple(state.pull for state in dry_run_states if DueStep.DRAFT in due_steps(state))
        dry_res = WatchRoundResult(watched=len(dry_run_states), planned_draft=planned)
        if dry_run_states:
            logger.info("watch dry-run plan: %s", dry_res.to_json())
        return dry_res

    current_time = now or datetime.now(UTC)
    prime_counter(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, [{"repo": repo, "cause": "watch_cycles"}])
    owner, name = repo.split("/", 1)
    default_branch = "main"

    ledger = WatchLedger.read(ledger_path)
    ctx = _WatchContext(
        store=store,
        repo=repo,
        current_time=current_time,
        recorded_pulls=dict(ledger.pulls),
        marked_ready=[],
        failed_heads=[],
        clone=clone,
    )
    prior_pulls = {pull: entry.model_copy() for pull, entry in ctx.recorded_pulls.items()}

    try:
        _process_poll(ctx, owner, name, default_branch)
    except BaseException:
        _restore_due_fix_entries(ctx, prior_pulls)
        raise
    finally:
        WatchLedger(pulls=ctx.recorded_pulls).write(ledger_path)

    emit(ROADMAP_CONFLICTED_PULLS, ctx.total_conflicted, {"repo": repo})
    fixes = _run_fix_checks(ctx, ledger_path)
    conflicts = _run_conflict_round(ctx, default_branch, ledger_path)
    reviews = _run_review_launcher_round(ctx, ledger_path)
    # The REST fallback reads no list of every open pull request with its checks, so a round of it
    # files and closes no repair issue.
    renovate = (
        RenovateRepairRound()
        if ctx.open_pulls is None
        else run_renovate_repair_round(store, ctx.open_pulls, repo=repo, now=current_time)
    )

    return WatchRoundResult(
        watched=ctx.watched_count,
        marked_ready=tuple(ctx.marked_ready),
        marked_draft=tuple(ctx.marked_draft),
        failed_heads=tuple(ctx.failed_heads),
        fix_checks=fixes,
        fix_conflict=conflicts,
        review_due=tuple(ctx.review_due),
        reviews=reviews,
        held_pre_merge=tuple(ctx.held_pre_merge),
        renovate=renovate,
    )
