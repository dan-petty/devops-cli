"""Service onboarding row (#4664): checks managed repositories, writes Labels and a draft PR
only, and maintains one marker-identified onboarding issue per repository."""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from devops_cli.config.constants import (
    CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS,
    CONST_OPENSPEC_CONFIG_PATH,
    CONST_OPENSPEC_SPECS_DIR,
    CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER,
    CONST_ROADMAP_ONBOARD_ISSUE_MARKER,
    CONST_ROADMAP_ONBOARD_ISSUE_TITLE,
)
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE
from devops_cli.core.process import token_permissions_scope
from devops_cli.exceptions import GitHubOperationError
from devops_cli.github.onboard.model import (
    AgentStep,
    OnboardOptions,
    OnboardReport,
    PersonStep,
    Row,
    RowState,
)
from devops_cli.github.onboard.run import onboard_repository
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.body_hash import block_marker_spans
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.github_store import GhRunner, GitHubRoadmapStore
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import (
    closed_body,
    split_record,
    starts_with_onboard_marker,
)
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.github.session import GitHubSession

# Read-only and drift-checked onboarding rows executed by the Service: rows 2 to 10, 12 and 16.
# It excludes row 0 OAuth scope check, row 1 repository creation, row 11 merge/ready, rows 13-14
# `--service` deployment, and row 15 RAG, which needs a Qdrant key that the Service does not hold
# (#6518, #9277).
ONBOARD_CHECK_ROWS: Final[frozenset[int]] = frozenset({2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16})

# Automated writes permitted for the Service: Labels (row 8) and draft Template PR (row 9).
ONBOARD_WRITE_ROWS: Final[frozenset[int]] = frozenset({8, 9})

_ACTIONABLE_STATES: Final[frozenset[RowState]] = frozenset(
    {
        RowState.PENDING,
        RowState.MISSING,
        RowState.INVALID,
        RowState.WAITING,
        RowState.PERSON,
        RowState.NOT_READABLE,
        RowState.FAILED,
    }
)
_INFORMATIVE_ACTIONABLE_STATES: Final[frozenset[RowState]] = frozenset(
    {RowState.PENDING, RowState.MISSING, RowState.INVALID}
)
# The comment that the round posts on the marked issue before it closes that issue.
_CLOSING_COMMENT: Final[str] = (
    "The Service onboarding round found no missing row and no person step."
)


@dataclass(frozen=True)
class OnboardServiceResult:
    """Outcome of one Service onboarding check/write pass for a single repository."""

    repo: str
    report: OnboardReport
    missing_dependencies: tuple[str, ...]
    kept_files: tuple[str, ...]
    issue_number: int | None = None
    issue_action: Literal["none", "created", "updated", "closed"] = "none"


def _actionable_rows(report: OnboardReport) -> tuple[Row, ...]:
    """Return rows that should be surfaced on the repository's onboarding issue."""
    selected: list[Row] = []
    for row in report.rows:
        allowed = _INFORMATIVE_ACTIONABLE_STATES if row.informs_only else _ACTIONABLE_STATES
        if row.state in allowed:
            selected.append(row)
    return tuple(selected)


def _missing_dependencies(report: OnboardReport) -> tuple[str, ...]:
    """Extract missing repository files reported by the template and OpenSpec rows."""
    found: list[str] = []
    for row in report.rows:
        if row.number == 9:
            for change in row.changes:
                if change.startswith("add "):
                    found.append(change.removeprefix("add "))
        elif row.number == 16 and row.state in {
            RowState.MISSING,
            RowState.INVALID,
            RowState.WAITING,
        }:
            reason = row.reason or ""
            for path in (CONST_OPENSPEC_CONFIG_PATH, CONST_OPENSPEC_SPECS_DIR):
                if path in reason:
                    found.append(path)
    return tuple(dict.fromkeys(found))


def _row_detail(row: Row) -> str:
    """Summarize the reason or pending changes for an onboarding issue bullet."""
    if row.reason:
        return row.reason
    if row.changes:
        return "; ".join(row.changes)
    return row.state.value


def _kept_files(report: OnboardReport) -> tuple[str, ...]:
    """Extract existing file paths preserved by row 9 from `report.kept`."""
    return tuple(item.removeprefix("file ") for item in report.kept if item.startswith("file "))


def _render_onboarding_issue(
    rows: Sequence[Row],
    steps: Sequence[PersonStep],
    *,
    kept_files: Sequence[str],
    agent_steps: Sequence[AgentStep] = (),
) -> str:
    """Format the marker-identified onboarding issue body with secret redaction."""
    lines: list[str] = [
        CONST_ROADMAP_ONBOARD_ISSUE_MARKER,
        "",
        "This repository is missing one or more onboarding dependencies checked by the Service.",
    ]
    if rows:
        lines.extend(["", "## Missing or pending dependencies"])
        for row in rows:
            lines.append(f"- {row.name} ({row.state.value}): {_row_detail(row)}")
    if kept_files:
        lines.extend(["", "## Kept existing files"])
        for path in kept_files:
            lines.append(f"- `{path}`")
    if agent_steps:
        lines.extend(["", "## Agent steps"])
        for index, agent_step in enumerate(agent_steps, start=1):
            lines.append(f"{index}. {agent_step.summary()} ({agent_step.document})")
    if steps:
        lines.extend(["", "## Person steps"])
        for index, step in enumerate(steps, start=1):
            lines.append(f"{index}. {step.text} ({step.document})")
    masked = mask_secrets("\n".join(lines) + "\n", syntax="data")
    return f"{closed_body(masked).rstrip()}\n\n{CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER}\n"


def _find_open_onboarding_issue(session: GitHubSession, repo: str) -> dict[str, Any] | None:
    """Return the first open issue in `repo` whose body starts with the onboarding marker. An
    issue that quotes the marker after other text is a work item, which the row never edits or
    closes (#9124)."""
    path = f"/repos/{repo}/issues?state=open&per_page={DEFAULT_GH_REST_PER_PAGE}"
    for item in session.paginate(path):
        if not isinstance(item, dict) or "pull_request" in item:
            continue
        if starts_with_onboard_marker(str(item.get("body") or "")):
            return dict(item)
    return None


def _needs_write_pass(report: OnboardReport) -> bool:
    """Whether Labels (row 8) or Template pull request (row 9) has pending writes and every
    checked non-informative row was readable (#4664)."""
    if any(not row.informs_only and row.state is RowState.NOT_READABLE for row in report.rows):
        return False
    return any(
        row.number in ONBOARD_WRITE_ROWS and row.state is RowState.PENDING for row in report.rows
    )


def _extend_unique(target: list[str], items: Sequence[str]) -> None:
    """Append items not already present in `target`, preserving order."""
    for item in items:
        if item not in target:
            target.append(item)


def _apply_and_recheck(
    repo_ref: RepoRef,
    check_options: OnboardOptions,
    check_report: OnboardReport,
    *,
    session: GitHubSession,
    settings: Settings,
    workdir: Path,
) -> tuple[OnboardReport, tuple[str, ...], tuple[str, ...]]:
    """Run scoped Label/PR writes if needed, then re-read so unchanged rounds converge."""
    kept_files = list(_kept_files(check_report))
    missing = list(_missing_dependencies(check_report))
    if not _needs_write_pass(check_report):
        return check_report, tuple(missing), tuple(kept_files)

    write_options = OnboardOptions(
        repo=repo_ref,
        confirm=True,
        workdir=workdir,
        only=ONBOARD_WRITE_ROWS,
        wait_for_checks=False,
    )
    write_report = onboard_repository(write_options, session=session, settings=settings)
    _extend_unique(kept_files, _kept_files(write_report))
    # Re-read post-write state so a subsequent unchanged round matches byte-for-byte.
    final_report = onboard_repository(check_options, session=session, settings=settings)
    _extend_unique(kept_files, _kept_files(final_report))
    _extend_unique(missing, _missing_dependencies(final_report))
    return final_report, tuple(missing), tuple(kept_files)


def _split_report_and_tail(body: str) -> tuple[str, str, bool]:
    """Split `body` (without its roadmap record) into the onboard report text, everything after
    it (person notes and job blocks), and whether `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER`
    marked the boundary (#8221). Open issues without an end marker fall back to the first job
    block (#7967)."""
    if CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER in body:
        before, marker, after = body.partition(CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER)
        return f"{before}{marker}", after.lstrip("\r\n"), True
    spans = block_marker_spans(body)
    cut = spans[0][1] if spans else len(body)
    return body[:cut], body[cut:].lstrip("\r\n"), False


def _normalize_rendered_report(rendered: str) -> tuple[str, str]:
    """Return `(report_without_end, report_with_end)` with any open fenced code block closed
    before the end marker (#8221)."""
    if CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER in rendered:
        before_end = rendered.partition(CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER)[0]
        closed = closed_body(before_end).rstrip()
    else:
        closed = closed_body(rendered).rstrip()
    return closed, f"{closed}\n\n{CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER}\n"


def _parse_graphql_args(args: list[str]) -> dict[str, Any]:
    """Build a GitHub `/graphql` JSON body from `gh api graphql -f/-F` arguments (#9783)."""
    query = ""
    variables: dict[str, Any] = {}
    idx = 2
    while idx + 1 < len(args):
        flag, pair = args[idx], args[idx + 1]
        if flag in ("-f", "-F") and "=" in pair:
            key, value = pair.split("=", 1)
            if key == "query":
                query = value
            elif flag == "-F" and value.isdecimal():
                variables[key] = int(value)
            else:
                variables[key] = value
            idx += 2
        else:
            idx += 1
    return {"query": query, "variables": variables}


def _session_issue_runner(session: GitHubSession) -> GhRunner:
    """Adapt `GitHubSession.rest` to the `GhRunner` protocol used by `GitHubRoadmapStore`."""

    def run(
        args: list[str],
        *,
        input: str | None = None,
        check: bool = False,
        quiet: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        del check, quiet
        payload: dict[str, Any] | None
        if len(args) >= 2 and args[1] == "graphql":
            method, endpoint, payload = "POST", "graphql", _parse_graphql_args(args)
        else:
            method, endpoint = (
                ("PATCH", args[3]) if len(args) >= 4 and args[1] == "-X" else ("GET", args[1])
            )
            payload = json.loads(input) if input else None
        try:
            answer = session.rest(method, f"/{endpoint.lstrip('/')}", body=payload)
        except GitHubOperationError as exc:
            status = getattr(exc, "status_code", None)
            stderr = f"gh: HTTP {status}" if status else str(exc)
            return subprocess.CompletedProcess(args, 1, "", stderr)
        return subprocess.CompletedProcess(args, 0, json.dumps(answer), "")

    return run


def _sync_onboarding_issue(
    session: GitHubSession, repo: str, rendered: str
) -> tuple[int, Literal["none", "created", "updated"]]:
    """Create the single marker-identified onboarding issue with `rendered`, or update it through
    `GitHubRoadmapStore.write_issue_body` when its report text differs (#7967, #8221)."""
    body_only, report_with_end = _normalize_rendered_report(rendered)
    existing = _find_open_onboarding_issue(session, repo)
    if existing is None:
        created = session.rest(
            "POST",
            f"/repos/{repo}/issues",
            body={
                "title": CONST_ROADMAP_ONBOARD_ISSUE_TITLE,
                "body": report_with_end,
                "labels": [],
            },
        )
        return int(created["number"]), "created"
    number = int(existing["number"])
    live, _ = split_record(str(existing.get("body") or ""), issue=f"{repo}#{number}")
    own_text, tail, has_end = _split_report_and_tail(live)
    expected = report_with_end if has_end else body_only
    if own_text.strip() == expected.strip():
        return number, "none"
    # Keep person notes and job blocks after the end marker with one blank line separator.
    next_body = f"{report_with_end.rstrip()}\n\n{tail}" if tail else report_with_end
    GitHubRoadmapStore(
        repo, runner=_session_issue_runner(session), session=session
    ).write_issue_body(number, next_body)
    return number, "updated"


def _close_onboarding_issue(session: GitHubSession, repo: str) -> int | None:
    """Post `_CLOSING_COMMENT` on the open marker-identified onboarding issue of `repo` and close
    that issue as completed. Return the number of the issue, or None when no marked issue is open
    (#8233)."""
    existing = _find_open_onboarding_issue(session, repo)
    if existing is None:
        return None
    number = int(existing["number"])
    post_client_job_comment(
        repo,
        number,
        JobComment(
            job=CommentJob.ONBOARD,
            key=f"onboard-{number}",
            kind=CommentKind.EVENT,
            body=_CLOSING_COMMENT,
        ),
        client=session.client,
    )
    session.client.close_issue(repo, number)
    return number


def _run_with_workdir(
    repo_ref: RepoRef,
    *,
    session: GitHubSession,
    settings: Settings,
    workdir: Path,
) -> OnboardServiceResult:
    check_options = OnboardOptions(
        repo=repo_ref,
        confirm=False,
        workdir=workdir,
        only=ONBOARD_CHECK_ROWS,
        wait_for_checks=False,
    )
    check_report = onboard_repository(check_options, session=session, settings=settings)
    final_report, missing, kept_files = _apply_and_recheck(
        repo_ref,
        check_options,
        check_report,
        session=session,
        settings=settings,
        workdir=workdir,
    )
    actionable = _actionable_rows(final_report)
    if not actionable and not final_report.person_steps and not final_report.agent_steps:
        closed = _close_onboarding_issue(session, repo_ref.display)
        return OnboardServiceResult(
            repo=repo_ref.display,
            report=final_report,
            missing_dependencies=missing,
            kept_files=kept_files,
            issue_number=closed,
            issue_action="closed" if closed is not None else "none",
        )

    body = _render_onboarding_issue(
        actionable,
        final_report.person_steps,
        kept_files=kept_files,
        agent_steps=final_report.agent_steps,
    )
    number, action = _sync_onboarding_issue(session, repo_ref.display, body)
    return OnboardServiceResult(
        repo=repo_ref.display,
        report=final_report,
        missing_dependencies=missing,
        kept_files=kept_files,
        issue_number=number,
        issue_action=action,
    )


def run_onboard_for_repo(
    repo: str,
    *,
    session: GitHubSession,
    settings: Settings,
    workdir: Path | None = None,
) -> OnboardServiceResult:
    """Run automated onboarding checks and Label/Template PR writes for `repo` (#4664).

    As the App, each token of the round asks for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`:
    GitHub gives the Code Quality setup, the bypass actors, the environments and their secrets
    only to the reads of the drift check (#7785).
    """
    repo_ref = RepoRef(repo)
    with token_permissions_scope(CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS):
        if workdir is not None:
            return _run_with_workdir(repo_ref, session=session, settings=settings, workdir=workdir)
        with tempfile.TemporaryDirectory() as tmp_dir:
            return _run_with_workdir(
                repo_ref, session=session, settings=settings, workdir=Path(tmp_dir)
            )


def run_onboard_managed_repos(
    *,
    session: GitHubSession,
    settings: Settings,
    workdir: Path | None = None,
) -> tuple[OnboardServiceResult, ...]:
    """Run onboarding checks and writes once for each repository in `settings.service.repos`."""
    return tuple(
        run_onboard_for_repo(repo, session=session, settings=settings, workdir=workdir)
        for repo in settings.service.repos
    )


__all__ = [
    "ONBOARD_CHECK_ROWS",
    "ONBOARD_WRITE_ROWS",
    "OnboardServiceResult",
    "run_onboard_for_repo",
    "run_onboard_managed_repos",
]
