"""What a GitHub Actions workflow lets an outsider start, and what its token can change."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

import yaml

# The events that a person with no rights in the repository can cause, and that run with the
# token of the repository. A `pull_request` from a fork gets a read-only token.
_OUTSIDER_EVENTS: Final[frozenset[str]] = frozenset(
    {
        "discussion",
        "discussion_comment",
        "issue_comment",
        "issues",
        "pull_request_target",
        "workflow_run",
    }
)

# The token scopes that change what a repository holds, runs or publishes.
_STRONG_SCOPES: Final[frozenset[str]] = frozenset(
    {"actions", "contents", "deployments", "packages", "pages", "pull-requests"}
)

# The actions that run a coding agent, by the start of `uses`.
_AGENT_ACTIONS: Final[tuple[str, ...]] = (
    "actions/ai-inference",
    "anthropics/claude-code-action",
    "anthropics/claude-code-base-action",
    "google-gemini/gemini-cli-action",
    "google-github-actions/run-gemini-cli",
    "openai/codex-action",
)
# The agent actions that start only for people with write access, and the input that changes it.
_ACTOR_CHECKS: Final[dict[str, str]] = {
    "anthropics/claude-code-action": "allowed_non_write_users",
    "openai/codex-action": "allow-users",
}
_EVERYONE: Final[str] = "*"
_AGENT_COMMAND_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:claude\s[^\n|;&]*(?:-p|--print)\b|codex\s+exec\b|gemini\s[^\n|;&]*(?:-p|--prompt)\b"
    r"|copilot\s[^\n|;&]*(?:-p|--prompt)\b|opencode\s+run\b|cursor-agent\b|aider\s+--)"
)
_APP_ACTION: Final[str] = "actions/create-github-app-token"

# A condition on one of these limits who starts a job.
_ACTOR_CONDITION_RE: Final[re.Pattern[str]] = re.compile(
    r"author_association|github\.actor|github\.triggering_actor|sender\.login|user\.login"
    r"|head_repository|head\.repo"
)
_ACCEPTED_TRIGGER_RE: Final[re.Pattern[str]] = re.compile(
    r"#\s*zizmor:\s*ignore\[[^\]]*dangerous-triggers[^\]]*\]"
)


@dataclass(frozen=True)
class WorkflowReach:
    """One workflow as the report reads it. `writes` is None when the file gives no permissions,
    so that the default of the repository applies, which the file does not show."""

    path: str
    outsider_events: tuple[str, ...] = ()
    writes: tuple[str, ...] | None = ()
    runs_agent: bool = False
    agent_writes: bool = False
    agent_checks_actor: bool = False
    limits_actor: bool = False
    accepted: bool = False
    uses_app_token: bool = False
    calls_shared_workflow: bool = False

    @property
    def outsider_can_write(self) -> bool:
        """Whether an outsider can start a job whose token can change the repository."""
        return bool(self.outsider_events and self.writes)

    @property
    def agent_refuses_outsiders(self) -> bool:
        """Whether an agent that can write runs here, and its action starts only for people with
        write access."""
        return self.agent_writes and self.agent_checks_actor


@dataclass(frozen=True)
class _Job:
    writes: tuple[str, ...] | None
    runs_agent: bool
    agent_checks_actor: bool
    limits_actor: bool
    uses_app_token: bool
    calls_shared_workflow: bool


def _events(document: Mapping[Any, Any]) -> tuple[str, ...]:
    """The names of the events of a workflow. YAML 1.1 reads the key `on` as true."""
    raw = document.get("on", document.get(True))
    if isinstance(raw, str):
        return (raw,)
    return tuple(str(name) for name in raw) if isinstance(raw, (list, Mapping)) else ()


def _writes(permissions: Any) -> tuple[str, ...]:
    if isinstance(permissions, str):
        return tuple(sorted(_STRONG_SCOPES)) if permissions == "write-all" else ()
    if not isinstance(permissions, Mapping):
        return ()
    return tuple(
        sorted(
            str(s) for s, level in permissions.items() if level == "write" and s in _STRONG_SCOPES
        )
    )


def _uses(step: Mapping[str, Any]) -> str:
    return str(step.get("uses") or "").partition("@")[0]


def _step_runs_agent(step: Mapping[str, Any]) -> bool:
    return _uses(step) in _AGENT_ACTIONS or bool(
        _AGENT_COMMAND_RE.search(str(step.get("run") or ""))
    )


def _checks_actor(step: Mapping[str, Any]) -> bool:
    """Whether the action of an agent step refuses a person without write access by itself."""
    name = _ACTOR_CHECKS.get(_uses(step))
    inputs = step.get("with")
    opened = str(inputs.get(name) or "") if isinstance(inputs, Mapping) else ""
    return name is not None and _EVERYONE not in opened


def _read_job(job: Mapping[str, Any], workflow: Mapping[Any, Any]) -> _Job:
    steps = [step for step in job.get("steps") or () if isinstance(step, Mapping)]
    agents = [step for step in steps if _step_runs_agent(step)]
    declared = [holder["permissions"] for holder in (job, workflow) if "permissions" in holder]
    return _Job(
        writes=_writes(declared[0]) if declared else None,
        runs_agent=bool(agents),
        agent_checks_actor=all(_checks_actor(step) for step in agents),
        limits_actor=bool(_ACTOR_CONDITION_RE.search(str(job.get("if") or ""))),
        uses_app_token=any(_uses(step) == _APP_ACTION for step in steps),
        calls_shared_workflow="uses" in job,
    )


def _joined_writes(jobs: list[_Job]) -> tuple[str, ...] | None:
    """The write scopes of all jobs, or None when a job has none and another shows none."""
    known = sorted({scope for job in jobs for scope in job.writes or ()})
    if not known and any(job.writes is None for job in jobs):
        return None
    return tuple(known)


def read_workflow(path: str, text: str) -> WorkflowReach | None:
    """The reach of the workflow at `path`, or None when its text is no workflow."""
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError:
        return None
    if not isinstance(document, Mapping) or not isinstance(document.get("jobs"), Mapping):
        return None
    jobs = [
        _read_job(job, document) for job in document["jobs"].values() if isinstance(job, Mapping)
    ]
    writers = [job for job in jobs if job.writes]
    return WorkflowReach(
        path=path,
        outsider_events=tuple(sorted(_OUTSIDER_EVENTS.intersection(_events(document)))),
        writes=_joined_writes(jobs),
        runs_agent=any(job.runs_agent for job in jobs),
        agent_writes=any(job.runs_agent for job in writers),
        agent_checks_actor=all(job.agent_checks_actor for job in writers if job.runs_agent),
        limits_actor=bool(writers) and all(job.limits_actor for job in writers),
        accepted=bool(_ACCEPTED_TRIGGER_RE.search(text)),
        uses_app_token=any(job.uses_app_token for job in jobs),
        calls_shared_workflow=any(job.calls_shared_workflow for job in jobs),
    )
