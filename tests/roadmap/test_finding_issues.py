"""Fingerprint-keyed finding issues: dedupe, body edits, miss close, caps, plan and dry-run (#5153)."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from typer.testing import CliRunner

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_FINDING_ISSUE_MARKER,
    CONST_ROADMAP_FINDING_TEXT_END_MARKER,
    CONST_ROADMAP_FINDING_TEXT_START_MARKER,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.client import IssueSearchHit
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.github.session import get_github_session
from devops_cli.main import app
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingKind,
    dry_run_finding_issues,
    findings_digest,
    format_finding_marker,
    group_key_hash,
    log_finding_step_result,
    parse_finding_marker,
    reconcile_finding_issues,
    render_finding_title,
)
from devops_cli.roadmap.intake.intake import Filer, NewCandidate
from devops_cli.roadmap.job_result import RoadmapJob
from devops_cli.roadmap.stores.store import GitHubState, encode_job_record, with_record
from tests.support.fakes.github import API, GitHubApiFake, github_json, quota_headers
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields

_REPO = "octo/repo"
_NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def _search_path() -> str:
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{_REPO}'
    return f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}"


def _finding(
    location: str = "docs/index.md:10",
    rule: str = "broken-link",
    text: str = "Target page does not exist.",
    proposed_fix: str = "Point to docs/guide.md.",
) -> FindingEntry:
    return FindingEntry(
        location=location,
        rule=rule,
        text=text,
        proposed_fix=proposed_fix,
    )


def _group(
    key: str = "docs/index.md",
    *,
    job: str = "docs-audit",
    check: str = "links",
    kind: FindingKind = FindingKind.DOCS,
    area: str = "",
    category: FindingCategory | None = None,
    findings: tuple[FindingEntry, ...] | None = None,
) -> FindingIssueGroup:
    return FindingIssueGroup(
        repo=_REPO,
        job=job,
        check=check,
        key=key,
        kind=kind,
        area=area,
        category=category,
        findings=(_finding(),) if findings is None else findings,
    )


def _route_search(api: GitHubApiFake, *issues: dict[str, Any]) -> None:
    get_github_rate_limiter().update_quota(
        "search", remaining=30, limit=30, reset_epoch=time.time() + 60.0
    )
    payload = {"total_count": len(issues), "incomplete_results": False, "items": list(issues)}
    quota = quota_headers(29, resource="search", limit=30)
    api.route("GET", _search_path(), github_json(payload, headers=quota))


def _marked_body(
    group: FindingIssueGroup, *, findings_hash: str | None = None, misses: int = 0
) -> str:
    k_hash = group_key_hash(group.repo, group.check, group.key)
    f_hash = findings_hash or findings_digest(
        group.findings[:DEFAULT_ROADMAP_FINDING_ISSUES_FINDINGS_LIMIT]
    )
    marker = format_finding_marker(
        job=group.job,
        check=group.check,
        key_hash=k_hash,
        findings_hash=f_hash,
        misses=misses,
    )
    return f"## Findings\n\n- [ ] sample\n\n{marker}"


def _issue_hit(
    number: int,
    group: FindingIssueGroup,
    *,
    findings_hash: str | None = None,
    misses: int = 0,
    state: str = "open",
    state_reason: str | None = None,
    created_at: datetime | None = None,
    closed_at: datetime | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "number": number,
        "state": state,
        "state_reason": state_reason,
        "body": _marked_body(group, findings_hash=findings_hash, misses=misses),
    }
    if created_at is not None:
        payload["created_at"] = created_at.isoformat().replace("+00:00", "Z")
    if closed_at is not None:
        payload["closed_at"] = closed_at.isoformat().replace("+00:00", "Z")
    return payload


def _calls_for(api: GitHubApiFake, method: str, suffix: str = "", *, start: int = 0) -> list[Any]:
    return [
        req
        for req in api.sent[start:]
        if req.method == method and str(req.url).removeprefix(API).startswith(suffix)
    ]


def test_two_runs_with_same_findings_file_once_and_make_zero_edits(
    github_api: GitHubApiFake,
) -> None:
    """First run files one candidate through intake; second run sends zero creates or edits."""
    group = _group()
    filed: list[NewCandidate] = []
    client = get_github_session().client

    def _filer(candidate: NewCandidate) -> int:
        filed.append(candidate)
        return 101

    _route_search(github_api)
    first = reconcile_finding_issues(
        [group],
        repo=_REPO,
        job=group.job,
        now=_NOW,
        declared_scopes={"docs", "roadmap"},
        filer=_filer,
        client=client,
        confirm=True,
    )

    assert len(filed) == 1
    assert filed[0].filed_by is Filer.AGENT
    parsed = parse_finding_marker(filed[0].body)
    assert parsed is not None
    assert (parsed.job, parsed.check, parsed.misses) == ("docs-audit", "links", 0)
    assert first.filed == ((group, 101),)

    _route_search(github_api, _issue_hit(101, group))
    second = reconcile_finding_issues(
        [group],
        repo=_REPO,
        job=group.job,
        now=_NOW,
        declared_scopes={"docs", "roadmap"},
        filer=_filer,
        client=client,
        confirm=True,
    )

    assert len(filed) == 1
    assert (second.filed, second.edited, second.closed) == ((), (), ())
    assert _calls_for(github_api, "PATCH") == []


def test_a_finding_step_logs_its_outcome_and_counts_on_one_result_line(
    github_api: GitHubApiFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A run that may not write is `planned`, a run that filed each planned issue is `synced`,
    and a run that filed fewer is `partial`, each with the counts of its groups and writes
    (#8889)."""
    group = _group()
    client = get_github_session().client
    numbers: list[int | None] = [None, 101]

    def _filer(_candidate: NewCandidate) -> int | None:
        return numbers.pop(0)

    with caplog.at_level(logging.INFO):
        for confirm in (False, True, True):
            _route_search(github_api)
            plan = reconcile_finding_issues(
                [group],
                repo=_REPO,
                job=group.job,
                now=_NOW,
                filer=_filer,
                client=client,
                confirm=confirm,
            )
            log_finding_step_result(
                RoadmapJob.PAGES_HEALTH, _REPO, groups=1, plan=plan, writes=confirm
            )

    assert [
        {name: line[name] for name in ("job", "repo", "result", "success", "groups", "filed")}
        for line in result_fields(caplog)
    ] == [
        {
            "job": "pages_health",
            "repo": _REPO,
            "result": result,
            "success": success,
            "groups": "1",
            "filed": filed,
        }
        for result, success, filed in (
            ("planned", "true", "0"),
            ("partial", "false", "0"),
            ("synced", "true", "1"),
        )
    ]


def test_changed_findings_edit_open_issue_body_once(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A changed findings hash writes one marked body through the store, with no client PATCH."""
    old_group = _group(findings=(_finding(location="docs/a.md:1"),))
    new_group = _group(findings=(_finding(location="docs/a.md:2", text="Updated link defect."),))
    number = roadmap_store.seed_issue("fix(docs): broken link", body="Old finding body.")
    _route_search(github_api, _issue_hit(number, old_group))

    result = reconcile_finding_issues(
        [new_group],
        repo=_REPO,
        job=new_group.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    assert result.edited == (number,)
    assert [w.number for w in writes] == [number]
    assert _calls_for(github_api, "PATCH") == []
    body = roadmap_store.read_issue_body(number)
    marker = parse_finding_marker(body)
    assert marker is not None
    assert marker.findings_hash == findings_digest(new_group.findings)
    assert "Updated link defect." in body
    assert body.startswith(CONST_ROADMAP_FINDING_TEXT_START_MARKER)
    assert body.rstrip().endswith(CONST_ROADMAP_FINDING_TEXT_END_MARKER)


def test_a_changed_finding_keeps_the_record_refine_and_alternatives(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A confirmed finding edit keeps the record block, the refine section and the alternatives
    block, and writes through the store."""
    old_group = _group(findings=(_finding(location="docs/a.md:1"),))
    new_group = _group(findings=(_finding(location="docs/a.md:2", text="Updated link defect."),))
    live = (
        "Old finding text.\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nPlan text.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nAlternatives check.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    number = roadmap_store.seed_issue(
        "fix(docs): broken link",
        body=with_record(live, encode_job_record({}, {"Status": "Ready"})),
    )
    _route_search(github_api, _issue_hit(number, old_group))

    result = reconcile_finding_issues(
        [new_group],
        repo=_REPO,
        job=new_group.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    body = roadmap_store.read_issue_body(number)
    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    issue = roadmap_store.issue(number)
    assert result.edited == (number,)
    assert [w.number for w in writes] == [number]
    assert _calls_for(github_api, "PATCH") == []
    assert issue is not None
    assert issue.job_record.get("Status") == "Ready"
    assert CONST_ROADMAP_REFINE_START_MARKER in body
    assert CONST_ROADMAP_REFINE_END_MARKER in body
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER in body
    assert CONST_ROADMAP_ALTERNATIVES_END_MARKER in body


def test_a_finding_body_edit_keeps_job_blocks_after_the_finding_text(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """The new finding text sits between the finding markers, with the job blocks after the end
    marker kept."""
    old_group = _group(findings=(_finding(location="docs/a.md:1"),))
    new_group = _group(findings=(_finding(location="docs/a.md:2", text="Updated link defect."),))
    alternatives = (
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nAlternatives check.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    live = (
        f"{CONST_ROADMAP_FINDING_TEXT_START_MARKER}\nOld finding text.\n\n"
        f"{CONST_ROADMAP_FINDING_TEXT_END_MARKER}\n\n{alternatives}"
    )
    number = roadmap_store.seed_issue("fix(docs): broken link", body=live)
    _route_search(github_api, _issue_hit(number, old_group))

    reconcile_finding_issues(
        [new_group],
        repo=_REPO,
        job=new_group.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    body = roadmap_store.read_issue_body(number)
    start = body.index(CONST_ROADMAP_FINDING_TEXT_START_MARKER)
    end = body.index(CONST_ROADMAP_FINDING_TEXT_END_MARKER)
    assert "Updated link defect." in body[start:end]
    assert body[end + len(CONST_ROADMAP_FINDING_TEXT_END_MARKER) :].strip() == alternatives


def test_a_clean_run_keeps_an_alternatives_block_that_the_search_hit_lacks(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A clean run changes only the miss count of the live body and keeps a block that a job
    wrote after the search hit was read."""
    group = _group()
    live = (
        f"{CONST_ROADMAP_FINDING_TEXT_START_MARKER}\n{_marked_body(group)}\n\n"
        f"{CONST_ROADMAP_FINDING_TEXT_END_MARKER}\n\n"
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\nAlternatives check.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    number = roadmap_store.seed_issue("fix(docs): broken link", body=live)
    _route_search(github_api, _issue_hit(number, group, misses=0))

    result = reconcile_finding_issues(
        [],
        repo=_REPO,
        job=group.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    body = roadmap_store.read_issue_body(number)
    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    assert result.edited == (number,)
    assert [w.number for w in writes] == [number]
    assert _calls_for(github_api, "PATCH") == []
    assert body == live.replace("misses=0", "misses=1")
    assert CONST_ROADMAP_ALTERNATIVES_START_MARKER in body


def test_clean_runs_increment_miss_then_close_with_commit_comment(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """First clean run sets misses=1; second clean run comments with commit and closes."""
    group = _group()
    number = roadmap_store.seed_issue("fix(docs): broken link", body=_marked_body(group, misses=0))
    github_api.route("POST", f"/repos/{_REPO}/issues/{number}/comments", github_json({"id": 9001}))

    _route_search(github_api, _issue_hit(number, group, misses=0))
    miss_one = reconcile_finding_issues(
        [],
        repo=_REPO,
        job=group.job,
        commit="deadbeef123",
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    assert [w.number for w in writes] == [number]
    assert _calls_for(github_api, "PATCH") == []
    marker = parse_finding_marker(roadmap_store.read_issue_body(number))
    assert marker is not None
    assert marker.misses == 1
    assert (miss_one.edited, miss_one.closed) == ((number,), ())

    mark = len(github_api.sent)
    github_api.route("PATCH", f"/repos/{_REPO}/issues/{number}", github_json({"number": number}))
    _route_search(github_api, _issue_hit(number, group, misses=1))
    miss_two = reconcile_finding_issues(
        [],
        repo=_REPO,
        job=group.job,
        commit="cafebabe456",
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    comments = _calls_for(
        github_api, "POST", f"/repos/{_REPO}/issues/{number}/comments", start=mark
    )
    close_patches = _calls_for(github_api, "PATCH", f"/repos/{_REPO}/issues/{number}", start=mark)
    assert miss_two.closed == (number,)
    assert len(comments) == 1
    assert "cafebabe456" in json.loads(comments[0].content)["body"]
    assert len(close_patches) == 1
    assert json.loads(close_patches[0].content) == {"state": "closed", "state_reason": "completed"}


def test_not_planned_issue_stays_closed_and_updates_only_on_hash_change(
    github_api: GitHubApiFake, roadmap_store: InMemoryRoadmapStore
) -> None:
    """A not_planned issue sends zero writes when hash matches and edits without reopen on change."""
    group = _group(findings=(_finding(location="docs/x.md:4"),))
    number = roadmap_store.seed_issue(
        "fix(docs): broken link",
        body=_marked_body(group),
        state=GitHubState.CLOSED,
        state_reason="not_planned",
        closed_at=_NOW,
    )
    _route_search(
        github_api,
        _issue_hit(number, group, state="closed", state_reason="not_planned", closed_at=_NOW),
    )

    same = reconcile_finding_issues(
        [group],
        repo=_REPO,
        job=group.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )
    assert (same.filed, same.edited, same.closed) == ((), (), ())
    assert _calls_for(github_api, "PATCH") == []
    assert roadmap_store.job_writes() == []

    changed = _group(findings=(_finding(location="docs/x.md:9", text="New defect."),))
    _route_search(
        github_api,
        _issue_hit(number, group, state="closed", state_reason="not_planned", closed_at=_NOW),
    )
    updated = reconcile_finding_issues(
        [changed],
        repo=_REPO,
        job=changed.job,
        now=_NOW,
        store=roadmap_store,
        client=get_github_session().client,
        confirm=True,
    )

    writes = [w for w in roadmap_store.job_writes() if w.operation == "write_issue_body"]
    assert updated.edited == (number,)
    assert updated.filed == ()
    assert [w.number for w in writes] == [number]
    assert _calls_for(github_api, "PATCH") == []
    assert "New defect." in roadmap_store.read_issue_body(number)


def test_caps_sort_worst_first_apply_soft_cap_and_cap_findings_at_twenty(
    github_api: GitHubApiFake,
) -> None:
    """Base cap (3), soft cap (+3 capped at 10 in 7d), worst-first order, and 20 findings/issue."""
    categories = [
        FindingCategory.STYLE,
        FindingCategory.LINT,
        FindingCategory.STALE_DOCS,
        FindingCategory.MISSING_FUNCTIONALITY,
        FindingCategory.LINKS,
        FindingCategory.PAGES_FAULTS,
        FindingCategory.STYLE,
        FindingCategory.LINT,
        FindingCategory.LINKS,
        FindingCategory.PAGES_FAULTS,
    ]
    groups = [_group(f"key-{idx}", category=cat) for idx, cat in enumerate(categories)]
    filed_titles: list[str] = []

    def _filer(candidate: NewCandidate) -> int:
        filed_titles.append(candidate.title)
        return 200 + len(filed_titles)

    _route_search(github_api)
    capped = reconcile_finding_issues(
        groups,
        repo=_REPO,
        job="docs-audit",
        now=_NOW,
        declared_scopes={"docs"},
        filer=_filer,
        client=get_github_session().client,
        confirm=True,
    )
    assert len(capped.filed) == 3
    assert [g.category for g, _ in capped.filed] == [
        FindingCategory.PAGES_FAULTS,
        FindingCategory.PAGES_FAULTS,
        FindingCategory.LINKS,
    ]
    assert len(capped.left) == 7
    assert [g.category for g in capped.left] == [
        FindingCategory.LINKS,
        FindingCategory.MISSING_FUNCTIONALITY,
        FindingCategory.STALE_DOCS,
        FindingCategory.LINT,
        FindingCategory.LINT,
        FindingCategory.STYLE,
        FindingCategory.STYLE,
    ]

    # Soft cap scenario: 8 marked issues created in last 7 days, 1 completed after last_run -> cap = 2.
    last_run = _NOW - timedelta(hours=6)
    recent_hits = [
        _issue_hit(
            300 + idx,
            _group(f"old-{idx}", job="docs-audit" if idx == 0 else "other-job"),
            state="closed" if idx == 0 else "open",
            state_reason="completed" if idx == 0 else None,
            created_at=_NOW - timedelta(days=2),
            closed_at=_NOW - timedelta(hours=2) if idx == 0 else None,
        )
        for idx in range(8)
    ]
    _route_search(github_api, *recent_hits)
    soft_candidates: list[NewCandidate] = []
    soft_result = reconcile_finding_issues(
        groups[:6],
        repo=_REPO,
        job="docs-audit",
        last_run=last_run,
        now=_NOW,
        declared_scopes={"docs"},
        filer=lambda c: soft_candidates.append(c) or 400,
        client=get_github_session().client,
        confirm=True,
    )
    assert (soft_result.effective_cap, len(soft_result.filed), len(soft_result.left)) == (2, 2, 4)

    # Group with 25 findings puts 20 in issue body and defers 5.
    many = tuple(_finding(location=f"docs/p{i:02d}.md:1") for i in range(25))
    big_group = _group("big-key", findings=many)
    _route_search(github_api)
    overflow_candidates: list[NewCandidate] = []
    big_res = reconcile_finding_issues(
        [big_group],
        repo=_REPO,
        job="docs-audit",
        now=_NOW,
        declared_scopes={"docs"},
        filer=lambda c: overflow_candidates.append(c) or 500,
        client=get_github_session().client,
        confirm=True,
    )
    assert len(big_res.creates) == 1
    assert big_res.creates[0].findings_count == 20
    assert len(big_res.creates[0].deferred_findings) == 5
    assert overflow_candidates[0].body.count("- [ ] ") == 20


def test_one_search_declared_scopes_plan_mode_and_dry_run(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """Verify 1 search per run, declared scopes (`docs(docs)`, `feat(<area>)`, `ci(docs)`), plan writes 0, dry-run reads 0."""
    docs_g = _group(
        "docs-key", check="links", kind=FindingKind.DOCS, category=FindingCategory.LINKS
    )
    feat_g = _group("feat-key", check="missing", kind=FindingKind.FEAT, area="cli")
    pages_g = _group(
        "pages-key", check="deploy", kind=FindingKind.CI, category=FindingCategory.PAGES_FAULTS
    )
    changed_existing = _group("existing-key", findings=(_finding(location="docs/old.md:1"),))
    changed_next = _group("existing-key", findings=(_finding(location="docs/new.md:2"),))
    clean_group = _group("clean-key")

    existing_payloads = [
        _issue_hit(11, changed_existing),
        _issue_hit(12, clean_group, misses=1),
    ]
    existing_models = [IssueSearchHit.model_validate(item) for item in existing_payloads]
    # Dry-run sends 0 requests and plans create, edit, close when given in-memory snapshot.
    dry = dry_run_finding_issues(
        _REPO,
        [docs_g, feat_g, pages_g, changed_next],
        job="docs-audit",
        commit="abc999",
        existing_issues=existing_models,
    )
    assert github_api.sent == []
    assert (len(dry.creates), len(dry.edits), len(dry.closes)) == (3, 1, 1)
    assert [c.candidate.title.split(":", 1)[0] for c in dry.creates] == [
        "ci(docs)",
        "docs(docs)",
        "feat(cli)",
    ]

    # Plan mode reads GitHub with 1 search and sends 0 writes.
    _route_search(github_api, *existing_payloads)
    planned = reconcile_finding_issues(
        [docs_g, changed_next],
        repo=_REPO,
        job="docs-audit",
        commit="abc999",
        now=_NOW,
        declared_scopes={"docs", "cli"},
        client=get_github_session().client,
        confirm=False,
    )
    assert len(github_api.sent) == 1
    assert github_api.sent[0].method == "GET"
    assert (len(planned.creates), len(planned.edits), len(planned.closes)) == (1, 1, 1)
    assert (planned.filed, planned.edited, planned.closed) == ((), (), ())

    # CLI `--dry-run` exits 0 without touching GitHub, and `--plan` reads once and writes nothing.
    findings_json = tmp_path / "groups.json"
    findings_json.write_text(
        json.dumps(
            [
                {
                    "check": "links",
                    "key": "docs/long-" + "x" * 70,
                    "kind": "docs",
                    "findings": [
                        {
                            "location": "docs/a.md:1",
                            "rule": "broken-link",
                            "text": "Missing target",
                        }
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    dry_res = runner.invoke(
        app,
        [
            "roadmap",
            "finding-issues",
            "--repo",
            _REPO,
            "--findings-file",
            str(findings_json),
            "--job",
            "docs-audit",
            "--dry-run",
        ],
    )
    assert dry_res.exit_code == 0
    assert "GET" in dry_res.stdout

    _route_search(github_api)
    plan_res = runner.invoke(
        app,
        [
            "roadmap",
            "finding-issues",
            "--repo",
            _REPO,
            "--findings-file",
            str(findings_json),
            "--job",
            "docs-audit",
            "--plan",
        ],
    )
    assert plan_res.exit_code == 0
    assert "Planned create=1" in plan_res.stdout


def test_marker_validation_and_file_loading(tmp_path: Path) -> None:
    """Reject invalid marker fields or non-list finding files with ValidationError."""
    from devops_cli.roadmap.finding_issues import load_finding_groups, render_finding_issues_plan

    with pytest.raises(ValidationError, match="job") as job_err:
        format_finding_marker(
            job="bad job", check="links", key_hash="a" * 64, findings_hash="b" * 64
        )
    assert job_err.value.error_code == "VALIDATION_ERROR"
    with pytest.raises(ValidationError, match="misses") as miss_err:
        format_finding_marker(
            job="docs", check="links", key_hash="a" * 64, findings_hash="b" * 64, misses=-1
        )
    assert miss_err.value.error_code == "VALIDATION_ERROR"
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError, match="JSON list") as list_err:
        load_finding_groups(bad, default_repo=_REPO)
    assert list_err.value.error_code == "VALIDATION_ERROR"

    dry = dry_run_finding_issues(_REPO, [_group("k1")], job="docs-audit")
    rendered = render_finding_issues_plan(dry)
    assert "Planned create=1" in rendered


_SCOPE_ENTRY = '{name: "scope/roadmap", color: "DCDCD6", description: "The roadmap jobs"}'


@pytest.mark.parametrize(
    "labels_file",
    [f"- {_SCOPE_ENTRY}\n", f"labels:\n  - {_SCOPE_ENTRY}\n"],
    ids=["list-form", "mapping-form"],
)
def test_a_finding_title_takes_its_scope_from_the_labels_file(
    labels_file: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A finding title keeps the area scope that `.github/labels.yml` of the checkout declares,
    in the list form of the repository template and in the `labels` mapping form."""
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "labels.yml").write_text(labels_file, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    group = _group(kind=FindingKind.FEAT, area="roadmap")

    assert render_finding_title(group).startswith("feat(roadmap): ")


@pytest.mark.parametrize(
    "labels_file", ["", "not: a list\n", "- [\n"], ids=["empty", "no-list", "not-yaml"]
)
def test_a_labels_file_that_is_no_label_list_stops_a_finding_title(
    labels_file: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A labels file that holds no label specs raises the validation error of the package, which
    names the file, so a command stops with one error line."""
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "labels.yml").write_text(labels_file, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match=r"\.github/labels\.yml can't be read"):
        render_finding_title(_group(kind=FindingKind.FEAT, area="roadmap"))


def test_reconcile_emits_docs_findings_counter_sample(otlp: Any) -> None:
    """Reconciling a finding group emits `devops_cli_docs_findings_total` with 4 labels (#5159)."""
    from devops_cli.telemetry.instruments import DOCS_FINDINGS_TOTAL

    group = FindingIssueGroup(
        repo="octo/repo",
        job="docs-audit",
        check="links",
        key="README.md",
        kind=FindingKind.DOCS,
        findings=(FindingEntry(location="README.md:1", rule="MD057", text="Broken link"),),
    )
    otlp.clear()
    reconcile_finding_issues(
        [group],
        repo="octo/repo",
        job="docs-audit",
        existing_issues=(),
        filer=lambda _c: 101,
        confirm=True,
    )

    points = otlp.points(DOCS_FINDINGS_TOTAL.name)
    assert points == [
        (
            {"repo": "octo/repo", "row": "docs-audit", "check": "links", "action": "create"},
            1.0,
        )
    ]


def test_no_completed_bonus_when_old_issue_closed_after_last_run() -> None:
    """An old completed issue never raises a run cap above `roadmap.finding_issues.issue_limit` (#8890)."""
    from devops_cli.roadmap.finding_issues import effective_new_issue_cap

    last_run = _NOW - timedelta(hours=6)
    old_completed = IssueSearchHit.model_validate(
        _issue_hit(
            701,
            _group("old-done", job="docs-audit"),
            state="closed",
            state_reason="completed",
            created_at=_NOW - timedelta(days=10),
            closed_at=_NOW - timedelta(hours=2),
        )
    )

    cap = effective_new_issue_cap([old_completed], job="docs-audit", last_run=last_run, now=_NOW)

    assert cap == 3


def test_finding_issues_cap_respects_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """`DEVOPS_CLI_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT=1` lowers the run cap to 1 (#8890)."""
    from devops_cli.roadmap.finding_issues import effective_new_issue_cap

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_FINDING_ISSUES_ISSUE_LIMIT", "1")
    groups = [_group(f"key-{idx}", job="docs-audit") for idx in range(3)]
    plan = dry_run_finding_issues(_REPO, groups, job="docs-audit")

    assert (
        effective_new_issue_cap((), job="docs-audit", last_run=None, now=_NOW),
        plan.effective_cap,
    ) == (1, 1)
