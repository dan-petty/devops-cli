"""The rows of an onboarding run, their states, the person steps and the options of a run."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from devops_cli.github.repo_ref import RepoRef


class RowState(StrEnum):
    """How a row ended. No state reads as clean by default: each row names its own."""

    PRESENT = "present"
    PENDING = "pending"
    APPLIED = "applied"
    WAITING = "waiting"
    MISSING = "missing"
    INVALID = "invalid"
    SKIPPED = "skipped"
    NOT_AVAILABLE = "not available"
    PERSON = "person"
    REFUSED = "refused"
    NOT_READABLE = "not readable"
    FAILED = "failed"


# The states that leave the repository off its baseline: the command exits 1 on each of them.
# `_DRIFT_STATES` is the answer of a plan: the repository differs from the baseline.
# `_FAILURE_STATES` is a run that went wrong: a write failed or a read could not finish (#10632).
_DRIFT_STATES: Final[frozenset[RowState]] = frozenset(
    {RowState.PENDING, RowState.MISSING, RowState.INVALID}
)
_FAILURE_STATES: Final[frozenset[RowState]] = frozenset({RowState.FAILED, RowState.NOT_READABLE})
_FAILING_STATES: Final[frozenset[RowState]] = _DRIFT_STATES | _FAILURE_STATES


@dataclass(frozen=True)
class AgentStep:
    """A step that a command allows an agent to do, with its command, limit and review (#8262)."""

    text: str
    document: str
    command: str | None = None
    limit: str = "1 pull request"
    review: str = "a second agent checks the outcome"
    once_only: bool = False

    def summary(self) -> str:
        """Format the action, optional command, limit and review as one line without merge text."""
        parts = [self.text.rstrip(".")]
        if self.command:
            parts.append(f"command: `{self.command}`")
        parts.append(f"limit: {self.limit}")
        parts.append(f"review: {self.review}")
        return "; ".join(parts) + "."


@dataclass(frozen=True)
class PersonStep:
    """A step that GitHub, or a project rule, allows only a person to do, and the document that
    says so."""

    text: str
    document: str
    once_only: bool = False


# The documents of the person steps (design of #6773, "What stays with a person").
DOC_RULESETS: Final[str] = "https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset"
DOC_SECRETS: Final[str] = "https://docs.github.com/en/rest/actions/secrets"
DOC_ENVIRONMENTS: Final[str] = (
    "https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/"
    "manage-environments"
)
DOC_INSTALL_APP: Final[str] = (
    "https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party"
)
DOC_SCOPES: Final[str] = (
    "https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps"
)
DOC_WEBHOOKS: Final[str] = "https://docs.github.com/en/rest/repos/webhooks"
DOC_MERGE: Final[str] = (
    "https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/"
    "incorporating-changes-from-a-pull-request/automatically-merging-a-pull-request"
)
DOC_SERVICES_ENTRY: Final[str] = (
    "https://github.com/dan-petty/infra/blob/main/docs/service-repos.md"
)
DOC_DEPLOY: Final[str] = "docs/CLUSTER.md"
DOC_AGENT_STEPS: Final[str] = "SECURITY.md#agent-steps"
DOC_COPIER: Final[str] = "https://copier.readthedocs.io/en/stable/#installation"


@dataclass(frozen=True)
class Row:
    """One step of the run: its number, its name, its state, what it changed or would change,
    why, and the agent or person steps that stay. A row that `informs_only` never changes the exit
    code."""

    number: int
    name: str
    state: RowState
    changes: tuple[str, ...] = ()
    reason: str | None = None
    steps: tuple[PersonStep, ...] = ()
    agent_steps: tuple[AgentStep, ...] = ()
    informs_only: bool = False

    @property
    def failing(self) -> bool:
        """Whether the row leaves the repository off its baseline."""
        return not self.informs_only and self.state in _FAILING_STATES

    @property
    def drifting(self) -> bool:
        """Whether the row differs from the baseline, with no failure."""
        return not self.informs_only and self.state in _DRIFT_STATES

    @property
    def failed(self) -> bool:
        """Whether the row failed to write or could not be read."""
        return not self.informs_only and self.state in _FAILURE_STATES


@dataclass(frozen=True)
class OnboardOptions:
    """What a person asked for: the repository, the mode and the answers of the flags.

    `scopes`, `release_flow`, `release_type` and `template_ref` are answers: they apply only
    before `.copier-answers.yml` exists. `workdir` is the checkout that row 13 checks for a clean
    `origin/main` of devops-cli, and the folder that it finds the environment tree from.
    """

    repo: RepoRef
    confirm: bool
    workdir: Path
    scopes: tuple[str, ...] = ()
    release_flow: bool | None = None
    release_type: str | None = None
    template_ref: str | None = None
    release_key_file: Path | None = None
    rotate_release_key: bool = False
    deploy: bool = True
    service: bool = False
    only: frozenset[int] | None = None
    wait_for_checks: bool = True
    k8s_dir: Path | None = None


@dataclass(frozen=True)
class AnswerEntry:
    """One Copier template answer and where its value came from (`option`, `repository`, or `default`)."""

    name: str
    value: str
    source: str


@dataclass(frozen=True)
class OnboardReport:
    """The rows of one run, in number order, the template ref that the baseline came from, and the
    labels that differ and stay."""

    repo: str
    template_ref: str | None
    rows: tuple[Row, ...]
    kept: tuple[str, ...] = ()
    confirm: bool = False
    answers: tuple[AnswerEntry, ...] = ()

    @property
    def drifting(self) -> bool:
        """Whether a row differs from the baseline. In a plan, a template pull request that waits
        for its merge also counts: the repository is not onboarded yet."""
        return any(
            row.drifting or (not self.confirm and row.state is RowState.WAITING)
            for row in self.rows
        )

    @property
    def failed(self) -> bool:
        """Whether a row failed to write or could not be read: a failure, not drift (#10632)."""
        return any(row.failed for row in self.rows)

    @property
    def failing(self) -> bool:
        """Whether a row leaves the repository off its baseline, by drift or by failure."""
        return self.drifting or self.failed

    @property
    def agent_steps(self) -> tuple[AgentStep, ...]:
        """Each agent step of the rows, once, in row order."""
        seen: dict[tuple[str, str | None], AgentStep] = {}
        for row in self.rows:
            for step in row.agent_steps:
                seen.setdefault((step.text, step.command), step)
        return tuple(seen.values())

    @property
    def person_steps(self) -> tuple[PersonStep, ...]:
        """Each person step of the rows, once, in row order."""
        seen: dict[str, PersonStep] = {}
        for row in self.rows:
            for step in row.steps:
                seen.setdefault(step.text, step)
        return tuple(seen.values())


@dataclass
class RowContext:
    """What the rows of one run share: the read of the repository, the plan limit (D2), the
    baseline, and what an earlier row found for a later one."""

    options: OnboardOptions
    repo_payload: dict[str, Any] | None = None
    plan_limited: bool = False
    rulesets: list[dict[str, Any]] | None = None
    template_pull: int | None = None
    template_head: str | None = None
    # Row 9 found no file that the default branch needs from the template pull request.
    template_adds_nothing: bool = False
    checks_passed: bool = False
    stopped: str | None = None

    @property
    def repo(self) -> str:
        """The repository as `owner/name`."""
        return self.options.repo.display

    @property
    def default_branch(self) -> str:
        """The default branch that GitHub names, or `main` when the repository does not exist."""
        payload = self.repo_payload or {}
        return str(payload.get("default_branch") or "main")

    @property
    def private(self) -> bool:
        """Whether the repository is private."""
        payload = self.repo_payload or {}
        return bool(payload.get("private"))


__all__ = [
    "AgentStep",
    "OnboardOptions",
    "OnboardReport",
    "PersonStep",
    "Row",
    "RowContext",
    "RowState",
]
