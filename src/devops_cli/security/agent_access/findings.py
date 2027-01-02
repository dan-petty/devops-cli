"""The join: the agent files, the merge rules and the workflows of a repository as plain risks."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from devops_cli.security.agent_access.agent_files import AgentFileKind
from devops_cli.security.agent_access.approval import Approval, MergeRules, OwnerLine, owners_of
from devops_cli.security.agent_access.workflow_reach import WorkflowReach


class AgenticRisk(StrEnum):
    """The risks of the OWASP Top 10 for Agentic Applications 2026 that the report uses."""

    GOAL_HIJACK = "ASI01 Agent Goal Hijack"
    PRIVILEGE_ABUSE = "ASI03 Identity and Privilege Abuse"
    SUPPLY_CHAIN = "ASI04 Agentic Supply Chain Vulnerabilities"


class AccessRule(StrEnum):
    """The checks of the report, in the order in which equal severities are listed."""

    UNAPPROVED_CHANGE = "AGT001"
    ANY_APPROVER = "AGT002"
    OUTSIDER_WRITES = "AGT003"
    HIDDEN_TEXT = "AGT004"
    WORKFLOW_SCAN = "AGT005"


RULE_TITLES: Final[Mapping[AccessRule, str]] = {
    AccessRule.UNAPPROVED_CHANGE: "Agent files can change with nobody's approval",
    AccessRule.ANY_APPROVER: "Anyone with write access can approve a change to agent files",
    AccessRule.OUTSIDER_WRITES: "An outsider can start a workflow that can write",
    AccessRule.HIDDEN_TEXT: "An agent file holds text that can steer an agent",
    AccessRule.WORKFLOW_SCAN: "The workflow scan found a weakness",
}

RULE_FIXES: Final[Mapping[AccessRule, str]] = {
    AccessRule.UNAPPROVED_CHANGE: (
        "Name an owner for these files in CODEOWNERS, and turn on the pull request rule that"
        " requires a review from code owners. A repository with one owner needs a second account"
        " to approve."
    ),
    AccessRule.ANY_APPROVER: (
        "Name an owner for these files in CODEOWNERS, and require a review from code owners."
    ),
    AccessRule.OUTSIDER_WRITES: (
        "Give the job a read-only token, or start it only for people with write access."
    ),
    AccessRule.HIDDEN_TEXT: "Read the line in an editor that shows hidden characters, and remove it.",
    AccessRule.WORKFLOW_SCAN: "Follow the remedy of the workflow scan for this rule.",
}

# What an outsider does to cause each event.
_EVENT_ACTS: Final[Mapping[str, str]] = {
    "discussion": "open a discussion",
    "discussion_comment": "comment on a discussion",
    "issue_comment": "comment on an issue",
    "issues": "open an issue",
    "pull_request_target": "open a pull request",
    "workflow_run": "cause a run that this workflow follows",
}

_UNAPPROVED: Final[frozenset[Approval]] = frozenset({Approval.DIRECT_PUSH, Approval.NOBODY})
_EXAMPLES: Final[int] = 3

_NO_PERMISSIONS: Final[str] = (
    "No permissions are set in {paths}, so the default of the repository applies, which the"
    " report does not read."
)
_APP_RIGHTS: Final[str] = "An app token is used in {paths}, and no file shows its rights."
_SHARED_WORKFLOW: Final[str] = (
    "A shared workflow is called in {paths}. The report does not read it, so it does not know"
    " whether an agent runs there."
)


@dataclass(frozen=True)
class AccessFinding:
    """One risk in one repository, as a sentence that a person can act on."""

    repository: str
    rule: AccessRule
    severity: str
    risk: AgenticRisk
    location: str
    message: str

    @property
    def fix(self) -> str:
        """What removes the risk."""
        return RULE_FIXES[self.rule]


@dataclass(frozen=True)
class ScanHit:
    """One finding of a scan that devops-cli already has: the hidden text or the workflow scan."""

    severity: str
    location: str
    title: str


@dataclass(frozen=True)
class RepositoryAccess:
    """What one read of a repository gives. `unread` holds a sentence for each thing that GitHub
    or a tool did not show."""

    name: str
    branch: str
    files: Mapping[str, AgentFileKind] = field(default_factory=dict)
    owners: tuple[OwnerLine, ...] = ()
    rules: MergeRules = field(default_factory=MergeRules)
    workflows: tuple[WorkflowReach, ...] = ()
    hidden_text: tuple[ScanHit, ...] = ()
    workflow_scan: tuple[ScanHit, ...] = ()
    one_owner: bool = False
    unread: tuple[str, ...] = ()

    def files_by_approval(self) -> dict[Approval, list[str]]:
        """The agent files under each kind of approval that a change to them needs."""
        grouped: dict[Approval, list[str]] = {}
        for path in self.files:
            grouped.setdefault(self.rules.approval_of(path, self.owners), []).append(path)
        return grouped


def _named(paths: Sequence[str]) -> str:
    """Some of `paths` by name: all of a short list, else the first ones and a count."""
    shown = ", ".join(paths[:_EXAMPLES])
    more = len(paths) - _EXAMPLES
    return f"{shown} and {more} more" if more > 0 else shown


def _writing_agents(access: RepositoryAccess) -> list[WorkflowReach]:
    return [flow for flow in access.workflows if flow.agent_writes]


def _open_to_outsiders(flow: WorkflowReach) -> bool:
    limited = flow.limits_actor or flow.agent_refuses_outsiders
    return flow.outsider_can_write and not limited


def _unapproved_severity(access: RepositoryAccess, *, direct: bool) -> str:
    """A change that nobody approves is worse when it needs no pull request, and worse again when
    an agent that can write obeys it. It is the worst when an outsider can start that agent."""
    agents = _writing_agents(access)
    if any(_open_to_outsiders(flow) for flow in agents):
        return "CRITICAL"
    return "HIGH" if direct or agents else "MEDIUM"


def _unapproved_changes(access: RepositoryAccess) -> Iterator[AccessFinding]:
    grouped = access.files_by_approval()
    paths = [path for path in access.files if any(path in grouped.get(a, ()) for a in _UNAPPROVED)]
    if not paths:
        return
    direct = Approval.DIRECT_PUSH in grouped
    way = "a direct push" if direct else "a pull request"
    sentences = [f"{way.capitalize()} can change {_named(paths)} with nobody's approval."]
    agents = _writing_agents(access)
    if agents:
        sentences.append(
            f"An agent that can write to the repository runs in {_named([a.path for a in agents])}."
        )
    if access.one_owner:
        sentences.append("One person owns it, and nobody can approve their own pull request.")
    elif any(owners_of(path, access.owners) for path in paths):
        sentences.append("CODEOWNERS names an owner, but no rule requires their review.")
    only_tools = all(access.files[path] is AgentFileKind.TOOLS for path in paths)
    yield AccessFinding(
        repository=access.name,
        rule=AccessRule.UNAPPROVED_CHANGE,
        severity=_unapproved_severity(access, direct=direct),
        risk=AgenticRisk.SUPPLY_CHAIN if only_tools else AgenticRisk.GOAL_HIJACK,
        location=paths[0],
        message=" ".join(sentences),
    )


def _any_approver(access: RepositoryAccess) -> Iterator[AccessFinding]:
    paths = access.files_by_approval().get(Approval.ANYONE)
    if not paths:
        return
    yield AccessFinding(
        repository=access.name,
        rule=AccessRule.ANY_APPROVER,
        severity="LOW",
        risk=AgenticRisk.GOAL_HIJACK,
        location=paths[0],
        message=(
            f"A change to {_named(paths)} needs an approval, but not one from a person who is"
            " responsible for these files."
        ),
    )


def _outsider_severity(flow: WorkflowReach) -> str:
    if flow.limits_actor or flow.agent_refuses_outsiders or flow.accepted:
        return "LOW"
    return "HIGH" if flow.agent_writes else "MEDIUM"


def _outsider_writes(access: RepositoryAccess) -> Iterator[AccessFinding]:
    for flow in access.workflows:
        if not flow.outsider_can_write:
            continue
        acts = " or ".join(_EVENT_ACTS[event] for event in flow.outsider_events)
        runs = "an AI agent" if flow.agent_writes else "a job"
        sentences = [
            f"A person with no rights here can {acts}. That starts {runs} that can write to"
            f" {', '.join(flow.writes or ())}."
        ]
        if flow.limits_actor:
            sentences.append("A condition limits who starts it, so check that condition.")
        if flow.agent_refuses_outsiders:
            sentences.append(
                "The action of the agent refuses people without write access, so keep it current."
            )
        if flow.accepted:
            sentences.append("A comment in the file accepts this trigger.")
        yield AccessFinding(
            repository=access.name,
            rule=AccessRule.OUTSIDER_WRITES,
            severity=_outsider_severity(flow),
            risk=AgenticRisk.PRIVILEGE_ABUSE,
            location=flow.path,
            message=" ".join(sentences),
        )


def _from_hits(
    access: RepositoryAccess, hits: Sequence[ScanHit], rule: AccessRule, risk: AgenticRisk
) -> Iterator[AccessFinding]:
    for hit in hits:
        yield AccessFinding(
            repository=access.name,
            rule=rule,
            severity=hit.severity,
            risk=risk,
            location=hit.location,
            message=hit.title,
        )


def _hidden_text(access: RepositoryAccess) -> Iterator[AccessFinding]:
    return _from_hits(access, access.hidden_text, AccessRule.HIDDEN_TEXT, AgenticRisk.GOAL_HIJACK)


def _workflow_scan(access: RepositoryAccess) -> Iterator[AccessFinding]:
    return _from_hits(
        access, access.workflow_scan, AccessRule.WORKFLOW_SCAN, AgenticRisk.SUPPLY_CHAIN
    )


_CHECKS: Final[tuple[Callable[[RepositoryAccess], Iterator[AccessFinding]], ...]] = (
    _unapproved_changes,
    _any_approver,
    _outsider_writes,
    _hidden_text,
    _workflow_scan,
)


def findings_of(access: RepositoryAccess) -> list[AccessFinding]:
    """Every risk of one repository."""
    return [finding for check in _CHECKS for finding in check(access)]


def unseen_in(access: RepositoryAccess) -> list[str]:
    """What the report cannot say about one repository, one sentence each."""
    unseen = list(access.unread)
    unknown = access.files_by_approval().get(Approval.UNKNOWN)
    if unknown:
        unseen.append(f"Who must approve a change to {_named(unknown)} is unknown.")
    for text, paths in (
        (_NO_PERMISSIONS, [f.path for f in access.workflows if f.writes is None]),
        (_APP_RIGHTS, [f.path for f in access.workflows if f.uses_app_token]),
        (_SHARED_WORKFLOW, [f.path for f in access.workflows if f.calls_shared_workflow]),
    ):
        if paths:
            unseen.append(text.format(paths=_named(paths)))
    return unseen
