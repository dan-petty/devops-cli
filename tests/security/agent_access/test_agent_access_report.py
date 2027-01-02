"""The agent access report over the sample repositories."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.security.agent_access.agent_files import AgentFileKind, agent_files
from devops_cli.security.agent_access.findings import AccessFinding, AccessRule, ScanHit
from devops_cli.security.agent_access.reader import RepositoryReader, read_all
from devops_cli.security.agent_access.report import AgentAccessReport, to_markdown
from tests.security.agent_access.sample_repositories import (
    AGENT_ON_COMMENTS,
    LABEL_ON_OUTSIDE_PULL_REQUEST,
    SampleGitHub,
    SampleRepository,
    pull_request_rule,
    safe_repository,
)

HIDDEN_MARK = "\u200b"


def _scan_text(text: str, path: str) -> Sequence[ScanHit]:
    return [ScanHit("HIGH", f"{path}:1", "hidden")] if HIDDEN_MARK in text else []


def _no_hits(_folder: Path) -> Sequence[ScanHit]:
    return []


def _report(github: SampleGitHub, *names: str) -> AgentAccessReport:
    reader = RepositoryReader(github, scan_text=_scan_text, scan_workflows=_no_hits)
    return AgentAccessReport(*read_all(reader, names or tuple(github.samples)))


def _only(sample: SampleRepository) -> AccessFinding:
    (finding,) = _report(SampleGitHub(sample=sample)).findings
    return finding


def _not_seen(sample: SampleRepository) -> str:
    report = _report(SampleGitHub(sample=sample))
    return " ".join(report.as_dict()["repositories"][0]["not_seen"])


def test_the_safe_repository_comes_back_clean() -> None:
    report = _report(SampleGitHub(safe=safe_repository()))

    assert report.findings == []
    assert _not_seen(safe_repository()) == ""
    assert "No risk found in 1 repository" in to_markdown(report)


def test_agent_files_that_a_push_can_change_are_a_high_risk() -> None:
    finding = _only(replace(safe_repository(), rules=[]))

    assert (finding.rule, finding.severity) == (AccessRule.UNAPPROVED_CHANGE, "HIGH")
    assert finding.message.startswith("A direct push can change .mcp.json, AGENTS.md, CLAUDE.md")
    assert "no rule requires their review" in finding.message


def test_agent_files_that_need_no_approval_are_a_medium_risk() -> None:
    finding = _only(replace(safe_repository(), rules=[pull_request_rule()]))

    assert (finding.rule, finding.severity) == (AccessRule.UNAPPROVED_CHANGE, "MEDIUM")


def test_an_agent_that_an_outsider_starts_makes_it_critical() -> None:
    sample = replace(safe_repository(), rules=[pull_request_rule()])
    sample.files[".github/workflows/agent.yml"] = AGENT_ON_COMMENTS
    worst, second = _report(SampleGitHub(sample=sample)).findings

    assert (worst.rule, worst.severity) == (AccessRule.UNAPPROVED_CHANGE, "CRITICAL")
    assert ".github/workflows/agent.yml" in worst.message
    assert (second.rule, second.severity) == (AccessRule.OUTSIDER_WRITES, "HIGH")
    assert "comment on an issue" in second.message


def test_an_agent_whose_action_refuses_outsiders_is_not_critical() -> None:
    sample = replace(safe_repository(), rules=[pull_request_rule()])
    sample.files[".github/workflows/agent.yml"] = AGENT_ON_COMMENTS.replace('"*"', '""')
    worst, second = _report(SampleGitHub(sample=sample)).findings

    assert (worst.rule, worst.severity) == (AccessRule.UNAPPROVED_CHANGE, "HIGH")
    assert (second.rule, second.severity) == (AccessRule.OUTSIDER_WRITES, "LOW")
    assert "refuses people without write access" in second.message


def test_an_agent_that_only_members_start_makes_it_high() -> None:
    sample = replace(safe_repository(), rules=[pull_request_rule()])
    sample.files[".github/workflows/agent.yml"] = AGENT_ON_COMMENTS.replace(
        "issue_comment:\n    types: [created]", "workflow_dispatch:"
    )
    finding = _only(sample)

    assert (finding.rule, finding.severity) == (AccessRule.UNAPPROVED_CHANGE, "HIGH")


def test_an_approval_of_anyone_is_a_low_risk() -> None:
    finding = _only(replace(safe_repository(), rules=[pull_request_rule(1)]))

    assert (finding.rule, finding.severity) == (AccessRule.ANY_APPROVER, "LOW")


@pytest.mark.parametrize(
    ("trigger", "severity"),
    [
        ("on: pull_request_target", "MEDIUM"),
        ("on: pull_request_target # zizmor: ignore[dangerous-triggers] reads no code", "LOW"),
    ],
)
def test_a_workflow_that_writes_for_an_outsider_is_a_risk(trigger: str, severity: str) -> None:
    sample = safe_repository()
    sample.files[".github/workflows/label.yml"] = LABEL_ON_OUTSIDE_PULL_REQUEST.replace(
        "on: pull_request_target", trigger
    )
    finding = _only(sample)

    assert (finding.rule, finding.severity) == (AccessRule.OUTSIDER_WRITES, severity)
    assert finding.location == ".github/workflows/label.yml"


def test_hidden_text_in_an_agent_file_is_reported() -> None:
    sample = safe_repository()
    sample.files["AGENTS.md"] += HIDDEN_MARK
    sample.files["README.md"] = HIDDEN_MARK
    finding = _only(sample)

    assert (finding.rule, finding.location) == (AccessRule.HIDDEN_TEXT, "AGENTS.md:1")


def test_the_workflow_scan_reads_a_copy_and_names_the_path_in_the_repository() -> None:
    def scan(folder: Path) -> Sequence[ScanHit]:
        copies = [p for p in folder.rglob("*") if p.is_file()]
        assert [str(p.relative_to(folder)) for p in copies] == [".github/workflows/ci.yml"]
        return [ScanHit("HIGH", f"{copies[0]}:3", "[unpinned-uses] unpinned action")]

    github = SampleGitHub(safe=safe_repository())
    reader = RepositoryReader(github, scan_text=_scan_text, scan_workflows=scan)
    (finding,) = AgentAccessReport(*read_all(reader, ["example/safe"])).findings

    assert finding.rule is AccessRule.WORKFLOW_SCAN
    assert finding.location == ".github/workflows/ci.yml:3"


def test_a_workflow_scan_that_fails_is_never_read_as_clean() -> None:
    def scan(_folder: Path) -> Sequence[ScanHit]:
        raise ToolExecutionError("zizmor is missing", tool_name="zizmor")

    github = SampleGitHub(safe=safe_repository())
    reader = RepositoryReader(github, scan_text=_scan_text, scan_workflows=scan)
    ((access,), _) = read_all(reader, ["example/safe"])

    assert access.unread == ("The workflow scan did not run: zizmor is missing",)


def test_one_owner_is_told_why_nobody_can_approve() -> None:
    sample = replace(safe_repository(), rules=[pull_request_rule()], owner_type="User")
    sample.files[".github/CODEOWNERS"] = "* @Example\n"

    assert "One person owns it" in _only(sample).message

    sample.files[".github/CODEOWNERS"] = "* @Example @second\n"
    assert "One person owns it" not in _only(sample).message


@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"classic": True, "rules": []}, "only an administrator can read"),
        ({"classic": True, "rules": []}, "Who must approve a change to .mcp.json"),
        ({"bypass": None}, "does not show who can skip the merge rules"),
        ({"bypass": [{"actor_type": "Team"}]}, "1 bypass entries can skip a merge rule"),
        ({"truncated": True}, "GitHub cut the list of files"),
    ],
)
def test_what_github_hides_is_said_and_gives_no_finding(
    change: dict[str, object], text: str
) -> None:
    sample = replace(safe_repository(), **change)  # type: ignore[arg-type]

    assert text in _not_seen(sample)
    assert _report(SampleGitHub(sample=sample)).findings == []


def test_classic_protection_that_github_shows_is_used() -> None:
    settings = {"required_pull_request_reviews": {"require_code_owner_reviews": True}}
    sample = replace(safe_repository(), rules=[], classic=True, protection=settings)

    assert _report(SampleGitHub(sample=sample)).findings == []


def test_several_repositories_give_one_report_with_the_worst_risk_first() -> None:
    github = SampleGitHub(
        low=replace(safe_repository(), rules=[pull_request_rule(1)]),
        safe=safe_repository(),
        high=replace(safe_repository(), rules=[]),
    )
    report = _report(github, "example/low", "example/safe", "example/gone", "example/high")
    text = to_markdown(report)

    assert [f.repository for f in report.findings] == ["example/high", "example/low"]
    assert text.index("1. HIGH") < text.index("example/high") < text.index("2. LOW")
    assert "**example/gone** was not read: GitHub shows no such repository" in text
    assert report.reaches("HIGH")
    assert not report.reaches("CRITICAL")


def test_a_repository_with_no_agent_files_gives_no_approval_risk() -> None:
    assert _report(SampleGitHub(plain=SampleRepository(files={"README.md": "x"}))).findings == []


def test_agent_files_are_known_by_name_and_folder() -> None:
    found = agent_files(
        [
            "docs/guide/AGENTS.md",
            ".claude/settings.json",
            ".claude/skills/.target",
            ".claude/skills/a/run.sh",
            ".cursor/mcp.json",
            "src/agents.py",
            "README.md",
        ]
    )

    assert found == {
        ".claude/settings.json": AgentFileKind.SETTINGS,
        ".cursor/mcp.json": AgentFileKind.TOOLS,
        ".claude/skills/a/run.sh": AgentFileKind.INSTRUCTIONS,
        "docs/guide/AGENTS.md": AgentFileKind.INSTRUCTIONS,
    }
