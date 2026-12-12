"""`devops roadmap step usage-errors`: reconcile CLI usage-error proposals from Loki (#8887)."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import load_settings
from devops_cli.core.usage_hints import command_for_path
from devops_cli.dry_run import PlannedRequest
from devops_cli.github.client import IssueSearchHit
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingIssuesPlan,
    FindingKind,
    dry_run_finding_issues,
    reconcile_finding_issues,
    render_finding_issues_plan,
)
from devops_cli.roadmap.intake.intake import CandidateOutcome, NewCandidate
from devops_cli.telemetry.telemetry_plans import plan_telemetry_usage_errors
from devops_cli.telemetry.usage_error_report import (
    DEFAULT_USAGE_ERRORS_SINCE,
    CallerFilter,
    ProposalClass,
    UsageErrorReport,
    UsageErrorRow,
    UsageSource,
    build_usage_error_report,
    parse_usage_window,
)

_JOB_NAME: Final[str] = "usage-errors"
_ROOT_KEY: Final[str] = "devops"
_NONE_TEXT: Final[str] = "<none>"
_EXCLUDED_CLASSES: Final[frozenset[ProposalClass]] = frozenset(
    {ProposalClass.RESOLVED, ProposalClass.HINTED}
)


@dataclass(frozen=True)
class UsageErrorsResult:
    """Output of running or dry-running `usage-errors` for one repository."""

    repo: str
    mode: RowMode
    groups: tuple[FindingIssueGroup, ...] = ()
    plan: FindingIssuesPlan | None = None
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    dry_run: bool = False
    result_line: str = ""

    def to_json(self) -> str:
        """Render a single JSON line summarizing groups, planned requests, and result line."""
        payload = {
            "repo": self.repo,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "groups": [
                {
                    "check": group.check,
                    "key": group.key,
                    "kind": group.normalized_kind().value,
                    "findings": len(group.findings),
                }
                for group in self.groups
            ],
            "creates": len(self.plan.creates) if self.plan is not None else 0,
            "edits": len(self.plan.edits) if self.plan is not None else 0,
            "closes": len(self.plan.closes) if self.plan is not None else 0,
            "filed": [{"key": grp.key, "number": num} for grp, num in self.plan.filed]
            if self.plan is not None
            else [],
            "requests": [{"method": req.method, "target": req.target} for req in self.requests],
            "result": self.result_line,
        }
        return json.dumps(payload, sort_keys=True)


def _is_live_command_path(command_path: str) -> bool:
    """Return True when `command_path` resolves in the running CLI or names the root."""
    normalized = " ".join(command_path.split())
    if not normalized:
        return True
    try:
        command_for_path(normalized)
    except KeyError:
        return False
    return True


def _entry_from_row(row: UsageErrorRow) -> FindingEntry:
    """Format one ranked usage-error row into a `FindingEntry` without exposing arguments."""
    normalized_path = " ".join(row.command_path.split())
    path_label = normalized_path or _ROOT_KEY
    typed = row.name or _NONE_TEXT
    suggestion = row.suggestion or _NONE_TEXT
    callers = ",".join(row.callers) or _NONE_TEXT
    if not normalized_path:
        location = f"{_ROOT_KEY} {row.name}".strip() if row.name else _ROOT_KEY
    else:
        location = (
            f"{_ROOT_KEY} {normalized_path} {row.name}"
            if row.name
            else f"{_ROOT_KEY} {normalized_path}"
        )
    rule = f"{row.kind.value}/{row.proposal_class.value}"
    text = (
        f"kind={row.kind.value}, command_path={path_label}, typed={typed}, "
        f"suggestion={suggestion}, count={row.count}, days={row.distinct_days}, "
        f"callers={callers}, class={row.proposal_class.value}"
    )
    proposed_fix = f"Suggested: `{suggestion}`" if row.suggestion else ""
    return FindingEntry(location=location, rule=rule, text=text, proposed_fix=proposed_fix)


def group_usage_error_rows(report: UsageErrorReport, *, repo: str) -> tuple[FindingIssueGroup, ...]:
    """Keep active live-CLI proposal rows and group them by `(command_path, proposal_class)`."""
    buckets: dict[tuple[str, ProposalClass], list[FindingEntry]] = {}
    for row in report.rows:
        if not row.is_proposal or row.proposal_class in _EXCLUDED_CLASSES:
            continue
        if not _is_live_command_path(row.command_path):
            continue
        normalized_path = " ".join(row.command_path.split())
        buckets.setdefault((normalized_path, row.proposal_class), []).append(_entry_from_row(row))

    groups: list[FindingIssueGroup] = []
    for (normalized_path, proposal_class), entries in sorted(
        buckets.items(), key=lambda item: (item[0][0], item[0][1].value)
    ):
        kind = (
            FindingKind.DOCS if proposal_class is ProposalClass.HELP_CANDIDATE else FindingKind.FEAT
        )
        category = (
            FindingCategory.STALE_DOCS
            if kind is FindingKind.DOCS
            else FindingCategory.MISSING_FUNCTIONALITY
        )
        area = normalized_path.split()[0] if normalized_path else "cli"
        key = normalized_path or _ROOT_KEY
        groups.append(
            FindingIssueGroup(
                repo=repo,
                job=_JOB_NAME,
                check=proposal_class.value,
                key=key,
                kind=kind,
                findings=tuple(entries),
                area=area,
                category=category,
                title=f"address {proposal_class.value.replace('_', ' ')} on {key}",
            )
        )
    return tuple(groups)


def dry_run_usage_errors(
    repo: str,
    *,
    mode: RowMode | None = None,
    loki_url: str | None = None,
) -> UsageErrorsResult:
    """Return planned `usage-errors` Loki and GitHub requests without network I/O (#8887)."""
    active_mode: RowMode = mode or load_settings().roadmap.usage_errors.mode
    if active_mode == "off":
        return UsageErrorsResult(
            repo=repo,
            mode=active_mode,
            dry_run=True,
            result_line=f"usage-errors skipped for {repo} (mode=off)",
        )
    plan_start, plan_end = parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE)
    loki_plan = tuple(
        plan_telemetry_usage_errors(
            source=UsageSource.LOKI.value,
            start=plan_start,
            end=plan_end,
            loki_url=loki_url,
        )
    )
    finding_plan = dry_run_finding_issues(repo, job=_JOB_NAME)
    reads = (*loki_plan, *finding_plan.requests)
    return UsageErrorsResult(
        repo=repo,
        mode=active_mode,
        plan=finding_plan,
        requests=reads,
        write_requests=finding_plan.writes,
        dry_run=True,
        result_line=f"usage-errors dry-run for {repo}: {len(reads)} planned read(s)",
    )


def run_usage_errors(
    repo: str,
    *,
    mode: RowMode | None = None,
    loki_url: str | None = None,
    confirm: bool = False,
    dry_run: bool = False,
    report: UsageErrorReport | None = None,
    existing_issues: Sequence[IssueSearchHit] | None = None,
    session: GitHubSession | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    now: datetime | None = None,
) -> UsageErrorsResult:
    """Rank 7-day Loki `agent` usage errors and reconcile finding issues (#8887)."""
    active_mode: RowMode = mode or load_settings().roadmap.usage_errors.mode
    if active_mode == "off":
        return UsageErrorsResult(
            repo=repo,
            mode=active_mode,
            result_line=f"usage-errors skipped for {repo} (mode=off)",
        )
    if dry_run:
        return dry_run_usage_errors(repo, mode=active_mode, loki_url=loki_url)

    loki_reads: tuple[PlannedRequest, ...] = ()
    active_report = report
    if active_report is None:
        plan_start, plan_end = parse_usage_window(DEFAULT_USAGE_ERRORS_SINCE, now=now)
        loki_reads = tuple(
            plan_telemetry_usage_errors(
                source=UsageSource.LOKI.value,
                start=plan_start,
                end=plan_end,
                loki_url=loki_url,
            )
        )
        active_report = build_usage_error_report(
            since=DEFAULT_USAGE_ERRORS_SINCE,
            caller=CallerFilter.AGENT,
            source=UsageSource.LOKI,
            loki_url=loki_url,
            now=now,
        )

    groups = group_usage_error_rows(active_report, repo=repo)
    gh_session = session or get_github_session()
    should_write = active_mode == "on" and confirm
    finding_plan = reconcile_finding_issues(
        groups,
        repo=repo,
        job=_JOB_NAME,
        existing_issues=existing_issues,
        filer=filer,
        client=gh_session.client,
        confirm=should_write,
        now=now,
        dry_run=False,
    )
    summary = render_finding_issues_plan(finding_plan)
    return UsageErrorsResult(
        repo=repo,
        mode=active_mode,
        groups=groups,
        plan=finding_plan,
        requests=loki_reads + finding_plan.requests,
        write_requests=finding_plan.writes,
        dry_run=False,
        result_line=f"usage-errors ({active_mode}) for {repo}: {len(groups)} group(s)\n{summary}",
    )


__all__ = [
    "UsageErrorsResult",
    "dry_run_usage_errors",
    "group_usage_error_rows",
    "run_usage_errors",
]
