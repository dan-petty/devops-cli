"""The merge readiness of a pull request, as data (#998, #2442, #2443).

`assess_merge_readiness` judges a pull request that GitHub has read: its mergeable state, its
draft state, its checks, its review threads and the item rules of `roadmap/grounding.py`. It
returns what blocks the merge, each blocker with its kind, what only advises, the checks it read
and the facts the item rules judged. It prints nothing and exits nothing: `devops pr
check-readiness` renders it, and `devops pr ready` and `devops pr monitor` map its kinds to their
own exit codes.

Each `gh` call goes through `runner`, and each read of the GitHub session through `session`, so
a caller (and a test) gives both, as `GitHubRoadmapStore` takes them.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import Any, Literal, NamedTuple
from urllib.parse import urlencode

from pydantic import AliasPath, BaseModel, ConfigDict, Field
from pydantic import ValidationError as MalformedPayloadError

from devops_cli.config.constants import (
    CONST_GH_CLI,
    CONST_GIT_NAME_STATUS_CHANGE_TYPES,
    CONST_GITHUB_COMPARE_FILES_LIMIT,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_PR_CLOSING_ISSUE_LABELS_PAGE,
    CONST_PR_CLOSING_ISSUES_PAGE,
    CONST_PR_FILE_REMOVED_STATUS,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.git.operations import list_changed_files
from devops_cli.github.check_verdict import (
    BranchRules,
    CheckBucket,
    CheckVerdictSummary,
    missing_code_scanning_tools,
    read_branch_rules,
    read_code_scanning_result_tools,
    read_pr_checks,
)
from devops_cli.github.client import CompareFiles, PullRequestFile
from devops_cli.github.error_classifier import gh_http_status
from devops_cli.github.pr_threads import (
    GhRun,
    ReviewThread,
    graphql_args,
    has_non_opener_reply,
    list_pr_review_threads,
)
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.review_records import (
    ReviewRecord,
    ReviewRecordsSummary,
    ReviewVerdict,
    read_pr_review_records,
)
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.models.git import ChangedFile
from devops_cli.roadmap.grounding import (
    ChangedFilesRead,
    ClosingIssue,
    ClosingRead,
    Grounding,
    grounding_blockers,
    plan_blockers,
    plan_issue,
)
from devops_cli.roadmap.pre_merge import read_pre_merge
from devops_cli.roadmap.pull_form import refs_footer_problems


@dataclass(frozen=True)
class ReadinessOptions:
    """What a caller excuses: each option turns its blocker into an advisory."""

    allow_draft: bool = False
    allow_blocked_state: bool = False
    allow_replied_threads: bool = False
    allow_pending_checks: bool = False


class AdvisoryLevel(StrEnum):
    """How an advisory is shown; no advisory changes an exit code."""

    WARNING = "warning"
    INFO = "info"


class BlockerKind(StrEnum):
    """What keeps a pull request from merging; each command maps it to its own exit code."""

    CLOSED = "closed"
    CONFLICT = "conflict"
    MERGEABILITY = "mergeability"
    BRANCH_PROTECTION = "branch_protection"
    DRAFT = "draft"
    CHECKS_FAILING = "checks_failing"
    CHECKS_UNREAD = "checks_unread"
    CODE_SCANNING = "code_scanning"
    CODE_SCANNING_UNREAD = "code_scanning_unread"
    CHECKS_PENDING = "checks_pending"
    THREADS = "threads"
    THREADS_UNREAD = "threads_unread"
    GROUNDING = "grounding"
    READINESS = "readiness"
    READINESS_UNREAD = "readiness_unread"
    PRE_MERGE = "pre_merge"
    DEFECT = "defect"
    DEFECT_UNREAD = "defect_unread"


CHECK_FAILURE_KINDS = frozenset(
    {BlockerKind.CHECKS_FAILING, BlockerKind.CHECKS_UNREAD, BlockerKind.CODE_SCANNING_UNREAD}
)
WAIT_KINDS = frozenset({BlockerKind.CHECKS_PENDING, BlockerKind.MERGEABILITY})
"""The blockers that time alone can clear, so `pr ready` asks its caller to run it again."""
READ_FAILURE_KINDS = frozenset(
    {
        BlockerKind.CHECKS_UNREAD,
        BlockerKind.CODE_SCANNING_UNREAD,
        BlockerKind.THREADS_UNREAD,
        BlockerKind.READINESS_UNREAD,
        BlockerKind.DEFECT_UNREAD,
    }
)

DefectState = Literal["open", "clear"]
ReviewRecordsReader = Callable[[str, int], ReviewRecordsSummary]


class Blocker(NamedTuple):
    """One thing that keeps a pull request from merging, as `check-readiness` prints it."""

    kind: BlockerKind
    text: str


class Advisory(NamedTuple):
    """A fact a person sees beside the verdict, which blocks nothing."""

    level: AdvisoryLevel
    text: str


@dataclass(frozen=True)
class MergeReadiness:
    """The merge-readiness verdict of one pull request.

    `blocking` is what keeps it from merging, in the order it was found, each with its kind.
    `pending_checks` names the checks still running, a blocker unless `allow_pending_checks`
    excused them. `checks` is the read of the head commit's checks, None when the payload names
    no head commit. `threads_to_show` are the review threads that block it, for a caller to list.
    `grounding` is what the item rules judged, None where they do not apply. `no_ci` is true when
    the head reports no check and the rules of the base branch require none, so the missing
    checks block nothing. `review_records` is the summary of the review records that the defect
    verdict read once, None when that read failed or the payload names no head commit (#9906).
    `branch_rules` are the rules of the base branch, None when their read failed.
    """

    blocking: tuple[Blocker, ...] = ()
    advisories: tuple[Advisory, ...] = ()
    pending_checks: tuple[str, ...] = ()
    checks: CheckVerdictSummary | None = None
    threads_to_show: tuple[ReviewThread, ...] = ()
    grounding: Grounding | None = None
    no_ci: bool = False
    defect_state: DefectState | None = None
    review_records: ReviewRecordsSummary | None = None
    branch_rules: BranchRules | None = None

    @property
    def blockers(self) -> tuple[str, ...]:
        """The text of each blocker, as `check-readiness` prints it."""
        return tuple(blocker.text for blocker in self.blocking)

    @property
    def kinds(self) -> frozenset[BlockerKind]:
        """The kinds of blocker the verdict holds."""
        return frozenset(blocker.kind for blocker in self.blocking)

    @property
    def is_ready(self) -> bool:
        """Whether nothing blocks the merge."""
        return not self.blocking


@dataclass
class _Verdict:
    """The verdict being assembled, one concern at a time."""

    blocking: list[Blocker] = field(default_factory=list)
    advisories: list[Advisory] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    checks: CheckVerdictSummary | None = None
    threads: list[ReviewThread] = field(default_factory=list)
    grounding: Grounding | None = None
    no_ci: bool = False
    defect_state: DefectState | None = None
    review_records: ReviewRecordsSummary | None = None
    branch_rules: BranchRules | None = None

    def block(self, kind: BlockerKind, text: str) -> None:
        self.blocking.append(Blocker(kind, text))

    def warn(self, text: str) -> None:
        self.advisories.append(Advisory(AdvisoryLevel.WARNING, text))

    def inform(self, text: str) -> None:
        self.advisories.append(Advisory(AdvisoryLevel.INFO, text))

    def frozen(self) -> MergeReadiness:
        return MergeReadiness(
            blocking=tuple(self.blocking),
            advisories=tuple(self.advisories),
            pending_checks=tuple(self.pending),
            checks=self.checks,
            threads_to_show=tuple(self.threads),
            grounding=self.grounding,
            no_ci=self.no_ci,
            defect_state=self.defect_state,
            review_records=self.review_records,
            branch_rules=self.branch_rules,
        )


CONFLICT_STATES = frozenset({"dirty", "conflicting"})
"""The mergeable states of a pull request whose branch conflicts with its base: `dirty` in REST,
`conflicting` in GraphQL."""


def merge_conflict(mergeable: bool | None, mergeable_state: str) -> bool | None:
    """Whether GitHub reports a merge conflict between a pull request and its base: True for a
    conflict, None while GitHub has not computed the state, and False else. A branch that is only
    behind its base has no conflict. `devops pr check-readiness` and the Service row
    `pr_conflicts` judge a conflict with this one function (#4027)."""
    if mergeable is False or mergeable_state in CONFLICT_STATES:
        return True
    if mergeable is None or mergeable_state in ("unknown", ""):
        return None
    return False


def _judge_mergeable(
    verdict: _Verdict, pr_data: dict[str, Any], pr_num: int, allow_blocked_state: bool
) -> None:
    """Judge GitHub's mergeable state: closed, conflicting, unknown and blocked block.

    `behind` blocks nothing: GitHub merges a branch behind its base unless a ruleset requires an
    up-to-date branch, and then it reports `blocked`.
    """
    if pr_data.get("state", "").lower() == "closed":
        verdict.block(BlockerKind.CLOSED, f"PR #{pr_num} is closed without being merged.")
        return

    mergeable = pr_data.get("mergeable")
    mergeable_state = pr_data.get("mergeable_state", "")
    base_ref = pr_data.get("base", {}).get("ref", "")

    conflict = merge_conflict(mergeable, mergeable_state)
    if conflict:
        verdict.block(
            BlockerKind.CONFLICT,
            f"PR #{pr_num} has merge conflicts with base branch '{base_ref}'.",
        )
    elif conflict is None:
        verdict.block(
            BlockerKind.MERGEABILITY,
            f"PR #{pr_num} mergeability is unresolved or still calculating on GitHub "
            f"(mergeable: {mergeable}, state: '{mergeable_state}').",
        )
    elif mergeable_state == "blocked" and allow_blocked_state:
        verdict.warn(
            f"PR #{pr_num} merge state is currently 'blocked' by branch protection or pending checks."
        )
    elif mergeable_state == "blocked":
        verdict.block(
            BlockerKind.BRANCH_PROTECTION,
            f"PR #{pr_num} merge state is blocked by GitHub branch protection or checks "
            "(state: 'blocked').",
        )


def _judge_draft(verdict: _Verdict, pr_data: dict[str, Any], pr_num: int, allow: bool) -> None:
    """A draft cannot be merged, so it is a blocker rather than a warning.

    GitHub still reports `mergeable_state: clean` for one, which is how a draft passed this check
    and was reported ready.
    """
    if not pr_data.get("draft", False):
        return
    if allow:
        verdict.warn(f"PR #{pr_num} is in draft status and cannot be merged as-is.")
    else:
        verdict.block(
            BlockerKind.DRAFT, f"PR #{pr_num} is in draft status; GitHub refuses to merge a draft."
        )


def _read_rules(owner: str, repo_name: str, base: str, reads: _Reads) -> BranchRules | None:
    """The rules of branch `base`, or None when their read fails. A read of the rules that fails
    names no required check and no code scanning tool: the pending check stays, since unread rules
    are no proof that no check is required (#7508)."""
    try:
        session = reads.session or get_github_session()
        return read_branch_rules(session, f"{owner}/{repo_name}", base)
    except GitHubOperationError:
        return None


def _judge_checks(
    verdict: _Verdict,
    head_sha: str,
    pr_num: int,
    owner: str,
    repo_name: str,
    base: str,
    rules: BranchRules | None,
    reads: _Reads,
) -> None:
    """Failing or unread checks block; running ones block unless excused.

    `gh pr checks` reads the checks (#7508). A head commit that reports no check is no blocker
    where the rules of branch `base` require no check (#5144, #5408). A payload that names no
    head commit is no read of the checks: it fails closed, as a failed check read does (#4927)."""
    if not head_sha:
        verdict.block(
            BlockerKind.CHECKS_UNREAD,
            f"PR #{pr_num} check verification failed closed: the pull request read gave no head "
            "commit.",
        )
        return
    checks = read_pr_checks(pr_num, f"{owner}/{repo_name}", runner=reads.runner)
    verdict.checks = checks
    if checks.unread_reason:
        verdict.block(
            BlockerKind.CHECKS_UNREAD,
            f"PR #{pr_num} check verification failed closed: {checks.unread_reason}",
        )
        return

    failing = sorted(
        item.name
        for item in checks.items
        if item.bucket in (CheckBucket.FAIL, CheckBucket.CANCEL, CheckBucket.UNREAD)
    )
    pending = sorted(item.name for item in checks.items if item.bucket == CheckBucket.PENDING)
    if failing:
        verdict.block(
            BlockerKind.CHECKS_FAILING,
            f"PR #{pr_num} has {len(failing)} failing check(s): {', '.join(failing)}.",
        )
    if checks.reports_nothing and rules is not None and not rules.required_checks:
        verdict.no_ci = True
        verdict.inform(
            MESSAGES.pr.readiness_no_ci.format(
                repo=f"{owner}/{repo_name}", number=pr_num, base=base
            )
        )
        return
    verdict.pending.extend(pending)
    if not pending:
        return
    message = f"PR #{pr_num} has {len(pending)} check(s) still running: {', '.join(pending)}."
    if reads.options.allow_pending_checks:
        verdict.warn(message)
    else:
        verdict.block(BlockerKind.CHECKS_PENDING, message)


def _judge_code_scanning(
    verdict: _Verdict,
    head_sha: str,
    pr_num: int,
    owner: str,
    repo_name: str,
    rules: BranchRules | None,
    reads: _Reads,
) -> None:
    """A required code scanning tool with no result on the head blocks, with the fix.

    The rules of the base branch name the tools (#10974). While checks are still pending, the
    result check run may not exist yet, so the check waits before reporting a missing tool. A read
    of the head check runs that fails is no proof that a tool holds a result, so it blocks and names
    no tool. Rules that cannot be read name no tool, so they block nothing here."""
    if rules is None or not rules.code_scanning_tools or verdict.pending:
        return
    results = read_code_scanning_result_tools(owner, repo_name, head_sha, session=reads.session)
    if results.unread_reason:
        verdict.block(
            BlockerKind.CODE_SCANNING_UNREAD,
            MESSAGES.pr.code_scanning_unread.format(number=pr_num, reason=results.unread_reason),
        )
        return
    for tool in missing_code_scanning_tools(rules.code_scanning_tools, results.tools):
        verdict.block(
            BlockerKind.CODE_SCANNING,
            MESSAGES.pr.code_scanning_absent.format(number=pr_num, tool=tool),
        )


def _judge_threads(
    verdict: _Verdict, pr_num: int, owner: str, repo_name: str, reads: _Reads
) -> None:
    """Unresolved review threads block; with `allow_replied_threads`, only unreplied ones do.

    A thread read that fails is a blocker that names it (#797).
    """
    try:
        unresolved = list_pr_review_threads(
            owner, repo_name, pr_num, unresolved_only=True, runner=reads.runner
        )
    except GitHubOperationError as exc:
        verdict.block(
            BlockerKind.THREADS_UNREAD,
            f"Could not retrieve review threads for PR #{pr_num}: {exc}",
        )
        return
    if not unresolved:
        return
    if not reads.options.allow_replied_threads:
        verdict.threads.extend(unresolved)
        verdict.block(
            BlockerKind.THREADS,
            f"PR #{pr_num} has {len(unresolved)} unresolved review discussion thread(s).",
        )
        return
    replied = [thread for thread in unresolved if has_non_opener_reply(thread)]
    unreplied = [thread for thread in unresolved if not has_non_opener_reply(thread)]
    if replied:
        verdict.inform(
            f"PR #{pr_num} has {len(replied)} review discussion thread(s) with replies "
            "awaiting reviewer resolution."
        )
    if unreplied:
        verdict.threads.extend(unreplied)
        verdict.block(
            BlockerKind.THREADS,
            f"PR #{pr_num} has {len(unreplied)} unreplied review discussion thread(s).",
        )


def _gh_failure(res: Any) -> str:
    """Name a failed `gh` call by its own message, bounded for the blocker that repeats it."""
    return ((res.stderr or "").strip() or f"exit code {res.returncode}")[
        :CONST_MAX_ERROR_DETAIL_LENGTH
    ]


def _to_pull_request_file(entry: ChangedFile) -> PullRequestFile:
    """Convert a local diff entry into GitHub's `PullRequestFile` vocabulary (#7321)."""
    status = (
        CONST_PR_FILE_REMOVED_STATUS
        if entry.change_type == CONST_GIT_NAME_STATUS_CHANGE_TYPES["D"]
        else entry.change_type
    )
    return PullRequestFile(
        filename=entry.path,
        status=status,
        previous_filename=entry.old_path,
    )


def complete_compare_files(
    compared: CompareFiles, head: str, *, repo_root: Path | None = None
) -> CompareFiles:
    """Complete a compare answer at `CONST_GITHUB_COMPARE_FILES_LIMIT` with the local three-dot
    diff at the compare's merge base, keeping `compared` when the local diff lists no file (#7321).
    """
    if not compared.truncated or not compared.merge_base or not head:
        return compared
    local = list_changed_files(repo_root or find_repo_root(), compared.merge_base, head)
    if not local:
        return compared
    return CompareFiles(
        files=[_to_pull_request_file(entry) for entry in local],
        truncated=False,
        merge_base=compared.merge_base,
    )


def read_changed_files(
    owner: str,
    repo_name: str,
    base: str,
    head: str,
    *,
    session: GitHubSession | None = None,
    repo_root: Path | None = None,
) -> ChangedFilesRead:
    """Read the files a pull request changes, keeping a failure for the caller.

    The files are the compare of the base branch `base` and the head commit `head`. GitHub
    compares from the merge base of the two, so this is the diff a squash merge applies. The
    payload's `base.sha` is not used: GitHub does not move it when a merge commit moves the merge
    base, and the pull request's own file list keeps that stale base too (#2530). GitHub keeps the
    head commit of a fork's pull request in the base repository, so `head` is a commit sha for a
    fork too. When the compare answer holds `CONST_GITHUB_COMPARE_FILES_LIMIT` files, it is
    completed from the local three-dot diff at the compare's merge base (#7321).
    """
    try:
        client = (session or get_github_session()).client
        compared = client.get_compare_files(f"{owner}/{repo_name}", base, head)
        completed = complete_compare_files(compared, head, repo_root=repo_root)
        return ChangedFilesRead(completed.files, completed.truncated)
    except GitHubOperationError as exc:
        return ChangedFilesRead([], truncated=False, error=str(exc))


def _base_has_change_folders(
    pr_data: dict[str, Any], owner: str, repo_name: str, runner: GhRun
) -> bool:
    """Whether the base commit holds the OpenSpec change directory, raising when GitHub can't say.

    A 404 means the repository keeps no change folders. Only the answer matters, so `--silent`
    drops the listing.
    """
    base = pr_data.get("base") or {}
    query = urlencode({"ref": str(base.get("sha") or base.get("ref") or "")})
    res = runner(
        [
            CONST_GH_CLI,
            "api",
            "--silent",
            f"repos/{owner}/{repo_name}/contents/{CONST_OPENSPEC_CHANGES_DIR}?{query}",
        ],
        check=False,
        quiet=True,
    )
    if res.returncode == 0:
        return True
    if gh_http_status(res.stderr or "") == HTTPStatus.NOT_FOUND:
        return False
    raise GitHubOperationError(_gh_failure(res))


class _ClosingReferences(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    total_count: int = Field(alias="totalCount")
    nodes: list[ClosingIssue] = Field(default_factory=list)


class _ClosingIssuesPayload(BaseModel):
    model_config = ConfigDict(frozen=True, populate_by_name=True)

    references: _ClosingReferences = Field(
        validation_alias=AliasPath("data", "repository", "pullRequest", "closingIssuesReferences")
    )


# GitHub fills `closingIssuesReferences` from the closing keywords of a PR into the default
# branch and from the issues linked to it by hand; it closes each one when the PR merges.
_CLOSING_ISSUES_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!, $issues: Int!, $labels: Int!) {"
    " repository(owner: $owner, name: $name) { pullRequest(number: $number) {"
    " closingIssuesReferences(first: $issues) { totalCount nodes { number state"
    " repository { nameWithOwner } labels(first: $labels) { nodes { name } } } } } } }"
)


def closing_issues_args(owner: str, repo_name: str, pr_num: int) -> list[str]:
    """The `gh api graphql` arguments that read the issues PR `pr_num` closes when it merges."""
    variables = {
        "owner": owner,
        "name": repo_name,
        "number": pr_num,
        "issues": CONST_PR_CLOSING_ISSUES_PAGE,
        "labels": CONST_PR_CLOSING_ISSUE_LABELS_PAGE,
    }
    return [CONST_GH_CLI, *graphql_args(_CLOSING_ISSUES_QUERY, variables)]


def _graphql_error(reply: Any) -> str:
    """The first error a GraphQL reply names; empty when it names none."""
    errors = reply.get("errors") if isinstance(reply, dict) else None
    if not isinstance(errors, list) or not errors:
        return ""
    first = errors[0]
    message = first.get("message") if isinstance(first, dict) else first
    return str(message or "GraphQL error")[:CONST_MAX_ERROR_DETAIL_LENGTH]


def read_closing_issues(
    owner: str, repo_name: str, pr_num: int, *, runner: GhRun = run_gh
) -> ClosingRead:
    """Read the issues the PR closes when it merges, in one GraphQL request."""
    res = runner(closing_issues_args(owner, repo_name, pr_num), check=False, quiet=True)
    if res.returncode != 0:
        return ClosingRead(error=_gh_failure(res))
    try:
        reply = json.loads(res.stdout or "null")
        if error := _graphql_error(reply):
            return ClosingRead(error=error)
        references = _ClosingIssuesPayload.model_validate(reply).references
    except (json.JSONDecodeError, MalformedPayloadError) as exc:
        return ClosingRead(error=f"malformed reply: {exc}"[:CONST_MAX_ERROR_DETAIL_LENGTH])
    return ClosingRead(tuple(references.nodes), references.total_count)


def _branch_ref(pr_data: dict[str, Any], side: str) -> str:
    """The branch name on one side (`head` or `base`) of a pull request."""
    return str((pr_data.get(side) or {}).get("ref") or "")


def _default_branch(pr_data: dict[str, Any]) -> str:
    """The default branch of the PR's base repository; empty when the payload names none."""
    base = pr_data.get("base") or {}
    return str((base.get("repo") or {}).get("default_branch") or "")


def _judge_grounding(
    verdict: _Verdict,
    pr_data: dict[str, Any],
    pr_num: int,
    owner: str,
    repo_name: str,
    changed: ChangedFilesRead,
    runner: GhRun,
) -> bool:
    """Hold a PR to the open Items it delivers, where the base holds `openspec/changes/`.

    A lookup of the change directory that fails for any reason but a 404 can't rule grounding
    out, so the rules still apply and the failure is a blocker. Where grounding does not apply,
    an unread or a truncated file list is a warning, since only the perimeter advisory reads it.

    A compare answer that holds GitHub's limit of files can be truncated, so no rule that reads
    the file list judges it: one blocker names the limit, and the rules of a plan body and of the
    issues the PR closes still apply (#2530).

    A `Refs #` line of the final paragraph of the body blocks, for a plan and for a delivery: the
    release pull request closes the issue that the line names (#9517).

    It returns whether the rules apply, which the gate over the steps before the merge reads: a
    repository that keeps no change folder has no such step.
    """
    try:
        applies = _base_has_change_folders(pr_data, owner, repo_name, runner)
    except GitHubOperationError as exc:
        applies = True
        verdict.block(
            BlockerKind.GROUNDING,
            MESSAGES.pr.grounding_changes_dir_unread.format(
                number=pr_num, path=CONST_OPENSPEC_CHANGES_DIR, error=exc
            ),
        )
    if not applies:
        if changed.error:
            verdict.warn(
                MESSAGES.pr.changed_files_unread.format(number=pr_num, error=changed.error)
            )
        elif changed.truncated:
            verdict.warn(
                MESSAGES.pr.changed_files_truncated.format(
                    number=pr_num, limit=CONST_GITHUB_COMPARE_FILES_LIMIT
                )
            )
        return applies
    repo = f"{owner}/{repo_name}"
    body = str(pr_data.get("body") or "")
    for text in refs_footer_problems(body):
        verdict.block(BlockerKind.GROUNDING, text)
    grounding = Grounding(
        pr_num, owner, repo, _branch_ref(pr_data, "base"), _default_branch(pr_data), changed
    )
    if (planned := plan_issue(str(pr_data.get("title") or ""))) is not None:
        # A plan delivers no item: it closes nothing, so no closing issue is read (#3280).
        verdict.grounding = grounding
        texts = (
            [MESSAGES.pr.grounding_files_unread.format(number=pr_num, error=changed.error)]
            if changed.error
            else plan_blockers(pr_num, planned, body, changed, grounding.base)
        )
        for text in texts:
            verdict.block(BlockerKind.GROUNDING, text)
        return applies
    if grounding.into_default:
        grounding = grounding._replace(
            closing=read_closing_issues(owner, repo_name, pr_num, runner=runner)
        )
    verdict.grounding = grounding
    for text in grounding_blockers(grounding):
        verdict.block(BlockerKind.GROUNDING, text)
    return applies


def _judge_pre_merge(
    verdict: _Verdict,
    pr_data: dict[str, Any],
    owner: str,
    repo_name: str,
    changed: ChangedFilesRead,
    session: GitHubSession | None,
    applies: bool,
) -> None:
    """Hold a delivery whose change names a step before the merge that has not run (#8585).

    A plan delivers nothing, so it gets no such blocker. A file list that is unread or truncated
    cannot be judged, and the item rules already block it. Each change folder of the pull request
    gives one blocker that names its unfinished steps, and a read that fails gives one that names
    the path and the error.
    """
    if not applies or not changed.complete:
        return
    if plan_issue(str(pr_data.get("title") or "")) is not None:
        return
    client = (session or get_github_session()).client
    head = str(pr_data.get("head", {}).get("sha") or "")
    for folder in read_pre_merge(client, f"{owner}/{repo_name}", changed.files, head):
        if folder.error:
            verdict.block(
                BlockerKind.PRE_MERGE,
                MESSAGES.pr.pre_merge_unread.format(path=folder.path, error=folder.error),
            )
            continue
        verdict.block(
            BlockerKind.PRE_MERGE,
            MESSAGES.pr.pre_merge_steps.format(
                folder=folder.path,
                count=len(folder.steps),
                steps="; ".join(step.text for step in folder.steps),
            ),
        )


def perimeter_advisory(files: list[PullRequestFile], repo_root: Path) -> Advisory | None:
    """A warning naming the unexpired review.toml suppressions of `repo_root` whose path one of
    `files` touches, for a person to re-check each reason; None when none does."""
    from devops_cli.ai.review.path_classes import load_review_config
    from devops_cli.review.suppression import (
        covering_suppressions,
        format_covering_suppressions,
        load_review_suppressions,
    )

    if not files:
        return None
    config = load_review_config(repo_root=repo_root)
    covering = covering_suppressions(
        [entry.filename for entry in files], load_review_suppressions(config)
    )
    if not covering:
        return None
    return Advisory(AdvisoryLevel.WARNING, format_covering_suppressions(covering))


def _record_last_write(record: ReviewRecord) -> datetime:
    """UTC last-write time of `record`, preferring `updated_at` over `created_at` (#9907)."""
    ts = record.updated_at or record.created_at
    if ts is None:
        return datetime.min.replace(tzinfo=UTC)
    return ts.astimezone(UTC) if ts.tzinfo is not None else ts.replace(tzinfo=UTC)


def _judge_defects(
    verdict: _Verdict,
    head_sha: str,
    pr_num: int,
    owner: str,
    repo_name: str,
    reads: _Reads,
) -> None:
    """Derive the defect verdict on `head_sha` from head-bound review records (#9907)."""
    if not head_sha:
        return
    repo = f"{owner}/{repo_name}"
    try:
        if reads.review_records_reader is not None:
            summary = reads.review_records_reader(repo, pr_num)
        else:
            client = (reads.session or get_github_session()).client
            summary = read_pr_review_records(repo, pr_num, client=client, head=head_sha)
    except (DevOpsCLIError, OSError) as exc:
        verdict.block(
            BlockerKind.DEFECT_UNREAD,
            MESSAGES.pr.defect_unread.format(number=pr_num, error=exc),
        )
        return

    verdict.review_records = summary
    current = [rec for rec in summary.records if rec.head == head_sha]
    if not current:
        verdict.defect_state = "clear"
        return
    latest_time = max(_record_last_write(rec) for rec in current)
    latest = [rec for rec in current if _record_last_write(rec) == latest_time]
    if any(rec.verdict is ReviewVerdict.DEFECTS for rec in latest):
        verdict.defect_state = "open"
        verdict.block(
            BlockerKind.DEFECT,
            MESSAGES.pr.defect_open.format(number=pr_num, head=head_sha),
        )
        return
    verdict.defect_state = "clear"


@dataclass(frozen=True)
class _Reads:
    """How the verdict reads GitHub, and what its caller excuses."""

    options: ReadinessOptions
    runner: GhRun
    session: GitHubSession | None
    review_records_reader: ReviewRecordsReader | None = None


def assess_merge_readiness(
    pr_data: dict[str, Any],
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    options: ReadinessOptions | None = None,
    runner: GhRun = run_gh,
    session: GitHubSession | None = None,
    review_root: Path | None = None,
    review_records_reader: ReviewRecordsReader | None = None,
) -> MergeReadiness:
    """Judge pull request `pr_num`, whose REST payload is `pr_data`, for merge readiness.

    It reads the rules of the base branch, the checks with `gh pr checks`, the check runs of the
    head where those rules name a code scanning tool, the unresolved review threads, the review
    records on the head commit, the changed files and, where the item rules apply, the base's
    change directory and the issues the PR closes. `review_root` is the checkout whose review.toml
    suppressions the perimeter advisory reads; without it, the repository of the working directory,
    found only when the PR changes a file. The advisory does not judge a file list that holds
    GitHub's limit of files (#2530). A merged PR is ready and nothing is read.
    """
    if pr_data.get("merged") is True:
        return MergeReadiness()
    reads = _Reads(options or ReadinessOptions(), runner, session, review_records_reader)
    verdict = _Verdict()
    _judge_mergeable(verdict, pr_data, pr_num, reads.options.allow_blocked_state)
    _judge_draft(verdict, pr_data, pr_num, reads.options.allow_draft)
    head_sha = str(pr_data.get("head", {}).get("sha") or "")
    base = _branch_ref(pr_data, "base")
    root = review_root or find_repo_root()
    changed = read_changed_files(owner, repo_name, base, head_sha, session=session, repo_root=root)
    verdict.branch_rules = _read_rules(owner, repo_name, base, reads)
    _judge_checks(verdict, head_sha, pr_num, owner, repo_name, base, verdict.branch_rules, reads)
    _judge_code_scanning(verdict, head_sha, pr_num, owner, repo_name, verdict.branch_rules, reads)
    _judge_threads(verdict, pr_num, owner, repo_name, reads)
    _judge_defects(verdict, head_sha, pr_num, owner, repo_name, reads)
    applies = _judge_grounding(verdict, pr_data, pr_num, owner, repo_name, changed, runner)
    _judge_pre_merge(verdict, pr_data, owner, repo_name, changed, session, applies)
    if changed.files and not changed.truncated:
        advisory = perimeter_advisory(changed.files, root)
        if advisory is not None:
            verdict.advisories.append(advisory)
    return verdict.frozen()


def code_scanning_blockers(
    pr_data: dict[str, Any],
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    session: GitHubSession | None = None,
) -> tuple[Blocker, ...]:
    """The code scanning blockers of pull request `pr_num`, whose REST payload is `pr_data`: the
    blocker of each required code scanning tool that holds no result on the head, and the blocker
    of a failed read of the head check runs.

    `devops pr ready` reads them for a pull request that is already ready, which no draft verdict
    judges (#10974). A merged pull request blocks nothing.
    """
    if pr_data.get("merged") is True:
        return ()
    reads = _Reads(ReadinessOptions(), run_gh, session)
    verdict = _Verdict()
    head_sha = str(pr_data.get("head", {}).get("sha") or "")
    rules = _read_rules(owner, repo_name, _branch_ref(pr_data, "base"), reads)
    _judge_code_scanning(verdict, head_sha, pr_num, owner, repo_name, rules, reads)
    return tuple(verdict.blocking)
