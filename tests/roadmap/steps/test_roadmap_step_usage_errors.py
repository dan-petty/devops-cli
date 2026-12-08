"""Tests for `devops_cli.roadmap.steps.usage_errors` (#8887)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any, get_type_hints
from urllib.parse import urlencode

import httpx2
import pytest

from devops_cli import __version__
from devops_cli.config.constants import CONST_ROADMAP_FINDING_ISSUE_MARKER
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import RoadmapConfig
from devops_cli.github import rate_limiter
from devops_cli.roadmap.finding_issues import FindingKind, format_finding_marker, group_key_hash
from devops_cli.roadmap.intake.intake import NewCandidate
from devops_cli.telemetry.usage_error_report import (
    CallerFilter,
    ProposalClass,
    UsageErrorReport,
    UsageErrorRow,
    UsageSource,
)
from devops_cli.telemetry.usage_errors import LOG_BODY, UsageErrorKind
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.paths import REPO_ROOT

usage_errors_module: Any = None
try:
    from devops_cli.roadmap.steps import usage_errors as loaded_usage_errors

    usage_errors_module = loaded_usage_errors
except ImportError:
    pass

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/project"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.fixture
def seed_quotas(github_api: GitHubApiFake) -> None:
    limiter = rate_limiter.get_github_rate_limiter()
    limiter.update_quota("search", remaining=30, limit=30, reset_epoch=time.time() + 600.0)
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=time.time() + 3600.0)
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json({"total_count": 0, "incomplete_results": False, "items": []}),
    )


def _row(
    *,
    kind: UsageErrorKind = UsageErrorKind.UNKNOWN_OPTION,
    command_path: str = "gh pr",
    name: str | None = "--missing-flag",
    count: int = 8,
    distinct_days: int = 4,
    callers: list[str] | None = None,
    suggestion: str | None = "--limit",
    proposal_class: ProposalClass = ProposalClass.FLAG_CANDIDATE,
    is_proposal: bool = True,
) -> UsageErrorRow:
    return UsageErrorRow(
        kind=kind,
        command_path=command_path,
        name=name,
        count=count,
        distinct_days=distinct_days,
        callers=callers or ["agent"],
        first_date="2026-12-03",
        last_date="2026-12-06",
        suggestion=suggestion,
        proposal_class=proposal_class,
        is_proposal=is_proposal,
    )


def _report(rows: list[UsageErrorRow]) -> UsageErrorReport:
    return UsageErrorReport(
        source=UsageSource.LOKI,
        since=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        until=NOW,
        caller=CallerFilter.AGENT,
        total_records=sum(row.count for row in rows),
        total_groups=len(rows),
        rows=rows,
    )


def test_usage_errors_mode_defaults_to_plan() -> None:
    """Verify `roadmap.usage_errors.mode` exists on RoadmapConfig and defaults to `plan` (#8887)."""
    config = RoadmapConfig()
    hints = get_type_hints(type(config.usage_errors))

    assert config.usage_errors.mode == "plan"
    assert hints["mode"] is RowMode


def test_plan_five_fixture_rows_creates_updates_and_skips(
    github_api: GitHubApiFake,
    seed_quotas: None,
) -> None:
    """Five fixture rows plan 1 new issue, 1 body update, and skip inactive/resolved/absent rows."""
    assert usage_errors_module is not None
    existing_key = group_key_hash(REPO, ProposalClass.HELP_CANDIDATE.value, "pr view")
    old_marker = format_finding_marker(
        job="usage-errors",
        check=ProposalClass.HELP_CANDIDATE.value,
        key_hash=existing_key,
        findings_hash="0" * 64,
        misses=0,
    )
    query = f'"{CONST_ROADMAP_FINDING_ISSUE_MARKER}" in:body is:issue repo:{REPO}'
    github_api.route(
        "GET",
        f"/search/issues?{urlencode({'q': query, 'per_page': 100, 'page': 1})}",
        github_json(
            {
                "total_count": 1,
                "incomplete_results": False,
                "items": [
                    {
                        "number": 42,
                        "title": "docs(docs): existing finding",
                        "body": f"Old finding\n\n{old_marker}",
                        "state": "open",
                        "state_reason": None,
                        "created_at": "2026-12-05T00:00:00Z",
                    }
                ],
            }
        ),
    )

    fixture_report = _report(
        [
            _row(command_path="gh pr", name="--foo", proposal_class=ProposalClass.FLAG_CANDIDATE),
            _row(command_path="gh pr", name="--bar", proposal_class=ProposalClass.FLAG_CANDIDATE),
            _row(
                kind=UsageErrorKind.MISSING_ARGUMENT,
                command_path="pr view",
                name="number",
                suggestion=None,
                proposal_class=ProposalClass.HELP_CANDIDATE,
            ),
            _row(
                command_path="pr list",
                name="--limit",
                proposal_class=ProposalClass.RESOLVED,
            ),
            _row(
                command_path="ci only",
                name="--check",
                proposal_class=ProposalClass.FEATURE_CANDIDATE,
            ),
        ]
    )

    result = usage_errors_module.run_usage_errors(
        REPO,
        mode="plan",
        confirm=True,
        report=fixture_report,
        now=NOW,
    )

    assert result.plan is not None
    assert len(result.plan.creates) == 1
    assert len(result.plan.edits) == 1
    assert result.plan.creates[0].group.kind == FindingKind.FEAT
    assert result.plan.edits[0].number == 42
    assert result.plan.edits[0].group is not None
    assert result.plan.edits[0].group.kind == FindingKind.DOCS
    assert {group.key for group in result.groups} == {"gh pr", "pr view"}
    assert not any(req.startswith(("POST ", "PATCH ")) for req in github_api.requested)


def test_planned_issue_body_contains_fields_and_preserves_masked_value(
    github_api: GitHubApiFake,
    seed_quotas: None,
) -> None:
    """Issue body holds kind, command path, literal <value>, suggestion, counts, days, callers, class."""
    assert usage_errors_module is not None
    fixture_report = _report(
        [
            _row(
                kind=UsageErrorKind.BAD_VALUE,
                command_path="pr view",
                name="<value>",
                count=12,
                distinct_days=5,
                callers=["agent"],
                suggestion="--json",
                proposal_class=ProposalClass.FLAG_CANDIDATE,
            )
        ]
    )

    result = usage_errors_module.run_usage_errors(
        REPO,
        mode="plan",
        report=fixture_report,
        now=NOW,
    )

    assert result.plan is not None
    assert len(result.plan.creates) == 1
    body = result.plan.creates[0].candidate.body
    for expected in (
        "bad_value",
        "pr view",
        "<value>",
        "--json",
        "12",
        "5",
        "agent",
        "flag_candidate",
    ):
        assert expected in body


def test_mode_off_dry_run_and_on_with_confirm(
    github_api: GitHubApiFake,
    seed_quotas: None,
) -> None:
    """Verify mode=off and --dry-run send 0 requests while mode=on + confirm files issues."""
    assert usage_errors_module is not None
    off_res = usage_errors_module.run_usage_errors(REPO, mode="off", now=NOW)
    dry_res = usage_errors_module.run_usage_errors(
        REPO, mode="plan", dry_run=True, loki_url="http://127.0.0.1:3100", now=NOW
    )
    assert github_api.requested == []
    assert off_res.requests == ()
    assert dry_res.dry_run is True

    filed_titles: list[str] = []

    def _fake_filer(candidate: NewCandidate) -> int:
        filed_titles.append(candidate.title)
        return 701

    fixture_report = _report(
        [
            _row(
                command_path="gh pr",
                name="--missing-opt",
                proposal_class=ProposalClass.FLAG_CANDIDATE,
            )
        ]
    )
    on_res = usage_errors_module.run_usage_errors(
        REPO,
        mode="on",
        confirm=True,
        report=fixture_report,
        filer=_fake_filer,
        now=NOW,
    )
    assert len(filed_titles) == 1
    assert on_res.plan is not None
    assert [num for _grp, num in on_res.plan.filed] == [701]


def test_loki_query_reads_agent_7d_only(
    web: WebFake,
) -> None:
    """Live step queries Loki with source=loki, caller=agent over the 7-day window."""
    assert usage_errors_module is not None
    limiter = rate_limiter.get_github_rate_limiter()
    limiter.update_quota("search", remaining=30, limit=30, reset_epoch=time.time() + 600.0)
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=time.time() + 3600.0)
    values: list[list[str]] = []
    for day in (2, 3, 4, 5, 6):
        ts = str(int(datetime(2026, 12, day, 12, 0, tzinfo=UTC).timestamp() * 1e9))
        agent_line = json.dumps(
            {
                "body": LOG_BODY,
                "attributes": {
                    "usage.kind": "unknown_option",
                    "usage.command_path": "pr view",
                    "usage.name": "--custom-opt",
                    "usage.suggestion": "--json",
                    "usage.hinted": False,
                    "usage.caller": "agent",
                    "usage.agent_tool": "codex",
                    "usage.version": __version__,
                },
            }
        )
        person_line = json.dumps(
            {
                "body": LOG_BODY,
                "attributes": {
                    "usage.kind": "unknown_option",
                    "usage.command_path": "pr list",
                    "usage.name": "--person-opt",
                    "usage.suggestion": None,
                    "usage.hinted": False,
                    "usage.caller": "person",
                    "usage.agent_tool": None,
                    "usage.version": __version__,
                },
            }
        )
        values.append([ts, agent_line])
        values.append([ts, person_line])

    def _route(req: httpx2.Request) -> httpx2.Response:
        if req.url.path == "/loki/api/v1/query_range":
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [{"stream": {"service_name": "devops-cli"}, "values": values}],
                    },
                },
            )
        return github_json({"total_count": 0, "incomplete_results": False, "items": []})

    web.serve(_route)

    res = usage_errors_module.run_usage_errors(
        REPO,
        mode="plan",
        loki_url="http://127.0.0.1:3100",
        existing_issues=[],
        now=NOW,
    )

    loki_calls = [req for req in web.sent if req.url.path == "/loki/api/v1/query_range"]
    assert len(loki_calls) == 1
    assert [group.key for group in res.groups] == ["pr view"]


def test_usage_errors_k8s_manifests_and_configmap() -> None:
    """CronWorkflow, WorkflowTemplate, NetworkPolicy, ConfigMaps, and Kustomization match #8887."""
    import yaml

    k8s_dir = REPO_ROOT / "k8s" / "devops"
    for name in (
        "cronworkflow-roadmap-usage-errors.yaml",
        "workflowtemplate-roadmap-usage-errors.yaml",
        "networkpolicy-roadmap-usage-errors.yaml",
    ):
        assert (k8s_dir / name).is_file(), f"Missing {name}"

    kustom = yaml.safe_load((k8s_dir / "kustomization.yaml").read_text("utf-8"))
    for name in (
        "cronworkflow-roadmap-usage-errors.yaml",
        "workflowtemplate-roadmap-usage-errors.yaml",
        "networkpolicy-roadmap-usage-errors.yaml",
    ):
        assert name in kustom["resources"]

    for cm_name in ("configmap.yaml", "configmap-sandbox.yaml"):
        cm = yaml.safe_load((k8s_dir / cm_name).read_text("utf-8"))
        cfg = yaml.safe_load(cm["data"]["devops-cli.yaml"])
        assert cfg["roadmap"]["usage_errors"]["mode"] == "plan"
