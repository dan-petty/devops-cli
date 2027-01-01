"""Fail-closed PR check verdict classification and aggregation."""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Iterator
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, NamedTuple, Protocol

from pydantic import BaseModel, Field

from devops_cli.config.constants import (
    CONST_GH_CHECK_BUCKET_CANCEL,
    CONST_GH_CHECK_BUCKET_FAIL,
    CONST_GH_CHECK_BUCKET_PASS,
    CONST_GH_CHECK_BUCKET_PENDING,
    CONST_GH_CHECK_BUCKET_SKIPPING,
    CONST_GH_CHECK_BUCKET_UNREAD,
    CONST_GH_CLI,
    CONST_MAX_ERROR_DETAIL_LENGTH,
)
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE
from devops_cli.exceptions.git import GitHubOperationError, GitHubUnauthenticatedError
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.session import get_github_session

logger = logging.getLogger(__name__)

# The start of the error that `gh pr checks` prints for a head with no check:
# "no checks reported on the '<branch>' branch" (cli/cli, pkg/cmd/pr/checks/checks.go).
_NO_CHECKS_REPORTED: Final[str] = "no checks reported"


class CheckBucket(StrEnum):
    """Canonical classification bucket for CI checks and commit statuses."""

    PASS = CONST_GH_CHECK_BUCKET_PASS
    FAIL = CONST_GH_CHECK_BUCKET_FAIL
    PENDING = CONST_GH_CHECK_BUCKET_PENDING
    SKIPPING = CONST_GH_CHECK_BUCKET_SKIPPING
    CANCEL = CONST_GH_CHECK_BUCKET_CANCEL
    UNREAD = CONST_GH_CHECK_BUCKET_UNREAD


BUCKET_CLASSIFIER_MAP: Final[dict[str, CheckBucket]] = {
    "pass": CheckBucket.PASS,
    "success": CheckBucket.PASS,
    "fail": CheckBucket.FAIL,
    "failure": CheckBucket.FAIL,
    "error": CheckBucket.FAIL,
    "timed_out": CheckBucket.FAIL,
    "action_required": CheckBucket.FAIL,
    "startup_failure": CheckBucket.FAIL,
    "stale": CheckBucket.FAIL,
    "pending": CheckBucket.PENDING,
    "in_progress": CheckBucket.PENDING,
    "queued": CheckBucket.PENDING,
    "waiting": CheckBucket.PENDING,
    "requested": CheckBucket.PENDING,
    "skipping": CheckBucket.SKIPPING,
    "skipped": CheckBucket.SKIPPING,
    "neutral": CheckBucket.SKIPPING,
    "cancel": CheckBucket.CANCEL,
    "cancelled": CheckBucket.CANCEL,
}
_BUCKET_NAME_MAP: Final[dict[str, CheckBucket]] = BUCKET_CLASSIFIER_MAP


class PRCheckItem(BaseModel):
    """Structured representation of a single PR check run or commit status."""

    name: str
    state: str = ""
    bucket: CheckBucket = CheckBucket.UNREAD
    workflow: str = ""
    link: str = ""
    check_suite_id: int = 0


class CheckVerdictSummary(BaseModel):
    """Aggregated verdict summary of all check runs for a pull request."""

    items: list[PRCheckItem] = Field(default_factory=list)
    unread_reason: str = ""

    @property
    def pass_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.PASS)

    @property
    def fail_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.FAIL)

    @property
    def pending_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.PENDING)

    @property
    def skipping_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.SKIPPING)

    @property
    def cancel_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.CANCEL)

    @property
    def unread_count(self) -> int:
        return sum(1 for c in self.items if c.bucket == CheckBucket.UNREAD)

    @property
    def exit_code(self) -> int:
        """Fail-closed exit code.

        0: all checks are pass or skipping (and read succeeded)
        8: one or more checks pending (matching GitHub CLI exit 8 convention)
        1: one or more checks failing, cancelled, or unread
        """
        if self.unread_count > 0 or bool(self.unread_reason):
            return 1
        if self.fail_count > 0 or self.cancel_count > 0:
            return 1
        if self.pending_count > 0:
            return 8
        return 0

    @property
    def is_passing(self) -> bool:
        return self.exit_code == 0

    @property
    def reports_nothing(self) -> bool:
        """Whether the commit reports no check run and no commit status: the one item is the
        pending stand-in for them (#3767)."""
        return not self.unread_reason and self.items == [no_checks_reported()]


def no_checks_reported() -> PRCheckItem:
    """The pending item that stands for a commit that reports no check run and no commit status,
    since a check can still start."""
    return PRCheckItem(name="no checks reported", bucket=CheckBucket.PENDING, state="pending")


def _normalize_token(val: Any) -> str:
    """Normalize string token for bucket lookup."""
    if val is None:
        return ""
    return str(val).strip().lower()


def _resolve_bucket(
    bucket_str: str,
    conclusion_str: str,
    status_str: str,
) -> tuple[CheckBucket, str]:
    """Resolve matched check bucket and fallback state name."""
    if bucket_str in BUCKET_CLASSIFIER_MAP:
        return BUCKET_CLASSIFIER_MAP[bucket_str], bucket_str
    if status_str in {"in_progress", "queued", "waiting", "requested", "pending"}:
        return CheckBucket.PENDING, status_str
    if conclusion_str in BUCKET_CLASSIFIER_MAP:
        return BUCKET_CLASSIFIER_MAP[conclusion_str], conclusion_str
    if status_str in BUCKET_CLASSIFIER_MAP:
        return BUCKET_CLASSIFIER_MAP[status_str], status_str
    return CheckBucket.UNREAD, "unknown"


def classify_check_item(
    name: str,
    bucket: str | None = None,
    state: str | None = None,
    conclusion: str | None = None,
    status: str | None = None,
    workflow: str = "",
    link: str = "",
    check_suite_id: int = 0,
) -> PRCheckItem:
    """Classify check run attributes into a typed PRCheckItem."""
    b_norm = _normalize_token(bucket)
    c_norm = _normalize_token(conclusion)
    raw_status = status if status is not None else state
    s_norm = _normalize_token(raw_status)
    matched_bucket, default_state = _resolve_bucket(b_norm, c_norm, s_norm)
    resolved_state = state if state else default_state
    resolved_name = name if name else "unknown"
    return PRCheckItem(
        name=resolved_name,
        state=resolved_state,
        bucket=matched_bucket,
        workflow=workflow,
        link=link,
        check_suite_id=check_suite_id,
    )


def _entry_to_check_item(entry: dict[str, Any]) -> PRCheckItem:
    """Convert a single parsed JSON entry into a PRCheckItem."""
    return classify_check_item(
        name=str(entry.get("name") or "unknown"),
        bucket=entry.get("bucket"),
        state=entry.get("state"),
        workflow=str(entry.get("workflow") or ""),
        link=str(entry.get("link") or ""),
    )


def _check_run_dict_to_item(cr: dict[str, Any]) -> PRCheckItem:
    """Convert a REST check-run dict into a PRCheckItem."""
    return classify_check_item(
        name=str(cr.get("name") or "unknown"),
        conclusion=cr.get("conclusion"),
        status=cr.get("status"),
        workflow=str(cr.get("app", {}).get("name") or ""),
        link=str(cr.get("html_url") or ""),
        check_suite_id=int(((cr.get("check_suite") or {}).get("id")) or 0),
    )


def _parse_gh_checks_list(data: list[Any]) -> list[PRCheckItem]:
    """Parse list of check dicts from GitHub CLI JSON output."""
    return [_entry_to_check_item(e) for e in data if isinstance(e, dict)]


def _parse_gh_checks_json(raw_json: str) -> list[PRCheckItem] | None:
    """The check items of the list that `gh pr checks --json` prints, or None for output that is
    no list."""
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError, TypeError, ValueError:
        return None
    return _parse_gh_checks_list(data) if isinstance(data, list) else None


def _run_check(run: dict[str, Any]) -> tuple[str, object]:
    """The check that `run` is a run of: its name and the id of the app that reports it."""
    app = run.get("app")
    return str(run.get("name") or ""), app.get("id") if isinstance(app, dict) else None


def _run_time(run: dict[str, Any]) -> datetime | None:
    """When `run` started, else when it completed, else None."""
    stamp = run.get("started_at") or run.get("completed_at")
    return datetime.fromisoformat(stamp) if isinstance(stamp, str) else None


def _is_named_run(run: dict[str, Any], keep_passed: Collection[str]) -> bool:
    """Whether `run` is a run of a check that the caller named in `keep_passed`."""
    return _run_check(run)[0] in keep_passed


def _passed_checks(
    runs: list[dict[str, Any]], keep_passed: Collection[str]
) -> set[tuple[str, object]]:
    """The named checks that hold a passed run, as the name and app of each run."""
    return {
        _run_check(run)
        for run in runs
        if _is_named_run(run, keep_passed)
        and _check_run_dict_to_item(run).bucket is CheckBucket.PASS
    }


def _replaced_by_a_passed_run(
    run: dict[str, Any], keep_passed: Collection[str], passed: set[tuple[str, object]]
) -> bool:
    """Whether `run` is a skipped run of a named check that also holds a passed run."""
    return (
        _is_named_run(run, keep_passed)
        and _check_run_dict_to_item(run).bucket is CheckBucket.SKIPPING
        and _run_check(run) in passed
    )


def latest_run_of_each_check(
    runs: list[dict[str, Any]], *, keep_passed: Collection[str] = ()
) -> list[dict[str, Any]]:
    """Keep the latest run of each check, whatever its conclusion (#5383).

    Each event of a pull request starts its workflows in a new check suite. The REST API lists
    the latest run of a check in each suite, and `filter=latest` does not collapse the runs of two
    suites. So a head commit can hold an old failed or cancelled run beside the newer run that
    replaced it. `gh pr checks` also shows only the newer run. A newer failure or cancel still
    fails the check. A check is a name and an app, and the time of a run is its `started_at`,
    else its `completed_at`. A run with no time stays, and each run at the latest time of its
    check stays, because nothing shows that a newer run replaced it.

    A check that `keep_passed` names is the one exception (#7887). An edit of the pull request
    body starts the replay workflow, and its job condition skips the job, so a skipped run of the
    check replaces the passed run that judged the head commit. That skipped run judges no commit,
    so the filter drops it when the same name and app hold a passed run, and the passed run
    counts. Each other run of a named check, a newer failure included, keeps the latest-time
    rule.
    """
    passed = _passed_checks(runs, keep_passed)
    kept = [run for run in runs if not _replaced_by_a_passed_run(run, keep_passed, passed)]
    latest: dict[tuple[str, object], datetime] = {}
    for run in kept:
        if (when := _run_time(run)) is not None:
            check = _run_check(run)
            latest[check] = max(latest.get(check, when), when)
    return [
        run for run in kept if (when := _run_time(run)) is None or when >= latest[_run_check(run)]
    ]


class PaginatingSession(Protocol):
    """A session that reads a REST listing page by page, such as `GitHubSession` (#3494)."""

    def paginate(self, path: str, *, iterable_key: str | None = None) -> Iterator[Any]: ...


def _check_run_pages(
    owner: str,
    repo_name: str,
    head_sha: str,
    session: PaginatingSession | None,
) -> tuple[list[dict[str, Any]], str]:
    """Read every page of a commit's check runs through the GitHub session, the process's own
    unless `session` is given, returning (runs, unread_reason). A page that can't be read, or
    holds no list of runs, leaves no run and the reason, never a shorter list."""
    check_runs = (
        f"/repos/{owner}/{repo_name}/commits/{head_sha}/check-runs?per_page="
        f"{DEFAULT_GH_REST_PER_PAGE}"
    )
    try:
        listing = session or get_github_session()
        runs = list(listing.paginate(check_runs, iterable_key="check_runs"))
    except GitHubUnauthenticatedError:
        raise
    except GitHubOperationError as err:
        return [], f"GitHub check-runs API error: {str(err)[:CONST_MAX_ERROR_DETAIL_LENGTH]}"
    return [run for run in runs if isinstance(run, dict)], ""


def _fetch_check_runs_from_rest(
    owner: str,
    repo_name: str,
    head_sha: str,
    session: PaginatingSession | None,
    *,
    keep_passed: Collection[str] = (),
) -> tuple[list[PRCheckItem], str]:
    """Read every page of a commit's check runs through the GitHub session, the process's own
    unless `session` is given, returning (items, unread_reason). A page that can't be read, or
    holds no list of runs, leaves no items and the reason, never a shorter list. `keep_passed`
    names the checks whose passed run a newer skipped run must not replace (#7887)."""
    runs, err = _check_run_pages(owner, repo_name, head_sha, session)
    if err:
        return [], err
    kept = latest_run_of_each_check(runs, keep_passed=keep_passed)
    return [_check_run_dict_to_item(cr) for cr in kept], ""


_CODE_SCANNING_RESULT_APP: Final[str] = "github-advanced-security"


class CodeScanningResults(NamedTuple):
    """What the check runs of a head commit say of code scanning: the names of the check runs of
    the app `github-advanced-security`, and the reason the read failed when it did."""

    tools: frozenset[str] = frozenset()
    unread_reason: str = ""


def read_code_scanning_result_tools(
    owner: str, repo_name: str, head_sha: str, *, session: PaginatingSession | None = None
) -> CodeScanningResults:
    """The names of the check runs of the head commit that the app `github-advanced-security`
    owns, failing closed with the reason and no name when the read fails.

    The rules of a base branch name a code scanning tool, such as CodeQL, and GitHub gives the
    check run that holds the results of a tool the name of the tool (#10974).
    """
    if not head_sha:
        return CodeScanningResults(
            frozenset(), "PR head commit SHA is missing for code scanning check"
        )
    runs, reason = _check_run_pages(owner, repo_name, head_sha, session)
    if reason:
        return CodeScanningResults(frozenset(), reason)
    names = {
        str(run["name"])
        for run in runs
        if run.get("name") and (run.get("app") or {}).get("slug") == _CODE_SCANNING_RESULT_APP
    }
    return CodeScanningResults(frozenset(names), "")


def missing_code_scanning_tools(
    required: Collection[str], results: Collection[str]
) -> tuple[str, ...]:
    """The required code scanning tools that hold no result check run on the head."""
    return tuple(sorted(set(required) - set(results)))


def read_check_runs(
    owner: str,
    repo_name: str,
    head_sha: str,
    *,
    session: PaginatingSession | None = None,
    keep_passed: Collection[str] = (),
) -> CheckVerdictSummary:
    """Read and classify the check runs of a commit, failing closed, with no commit status.

    The roadmap Service acts as a GitHub App whose token holds `checks: read` and no `statuses`
    permission, which the commit status endpoint needs (#2865). A commit with no check run reads
    as one pending check, as in `read_pr_checks`. `keep_passed` names the checks whose passed run
    a newer skipped run must not replace (#7887).
    """
    if not head_sha:
        return CheckVerdictSummary(unread_reason="PR head commit SHA is missing for checks query")
    check_items, check_err = _fetch_check_runs_from_rest(
        owner, repo_name, head_sha, session, keep_passed=keep_passed
    )
    if check_err:
        return CheckVerdictSummary(unread_reason=check_err)
    return CheckVerdictSummary(items=check_items or [no_checks_reported()])


class BranchRules(NamedTuple):
    """What the rules of a base branch require of a pull request: the names of the status checks,
    the count of approvals of the `pull_request` rule and the code scanning tools."""

    required_checks: frozenset[str] = frozenset()
    required_approvals: int = 0
    code_scanning_tools: tuple[str, ...] = ()


def read_branch_rules(session: PaginatingSession, repository: str, branch: str) -> BranchRules:
    """The rules of `branch` of `repository`: the checks they require, the approvals that their
    `pull_request` rule asks for (0 when the rules hold none or omit the count) and the tool of
    each entry of the `code_scanning_tools` of their `code_scanning` rules.

    A page that cannot be read raises the `GitHubOperationError` of the session.
    """
    names: set[str] = set()
    approvals = 0
    tools: set[str] = set()
    for rule in session.paginate(
        f"/repos/{repository}/rules/branches/{branch}?per_page={DEFAULT_GH_REST_PER_PAGE}"
    ):
        if not isinstance(rule, dict):
            continue
        params = rule.get("parameters") or {}
        match rule.get("type"):
            case "required_status_checks":
                names.update(
                    str(check["context"]) for check in params.get("required_status_checks") or ()
                )
            case "pull_request":
                approvals = max(approvals, int(params.get("required_approving_review_count") or 0))
            case "code_scanning":
                tools.update(
                    str(entry["tool"])
                    for entry in params.get("code_scanning_tools") or ()
                    if entry.get("tool")
                )
    return BranchRules(frozenset(names), approvals, tuple(sorted(tools)))


def read_required_check_names(
    session: PaginatingSession, repository: str, branch: str
) -> frozenset[str]:
    """The names of the checks that the rules of `branch` of `repository` require.

    A page that cannot be read raises the `GitHubOperationError` of the session.
    """
    return read_branch_rules(session, repository, branch).required_checks


def pr_checks_args(
    number: int | str,
    repo: str | None = None,
    *,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
    required: bool = False,
) -> list[str]:
    """The `gh pr checks` command that reads pull request `number`'s check runs."""
    from devops_cli.core.passthrough import gh_output_flags

    cmd = [CONST_GH_CLI, "pr", "checks", str(number)]
    if required:
        cmd.append("--required")
    if json_fields is not None or jq_expr is not None or template is not None:
        cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    else:
        cmd.extend(["--json", "name,state,bucket,workflow,link"])
    return [*cmd, "--repo", repo] if repo else cmd


def is_passthrough_checks_verdict(returncode: int, stdout: str, stderr: str) -> bool:
    """Whether a non-zero `gh pr checks` pass-through exit reports a check verdict (#9658)."""
    if returncode == 8:
        return True
    if returncode != 1:
        return False
    if stderr.strip().lower().startswith(_NO_CHECKS_REPORTED):
        return True
    trimmed = stdout.strip()
    if not trimmed:
        return False
    if trimmed.startswith("["):
        try:
            parsed = json.loads(trimmed)
        except json.JSONDecodeError:
            return False
        return isinstance(parsed, list) and len(parsed) > 0
    return True


def read_pr_checks(
    number: int,
    repo: str | None = None,
    *,
    required: bool = False,
    runner: Any = run_gh,
) -> CheckVerdictSummary:
    """Read and classify the checks of pull request `number` with `gh pr checks`, failing closed.

    gh reads the check runs and the commit statuses of the head commit, keeps the newest run of
    each check and gives its bucket (#7508). With no `repo`, gh reads the pull request of the
    repository of the working directory. gh answers a head with no check with exit 1 and
    `no checks reported`, the exit code of a failed check, so that answer is told apart by its
    text; it reads as the pending stand-in, since a check can still start. Each other failed
    read, and output that is no list of checks, leaves no items and the reason.
    """
    res = runner(pr_checks_args(number, repo, required=required), check=False, quiet=True)
    error = (res.stderr or "").strip()
    if res.returncode != 0:
        if error.startswith(_NO_CHECKS_REPORTED):
            return CheckVerdictSummary(items=[no_checks_reported()])
        detail = error or f"exit code {res.returncode}"
        return CheckVerdictSummary(
            unread_reason=f"gh pr checks failed: {detail[:CONST_MAX_ERROR_DETAIL_LENGTH]}"
        )
    items = _parse_gh_checks_json(res.stdout)
    if items is None:
        return CheckVerdictSummary(unread_reason="gh pr checks printed no list of checks")
    return CheckVerdictSummary(items=items or [no_checks_reported()])
