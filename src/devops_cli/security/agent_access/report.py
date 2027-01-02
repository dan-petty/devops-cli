"""One report over several repositories, worst risk first."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from itertools import groupby
from typing import Any, Final

from devops_cli.config.constants import CONST_SEVERITY_ORDER
from devops_cli.security.agent_access.findings import (
    RULE_FIXES,
    RULE_TITLES,
    AccessFinding,
    RepositoryAccess,
    findings_of,
    unseen_in,
)

_LIMITS: Final[str] = (
    "The report reads how each repository is set up. It does not show how people use their agents,"
    " the settings of an agent on a person's computer, or a rule that only an administrator sees."
)


def _rank(finding: AccessFinding) -> tuple[int, str, str, str]:
    return (
        CONST_SEVERITY_ORDER.index(finding.severity),
        finding.rule.value,
        finding.repository,
        finding.location,
    )


@dataclass(frozen=True)
class AgentAccessReport:
    """The repositories that the report read, and the reason for each one that it could not read."""

    repositories: tuple[RepositoryAccess, ...]
    failed: tuple[tuple[str, str], ...] = ()

    @property
    def findings(self) -> list[AccessFinding]:
        """Every risk of every repository, worst first."""
        found = [f for repository in self.repositories for f in findings_of(repository)]
        return sorted(found, key=_rank)

    def reaches(self, severity: str) -> bool:
        """Whether a finding is at or above `severity`."""
        limit = CONST_SEVERITY_ORDER.index(severity)
        return any(CONST_SEVERITY_ORDER.index(f.severity) <= limit for f in self.findings)

    def as_dict(self) -> dict[str, Any]:
        """The report as data that JSON can hold."""
        return {
            "repositories": [
                {
                    "name": repository.name,
                    "branch": repository.branch,
                    "agent_files": {path: str(kind) for path, kind in repository.files.items()},
                    "approval": {
                        str(approval): paths
                        for approval, paths in repository.files_by_approval().items()
                    },
                    "not_seen": unseen_in(repository),
                }
                for repository in self.repositories
            ],
            "findings": [{**asdict(f), "fix": f.fix} for f in self.findings],
            "not_read": [{"name": name, "reason": reason} for name, reason in self.failed],
        }


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def headline(report: AgentAccessReport) -> str:
    """The result in one sentence."""
    read = _count(len(report.repositories), "repository", "repositories")
    with_files = sum(1 for repository in report.repositories if repository.files)
    findings = report.findings
    if not findings:
        return f"No risk found in {read}, of which {with_files} hold files that AI agents obey."
    risks = _count(len(findings), "risk", "risks")
    return (
        f"{risks} in {read}, of which {with_files} hold files that AI agents obey."
        f" The worst is {findings[0].severity}: {RULE_TITLES[findings[0].rule].lower()}."
    )


def _risk_sections(findings: Sequence[AccessFinding]) -> list[str]:
    lines: list[str] = []
    groups = groupby(findings, key=lambda f: (f.severity, f.rule, f.risk))
    for number, ((severity, rule, risk), group) in enumerate(groups, start=1):
        lines += [f"## {number}. {severity}: {RULE_TITLES[rule]}", "", f"OWASP: {risk}", ""]
        lines += [f"- **{f.repository}** (`{f.location}`): {f.message}" for f in group]
        lines += ["", f"**Fix:** {RULE_FIXES[rule]}", ""]
    return lines


def _unseen_section(report: AgentAccessReport) -> list[str]:
    lines = ["## What the report could not see", "", _LIMITS, ""]
    lines += [f"- **{name}** was not read: {reason}" for name, reason in report.failed]
    for repository in report.repositories:
        lines += [f"- **{repository.name}**: {text}" for text in unseen_in(repository)]
    return lines


def to_markdown(report: AgentAccessReport) -> str:
    """The report as a document that a person reads from top to bottom."""
    lines = ["# Agent access report", "", headline(report), ""]
    lines += _risk_sections(report.findings)
    lines += _unseen_section(report)
    return "\n".join(lines).rstrip() + "\n"
