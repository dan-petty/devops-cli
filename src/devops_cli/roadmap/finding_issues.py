"""Fingerprint-keyed finding issues: file, update, and close recurring issues (#5153)."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlencode

from devops_cli.config.constants import (
    CONST_ISSUE_STATE_CLOSED,
    CONST_ISSUE_STATE_OPEN,
    CONST_ROADMAP_FINDING_ISSUE_CLOSE_WINDOW_DAYS,
    CONST_ROADMAP_FINDING_ISSUE_MARKER,
    CONST_ROADMAP_FINDING_ISSUE_WEEKLY_DAYS,
    CONST_ROADMAP_FINDING_TEXT_END_MARKER,
    CONST_ROADMAP_FINDING_TEXT_START_MARKER,
    CONST_ROADMAP_LABELS_PATH,
    CONST_ROADMAP_SCOPE_LABEL_PREFIX,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_REST_PER_PAGE,
    DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.client import GitHubClient, IssueSearchHit
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import close_open_block, replace_marked_text
from devops_cli.roadmap.intake.intake import (
    CandidateOutcome,
    Filer,
    NewCandidate,
    intake_candidate,
)
from devops_cli.roadmap.intake.intake_model import IntakeModel, build_intake_model
from devops_cli.roadmap.job_result import FindingStepResult, RoadmapJob, log_job_result
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.pull_labels import checkout_labels
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import CloseReason, RoadmapStore, get_roadmap_store
from devops_cli.telemetry.instruments import DOCS_FINDINGS_TOTAL, emit


class FindingKind(StrEnum):
    """Allowed Conventional Commit types for finding issue groups."""

    DOCS = "docs"
    FEAT = "feat"
    CI = "ci"


class FindingCategory(StrEnum):
    """Worst-first triage categories matching #5153 priority order."""

    PAGES_FAULTS = "pages_faults"
    LINKS = "links"
    MISSING_FUNCTIONALITY = "missing_functionality"
    STALE_DOCS = "stale_docs"
    LINT = "lint"
    STYLE = "style"


_CATEGORY_RANK: Final[dict[FindingCategory, int]] = {
    FindingCategory.PAGES_FAULTS: 0,
    FindingCategory.LINKS: 1,
    FindingCategory.MISSING_FUNCTIONALITY: 2,
    FindingCategory.STALE_DOCS: 3,
    FindingCategory.LINT: 4,
    FindingCategory.STYLE: 5,
}

_MARKER_RE: Final[re.Pattern[str]] = re.compile(
    rf"<!--\s*{re.escape(CONST_ROADMAP_FINDING_ISSUE_MARKER)}:\s*v1\s+"
    r"job=(?P<job>\S+)\s+check=(?P<check>\S+)\s+"
    r"key=(?P<key>[0-9a-f]{64})\s+findings=(?P<findings>[0-9a-f]{64})\s+"
    r"misses=(?P<misses>\d+)\s*-->"
)


@dataclass(frozen=True)
class FindingEntry:
    """Single defect inside a finding group."""

    location: str
    rule: str
    text: str
    proposed_fix: str = ""

    def sort_key(self) -> tuple[str, str, str, str]:
        return (self.location, self.rule, self.text, self.proposed_fix)


@dataclass(frozen=True)
class FindingIssueGroup:
    """One logical finding group keyed by repository, job, check, and key."""

    repo: str
    job: str
    check: str
    key: str
    kind: FindingKind | str
    findings: tuple[FindingEntry, ...] = ()
    area: str = ""
    category: FindingCategory | str | None = None
    title: str | None = None

    def normalized_kind(self) -> FindingKind:
        return FindingKind(str(self.kind).strip().lower())

    def normalized_category(self) -> FindingCategory:
        if self.category is not None:
            norm = str(self.category).strip().lower().replace("-", "_").replace(" ", "_")
            return FindingCategory(norm)
        kind = self.normalized_kind()
        if kind is FindingKind.CI:
            return FindingCategory.PAGES_FAULTS
        if kind is FindingKind.FEAT:
            return FindingCategory.MISSING_FUNCTIONALITY
        return FindingCategory.STALE_DOCS

    def category_rank(self) -> int:
        return _CATEGORY_RANK[self.normalized_category()]

    def priority_sort_key(self) -> tuple[int, str, str, str]:
        return (self.category_rank(), self.job, self.check, self.key)

    def split_findings(
        self, findings_limit: int | None = None
    ) -> tuple[tuple[FindingEntry, ...], tuple[FindingEntry, ...]]:
        """Sort findings canonically and split at the per-issue cap."""
        limit = _finding_issue_limits().findings_limit if findings_limit is None else findings_limit
        ordered = tuple(sorted(self.findings, key=lambda item: item.sort_key()))
        return ordered[:limit], ordered[limit:]


@dataclass(frozen=True)
class FindingIssueMarker:
    """Decoded HTML fingerprint marker carried in an issue body."""

    job: str
    check: str
    key_hash: str
    findings_hash: str
    misses: int


@dataclass(frozen=True)
class PlannedCreate:
    """One new finding issue queued for `intake_candidate`."""

    group: FindingIssueGroup
    candidate: NewCandidate
    findings_count: int
    deferred_findings: tuple[FindingEntry, ...] = ()


@dataclass(frozen=True)
class PlannedBodyEdit:
    """One body update on an existing open or not_planned finding issue."""

    number: int
    group: FindingIssueGroup | None
    body: str
    reason: str
    findings_hash: str
    misses: int
    job: str = ""
    check: str = ""
    key_hash: str = ""
    own_text: str = ""


@dataclass(frozen=True)
class PlannedClose:
    """One completed-close operation after two clean runs."""

    number: int
    comment: str
    reason: str = CloseReason.COMPLETED
    job: str = ""
    check: str = ""


@dataclass(frozen=True)
class FindingIssuesPlan:
    """Planned or applied operations for one reconciliation run."""

    repo: str
    creates: tuple[PlannedCreate, ...] = ()
    edits: tuple[PlannedBodyEdit, ...] = ()
    closes: tuple[PlannedClose, ...] = ()
    left: tuple[FindingIssueGroup, ...] = ()
    deferred_findings: tuple[tuple[FindingIssueGroup, tuple[FindingEntry, ...]], ...] = ()
    requests: tuple[PlannedRequest, ...] = ()
    writes: tuple[PlannedRequest, ...] = ()
    dry_run: bool = False
    mode: str = "plan"
    filed: tuple[tuple[FindingIssueGroup, int], ...] = ()
    edited: tuple[int, ...] = ()
    closed: tuple[int, ...] = ()
    effective_cap: int = DEFAULT_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT


def group_key_hash(repo: str, check: str, key: str) -> str:
    """Return canonical sha256 digest of (repo, check, key)."""
    payload = json.dumps([repo, check, key], separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def findings_digest(findings: Sequence[FindingEntry]) -> str:
    """Return canonical sha256 digest of sorted findings."""
    ordered = sorted(findings, key=lambda item: item.sort_key())
    rows = [[f.location, f.rule, f.text, f.proposed_fix] for f in ordered]
    payload = json.dumps(rows, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def format_finding_marker(
    *, job: str, check: str, key_hash: str, findings_hash: str, misses: int = 0
) -> str:
    """Format the hidden HTML comment marker stored inside each finding issue body."""
    if not job.strip() or " " in job:
        raise ValidationError("Finding marker job must be a non-empty token.", field="job")
    if not check.strip() or " " in check:
        raise ValidationError("Finding marker check must be a non-empty token.", field="check")
    if misses < 0:
        raise ValidationError("Finding marker misses cannot be negative.", field="misses")
    return (
        f"<!-- {CONST_ROADMAP_FINDING_ISSUE_MARKER}: v1 "
        f"job={job} check={check} key={key_hash} findings={findings_hash} misses={misses} -->"
    )


def parse_finding_marker(body: str) -> FindingIssueMarker | None:
    """Extract the hidden finding-issue marker from an issue body, if present."""
    match = _MARKER_RE.search(body)
    if match is None:
        return None
    return FindingIssueMarker(
        job=match.group("job"),
        check=match.group("check"),
        key_hash=match.group("key"),
        findings_hash=match.group("findings"),
        misses=int(match.group("misses")),
    )


def _load_declared_scopes(start: Path | None = None) -> frozenset[str]:
    try:
        root = find_repo_root(start or Path.cwd())
        labels_file = root / CONST_ROADMAP_LABELS_PATH
        if not labels_file.is_file():
            return frozenset({"docs", "ci"})
        names = checkout_labels(labels_file)
    except OSError:
        return frozenset({"docs", "ci"})
    return frozenset(
        name.removeprefix(CONST_ROADMAP_SCOPE_LABEL_PREFIX)
        for name in names
        if name.startswith(CONST_ROADMAP_SCOPE_LABEL_PREFIX)
    )


def _truncate_summary(text: str) -> str:
    cleaned = " ".join(text.split())
    if summary_length(cleaned) <= SUMMARY_MAX_CHARS:
        return cleaned
    return cleaned[: SUMMARY_MAX_CHARS - 3].rstrip() + "..."


def render_finding_title(
    group: FindingIssueGroup, *, declared_scopes: Collection[str] | None = None
) -> str:
    """Render Conventional Commit title with declared scope (`docs(docs)`, `feat(<area>)`, `ci(docs)`)."""
    scopes = frozenset(declared_scopes) if declared_scopes is not None else _load_declared_scopes()
    kind = group.normalized_kind()
    raw_summary = group.title or f"resolve {group.check} findings in {group.key}"
    summary = _truncate_summary(raw_summary)
    if kind in (FindingKind.DOCS, FindingKind.CI):
        scope = "docs"
        return f"{kind.value}({scope}): {summary}"
    area = group.area.strip().lower()
    if area and area in scopes:
        return f"{kind.value}({area}): {summary}"
    return f"{kind.value}: {summary}"


def render_finding_body(
    group: FindingIssueGroup,
    *,
    marker: str,
    active_findings: Sequence[FindingEntry],
    deferred_count: int = 0,
) -> str:
    """Render issue checklist Markdown ending with the hidden fingerprint marker."""
    lines = [
        "## Finding Summary",
        "",
        f"- **Job**: `{group.job}`",
        f"- **Check**: `{group.check}`",
        f"- **Key**: `{group.key}`",
        "",
        "## Findings",
        "",
    ]
    for item in active_findings:
        fix = f" — Fix: {item.proposed_fix}" if item.proposed_fix else ""
        lines.append(f"- [ ] `{item.location}` (`{item.rule}`): {item.text}{fix}")
    if deferred_count > 0:
        lines.extend(["", f"_{deferred_count} additional finding(s) deferred to a later run._"])
    lines.extend(["", marker])
    text = close_open_block("\n".join(lines)).rstrip()
    return (
        f"{CONST_ROADMAP_FINDING_TEXT_START_MARKER}\n"
        f"{text}\n\n"
        f"{CONST_ROADMAP_FINDING_TEXT_END_MARKER}"
    )


def _rewrite_marker_misses(body: str, marker: FindingIssueMarker, misses: int) -> str:
    updated = format_finding_marker(
        job=marker.job,
        check=marker.check,
        key_hash=marker.key_hash,
        findings_hash=marker.findings_hash,
        misses=misses,
    )
    if _MARKER_RE.search(body):
        return _MARKER_RE.sub(lambda _match: updated, body, count=1)
    return f"{body}\n\n{updated}".strip()


def _recent_hits(hits: Sequence[IssueSearchHit], now: datetime) -> list[IssueSearchHit]:
    cutoff = now - timedelta(days=CONST_ROADMAP_FINDING_ISSUE_CLOSE_WINDOW_DAYS)
    kept: list[IssueSearchHit] = []
    for hit in hits:
        if hit.state == CONST_ISSUE_STATE_OPEN:
            kept.append(hit)
            continue
        if hit.closed_at is None or hit.closed_at >= cutoff:
            kept.append(hit)
    return kept


def _hit_in_job_scope(
    marker: FindingIssueMarker, job: str | None, group_jobs: frozenset[str]
) -> bool:
    if job is not None:
        return marker.job == job
    if group_jobs:
        return marker.job in group_jobs
    return True


def _finding_issue_limits() -> Any:
    """Return configured finding-issue limits without caching stale environment overrides."""
    from devops_cli.config.settings import load_settings

    return load_settings().roadmap.finding_issues


def effective_new_issue_cap(
    existing_hits: Sequence[IssueSearchHit],
    *,
    job: str | None = None,
    last_run: datetime | None = None,
    now: datetime,
    issue_limit: int | None = None,
    weekly_issue_limit: int | None = None,
) -> int:
    """Compute hard per-run new-issue limit from settings and 7-day rolling filings."""
    del job, last_run
    limits = _finding_issue_limits()
    run_limit = limits.issue_limit if issue_limit is None else issue_limit
    weekly_limit = limits.weekly_issue_limit if weekly_issue_limit is None else weekly_issue_limit
    week_cutoff = now - timedelta(days=CONST_ROADMAP_FINDING_ISSUE_WEEKLY_DAYS)
    weekly_created = sum(
        1
        for hit in existing_hits
        if parse_finding_marker(hit.body or "") is not None
        and hit.created_at is not None
        and hit.created_at >= week_cutoff
    )
    return min(run_limit, max(0, weekly_limit - weekly_created))


def _search_request(repo: str) -> PlannedRequest:
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{repo}'
    path = (
        f"/search/issues?{urlencode({'q': query, 'per_page': DEFAULT_GH_REST_PER_PAGE, 'page': 1})}"
    )
    texts = MESSAGES.roadmap
    return planned_session_read(
        path,
        texts.finding_issues_search_target,
        repeat=texts.finding_issues_search_repeat,
    )


def _planned_write(method: str, path: str, target: str) -> PlannedRequest:
    return PlannedRequest(method=method, target=target, argv=(method, path))


def _index_hits(
    hits: Sequence[IssueSearchHit],
) -> tuple[
    dict[str, tuple[IssueSearchHit, FindingIssueMarker]],
    dict[str, tuple[IssueSearchHit, FindingIssueMarker]],
]:
    open_by_key: dict[str, tuple[IssueSearchHit, FindingIssueMarker]] = {}
    not_planned_by_key: dict[str, tuple[IssueSearchHit, FindingIssueMarker]] = {}
    for hit in sorted(hits, key=lambda item: item.number):
        marker = parse_finding_marker(hit.body or "")
        if marker is None:
            continue
        if hit.state == CONST_ISSUE_STATE_OPEN and marker.key_hash not in open_by_key:
            open_by_key[marker.key_hash] = (hit, marker)
        elif (
            hit.state == CONST_ISSUE_STATE_CLOSED
            and hit.state_reason == CloseReason.NOT_PLANNED
            and marker.key_hash not in not_planned_by_key
        ):
            not_planned_by_key[marker.key_hash] = (hit, marker)
    return open_by_key, not_planned_by_key


def _plan_present_groups(
    groups: Sequence[FindingIssueGroup],
    *,
    repo: str,
    open_by_key: dict[str, tuple[IssueSearchHit, FindingIssueMarker]],
    not_planned_by_key: dict[str, tuple[IssueSearchHit, FindingIssueMarker]],
    declared_scopes: Collection[str],
    cap: int,
    findings_limit: int | None = None,
) -> tuple[
    list[PlannedCreate],
    list[PlannedBodyEdit],
    list[FindingIssueGroup],
    list[tuple[FindingIssueGroup, tuple[FindingEntry, ...]]],
    set[str],
]:
    creates: list[PlannedCreate] = []
    edits: list[PlannedBodyEdit] = []
    left: list[FindingIssueGroup] = []
    deferred_findings: list[tuple[FindingIssueGroup, tuple[FindingEntry, ...]]] = []
    seen_keys: set[str] = set()
    ordered = sorted(groups, key=lambda g: g.priority_sort_key())

    for group in ordered:
        k_hash = group_key_hash(repo, group.check, group.key)
        seen_keys.add(k_hash)
        active, overflow = group.split_findings(findings_limit)
        f_hash = findings_digest(active)
        if overflow:
            deferred_findings.append((group, overflow))

        matched = open_by_key.get(k_hash) or not_planned_by_key.get(k_hash)
        if matched is not None:
            hit, marker = matched
            want_misses = 0
            if marker.findings_hash != f_hash or (
                hit.state == CONST_ISSUE_STATE_OPEN and marker.misses != want_misses
            ):
                new_marker = format_finding_marker(
                    job=group.job,
                    check=group.check,
                    key_hash=k_hash,
                    findings_hash=f_hash,
                    misses=want_misses,
                )
                own_text = render_finding_body(
                    group,
                    marker=new_marker,
                    active_findings=active,
                    deferred_count=len(overflow),
                )
                edits.append(
                    PlannedBodyEdit(
                        number=hit.number,
                        group=group,
                        body=replace_marked_text(
                            hit.body or "",
                            own_text,
                            start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER,
                            end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER,
                        ),
                        reason="findings_changed",
                        findings_hash=f_hash,
                        misses=want_misses,
                        job=group.job,
                        check=group.check,
                        key_hash=k_hash,
                        own_text=own_text,
                    )
                )
            continue

        if len(creates) >= cap:
            left.append(group)
            continue

        marker_text = format_finding_marker(
            job=group.job, check=group.check, key_hash=k_hash, findings_hash=f_hash, misses=0
        )
        candidate = NewCandidate(
            title=render_finding_title(group, declared_scopes=declared_scopes),
            body=render_finding_body(
                group, marker=marker_text, active_findings=active, deferred_count=len(overflow)
            ),
            filed_by=Filer.AGENT,
        )
        creates.append(
            PlannedCreate(
                group=group,
                candidate=candidate,
                findings_count=len(active),
                deferred_findings=overflow,
            )
        )

    return creates, edits, left, deferred_findings, seen_keys


def _plan_missing_groups(
    *,
    open_by_key: dict[str, tuple[IssueSearchHit, FindingIssueMarker]],
    seen_keys: set[str],
    job: str | None,
    group_jobs: frozenset[str],
    commit: str,
) -> tuple[list[PlannedBodyEdit], list[PlannedClose]]:
    edits: list[PlannedBodyEdit] = []
    closes: list[PlannedClose] = []
    commit_label = commit.strip() or "HEAD"
    for k_hash, (hit, marker) in open_by_key.items():
        if k_hash in seen_keys or not _hit_in_job_scope(marker, job, group_jobs):
            continue
        if marker.misses == 0:
            body = _rewrite_marker_misses(hit.body or "", marker, 1)
            edits.append(
                PlannedBodyEdit(
                    number=hit.number,
                    group=None,
                    body=body,
                    reason="clean_run_miss",
                    findings_hash=marker.findings_hash,
                    misses=1,
                    job=marker.job,
                    check=marker.check,
                    key_hash=marker.key_hash,
                )
            )
        else:
            comment = MESSAGES.roadmap.finding_issues_close_comment.format(commit=commit_label)
            closes.append(
                PlannedClose(
                    number=hit.number,
                    comment=comment,
                    job=marker.job,
                    check=marker.check,
                )
            )
    return edits, closes


def _build_request_plan(
    repo: str,
    creates: Sequence[PlannedCreate],
    edits: Sequence[PlannedBodyEdit],
    closes: Sequence[PlannedClose],
) -> tuple[tuple[PlannedRequest, ...], tuple[PlannedRequest, ...]]:
    reads = (_search_request(repo),)
    writes: list[PlannedRequest] = []
    for edit in edits:
        writes.append(_planned_write("PATCH", f"/repos/{repo}/issues/{edit.number}", "edit body"))
    for close in closes:
        writes.append(
            _planned_write(
                "POST", f"/repos/{repo}/issues/{close.number}/comments", "comment before close"
            )
        )
        writes.append(
            _planned_write("PATCH", f"/repos/{repo}/issues/{close.number}", "close completed")
        )
    for create in creates:
        writes.append(_planned_write("POST", f"/repos/{repo}/issues", create.candidate.title))
    return reads, tuple(writes)


def plan_finding_issues(
    groups: Sequence[FindingIssueGroup],
    *,
    repo: str,
    job: str | None = None,
    commit: str = "",
    last_run: datetime | None = None,
    now: datetime | None = None,
    declared_scopes: Collection[str] | None = None,
    existing_issues: Sequence[IssueSearchHit] | None = None,
    client: GitHubClient | None = None,
    dry_run: bool = False,
) -> FindingIssuesPlan:
    """Compute creates, body edits, closes, and deferred work for `groups`."""
    current_time = now or datetime.now(UTC)
    scopes = frozenset(declared_scopes) if declared_scopes is not None else _load_declared_scopes()
    if existing_issues is not None:
        raw_hits = list(existing_issues)
    elif dry_run:
        raw_hits = []
    else:
        gh_client = client or get_github_session().client
        raw_hits = gh_client.search_issue_bodies(repo, CONST_ROADMAP_FINDING_ISSUE_MARKER)

    limits = _finding_issue_limits()
    hits = _recent_hits(raw_hits, current_time)
    effective_job = job or (groups[0].job if len({g.job for g in groups}) == 1 else None)
    cap = effective_new_issue_cap(
        hits,
        job=effective_job,
        last_run=last_run,
        now=current_time,
        issue_limit=limits.issue_limit,
        weekly_issue_limit=limits.weekly_issue_limit,
    )
    open_by_key, not_planned_by_key = _index_hits(hits)
    creates, edits, left, deferred, seen_keys = _plan_present_groups(
        groups,
        repo=repo,
        open_by_key=open_by_key,
        not_planned_by_key=not_planned_by_key,
        declared_scopes=scopes,
        cap=cap,
        findings_limit=limits.findings_limit,
    )
    group_jobs = frozenset(g.job for g in groups)
    miss_edits, closes = _plan_missing_groups(
        open_by_key=open_by_key,
        seen_keys=seen_keys,
        job=effective_job,
        group_jobs=group_jobs,
        commit=commit,
    )
    all_edits = [*edits, *miss_edits]
    reads, writes = _build_request_plan(repo, creates, all_edits, closes)
    return FindingIssuesPlan(
        repo=repo,
        creates=tuple(creates),
        edits=tuple(all_edits),
        closes=tuple(closes),
        left=tuple(left),
        deferred_findings=tuple(deferred),
        requests=reads,
        writes=writes,
        dry_run=dry_run,
        mode="dry-run" if dry_run else "plan",
        effective_cap=cap,
    )


def dry_run_finding_issues(
    repo: str,
    groups: Sequence[FindingIssueGroup] = (),
    *,
    job: str | None = None,
    commit: str = "",
    last_run: datetime | None = None,
    existing_issues: Sequence[IssueSearchHit] | None = None,
) -> FindingIssuesPlan:
    """Return planned requests and actions without sending any GitHub or model requests."""
    return plan_finding_issues(
        groups,
        repo=repo,
        job=job,
        commit=commit,
        last_run=last_run,
        existing_issues=existing_issues,
        dry_run=True,
    )


def _file_via_intake(
    candidate: NewCandidate,
    *,
    repo: str,
    store: RoadmapStore | None,
    model: IntakeModel | None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None,
) -> int | None:
    if filer is not None:
        outcome = filer(candidate)
        if isinstance(outcome, CandidateOutcome):
            return outcome.number
        return outcome
    actual_store = store or get_roadmap_store(repo)
    actual_model = model or build_intake_model()
    result = intake_candidate(actual_store, candidate, repo=repo, model=actual_model, confirm=True)
    return result.number


def _emit_doc_finding_sample(repo: str, row: str, check: str, action: str) -> None:
    if not row or not check:
        return
    emit(
        DOCS_FINDINGS_TOTAL,
        1.0,
        {"repo": repo, "row": row, "check": check, "action": action},
    )


def _emit_finding_plan_metrics(repo: str, plan: FindingIssuesPlan) -> None:
    for create in plan.creates:
        _emit_doc_finding_sample(repo, create.group.job, create.group.check, "plan")
    for edit in plan.edits:
        row_name = edit.job or (edit.group.job if edit.group is not None else "")
        check_name = edit.check or (edit.group.check if edit.group is not None else "")
        _emit_doc_finding_sample(repo, row_name, check_name, "plan")
    for close in plan.closes:
        _emit_doc_finding_sample(repo, close.job, close.check, "plan")


def _live_finding_body(body_store: RoadmapStore, edit: PlannedBodyEdit) -> str:
    """The body of `edit` made from the live issue body, so the job blocks that the issue holds
    now stay (#11975)."""
    live = body_store.read_issue_body(edit.number)
    if edit.reason == "findings_changed":
        return replace_marked_text(
            live,
            edit.own_text,
            start_marker=CONST_ROADMAP_FINDING_TEXT_START_MARKER,
            end_marker=CONST_ROADMAP_FINDING_TEXT_END_MARKER,
        )
    fallback = FindingIssueMarker(
        job=edit.job,
        check=edit.check,
        key_hash=edit.key_hash,
        findings_hash=edit.findings_hash,
        misses=edit.misses,
    )
    return _rewrite_marker_misses(live, parse_finding_marker(live) or fallback, edit.misses)


def reconcile_finding_issues(
    groups: Sequence[FindingIssueGroup],
    *,
    repo: str,
    job: str | None = None,
    commit: str = "",
    last_run: datetime | None = None,
    now: datetime | None = None,
    declared_scopes: Collection[str] | None = None,
    existing_issues: Sequence[IssueSearchHit] | None = None,
    store: RoadmapStore | None = None,
    model: IntakeModel | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    client: GitHubClient | None = None,
    confirm: bool = False,
    dry_run: bool = False,
) -> FindingIssuesPlan:
    """Plan and optionally apply finding issue creates, edits, and two-miss closes."""
    plan = plan_finding_issues(
        groups,
        repo=repo,
        job=job,
        commit=commit,
        last_run=last_run,
        now=now,
        declared_scopes=declared_scopes,
        existing_issues=existing_issues,
        client=client,
        dry_run=dry_run,
    )
    if dry_run or not confirm:
        if not dry_run:
            _emit_finding_plan_metrics(repo, plan)
        return plan

    gh_client = client or get_github_session().client
    body_store = (store or get_roadmap_store(repo)) if plan.edits else None
    edited_numbers: list[int] = []
    closed_numbers: list[int] = []
    filed_issues: list[tuple[FindingIssueGroup, int]] = []

    for edit in plan.edits:
        if body_store is not None:
            body_store.write_issue_body(edit.number, _live_finding_body(body_store, edit))
        edited_numbers.append(edit.number)
        row_name = edit.job or (edit.group.job if edit.group is not None else "")
        check_name = edit.check or (edit.group.check if edit.group is not None else "")
        _emit_doc_finding_sample(repo, row_name, check_name, "edit")
    for close in plan.closes:
        post_client_job_comment(
            repo,
            close.number,
            JobComment(
                job=CommentJob.FINDING_ISSUES,
                key=f"close-{close.number}",
                kind=CommentKind.EVENT,
                body=close.comment,
            ),
            client=gh_client,
        )
        gh_client.close_issue(repo, close.number, reason=close.reason)
        closed_numbers.append(close.number)
        _emit_doc_finding_sample(repo, close.job, close.check, "close")
    for create in plan.creates:
        number = _file_via_intake(
            create.candidate, repo=repo, store=store, model=model, filer=filer
        )
        if number is not None:
            filed_issues.append((create.group, number))
            _emit_doc_finding_sample(repo, create.group.job, create.group.check, "create")

    return FindingIssuesPlan(
        repo=plan.repo,
        creates=plan.creates,
        edits=plan.edits,
        closes=plan.closes,
        left=plan.left,
        deferred_findings=plan.deferred_findings,
        requests=plan.requests,
        writes=plan.writes,
        dry_run=False,
        mode="confirm",
        filed=tuple(filed_issues),
        edited=tuple(edited_numbers),
        closed=tuple(closed_numbers),
        effective_cap=plan.effective_cap,
    )


def log_finding_step_result(
    job: RoadmapJob,
    repo: str,
    *,
    groups: int,
    plan: FindingIssuesPlan | None,
    writes: bool,
) -> None:
    """Write the one result line of a run of a finding step for `repo` (#8889), with the counts
    `groups`, `filed`, `edited` and `closed`. A run that may not write (`writes` is false) is
    `planned`. A run that may write is `synced`, or `partial` when intake filed fewer issues than
    the run planned. A run with no plan, such as a repository with no Pages site, has nothing to
    reconcile."""
    filed = len(plan.filed) if plan is not None else 0
    planned_creates = len(plan.creates) if plan is not None else 0
    if not writes:
        result = FindingStepResult.PLANNED
    elif filed < planned_creates:
        result = FindingStepResult.PARTIAL
    else:
        result = FindingStepResult.SYNCED
    log_job_result(
        job,
        repo,
        None,
        result.value,
        counts={
            "groups": groups,
            "filed": filed,
            "edited": len(plan.edited) if plan is not None else 0,
            "closed": len(plan.closed) if plan is not None else 0,
        },
    )


def render_finding_issues_plan(plan: FindingIssuesPlan) -> str:
    """Render concise human-readable plan summary for `--plan` or `--confirm` output."""
    texts = MESSAGES.roadmap
    lines = [texts.finding_issues_title.format(repo=plan.repo, mode=plan.mode)]
    for create in plan.creates:
        lines.append(f"- create `{create.candidate.title}` ({create.findings_count} findings)")
    for edit in plan.edits:
        lines.append(f"- edit #{edit.number} ({edit.reason}, misses={edit.misses})")
    for close in plan.closes:
        lines.append(f"- close #{close.number} ({close.reason})")
    for group in plan.left:
        lines.append(f"- defer `{group.key}` ({group.normalized_category().value})")
    if plan.mode == "confirm":
        lines.append(
            texts.finding_issues_applied.format(
                filed=len(plan.filed),
                edited=len(plan.edited),
                closed=len(plan.closed),
                left=len(plan.left),
            )
        )
    else:
        lines.append(
            texts.finding_issues_summary.format(
                creates=len(plan.creates),
                edits=len(plan.edits),
                closes=len(plan.closes),
                left=len(plan.left),
                cap=plan.effective_cap,
            )
        )
    return "\n".join(lines)


def load_finding_groups(
    path: Path, *, default_repo: str = "", default_job: str = ""
) -> tuple[FindingIssueGroup, ...]:
    """Load finding groups from a JSON file (`list[dict]`)."""
    raw: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValidationError("Finding groups file must hold a JSON list.", field="findings_file")
    groups: list[FindingIssueGroup] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValidationError(
                "Each finding group entry must be an object.", field="findings_file"
            )
        entries = tuple(
            FindingEntry(
                location=str(f["location"]),
                rule=str(f["rule"]),
                text=str(f["text"]),
                proposed_fix=str(f.get("proposed_fix", "")),
            )
            for f in item.get("findings", ())
        )
        groups.append(
            FindingIssueGroup(
                repo=str(item.get("repo") or default_repo),
                job=str(item.get("job") or default_job or "finding-issues"),
                check=str(item["check"]),
                key=str(item["key"]),
                kind=str(item.get("kind", FindingKind.DOCS.value)),
                findings=entries,
                area=str(item.get("area", "")),
                category=item.get("category"),
                title=item.get("title"),
            )
        )
    return tuple(groups)


__all__ = [
    "FindingCategory",
    "FindingEntry",
    "FindingIssueGroup",
    "FindingIssueMarker",
    "FindingIssuesPlan",
    "FindingKind",
    "PlannedBodyEdit",
    "PlannedClose",
    "PlannedCreate",
    "dry_run_finding_issues",
    "effective_new_issue_cap",
    "findings_digest",
    "format_finding_marker",
    "group_key_hash",
    "load_finding_groups",
    "log_finding_step_result",
    "parse_finding_marker",
    "plan_finding_issues",
    "reconcile_finding_issues",
    "render_finding_body",
    "render_finding_issues_plan",
    "render_finding_title",
]
