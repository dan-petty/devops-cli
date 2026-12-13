"""The dry run and the access gate of a phase of `infra-plan` and `infra-apply` (#9286).

A dry run of a phase lists the requests of that phase and sends none: no clone, no fetch, no SSH
and no GitHub call. The access gate gives the answer of the one-run form for each phase: a
repository below the level of the step gets exit 0 and no work in any phase.
"""

from __future__ import annotations

import logging
from pathlib import Path

from devops_cli.config.commands import BIN_GIT
from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
from devops_cli.config.settings import Settings, load_settings
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.github.repo_ref import RepoRef
from devops_cli.infra.access import _ORDER, AgentAccess
from devops_cli.infra.repo_tree import CLONE_ARGS, FETCH_ARGS
from devops_cli.lang import MESSAGES
from devops_cli.output import print_info
from devops_cli.roadmap.phases.names import StagePhase

logger = logging.getLogger(__name__)

_CLONE_DIRNAME = "infra"
_WORK_PLACEHOLDER = "<work folder>"


def phase_access_allows(repo: str, step: str, *, settings: Settings | None = None) -> bool:
    """True when the agent access level of `repo` lets the step run: `plan` for `infra-plan`, and
    `safe` for `infra-apply`. Below it, print the refusal and return False, so the phase does
    nothing and the Job exits 0, as the one-run form does."""
    active = settings or load_settings()
    entry = active.infra.entry(RepoRef(repo))
    access = entry.agent_access if entry is not None else AgentAccess.NONE
    needed, text = (
        (AgentAccess.PLAN, MESSAGES.infra.infra_plan_refused)
        if step == "infra-plan"
        else (AgentAccess.SAFE, MESSAGES.infra.infra_apply_refused)
    )
    if _ORDER.index(access) >= _ORDER.index(needed):
        return True
    message = text.format(repo=repo)
    logger.info(message)
    print_info(message)
    return False


def dry_run_phase_requests(
    repo: str, pull: int, phase: StagePhase, *, work: Path | None = None
) -> tuple[PlannedRequest, ...]:
    """The requests of one phase of an infra step, with no request sent."""
    clone = (work if work is not None else Path(_WORK_PLACEHOLDER)) / "work" / _CLONE_DIRNAME
    if phase is StagePhase.PREPARE:
        return (
            PlannedRequest(
                method="EXEC",
                target=f"the clone of {repo} into {clone}",
                argv=(BIN_GIT, *CLONE_ARGS, CONST_GITHUB_CLONE_URL.format(repo=repo), str(clone)),
            ),
            PlannedRequest(
                method="EXEC",
                target=f"the fetch of origin into {clone}",
                argv=(BIN_GIT, "-C", str(clone), *FETCH_ARGS),
            ),
        )
    if phase is StagePhase.AGENT:
        return (
            PlannedRequest(
                method="EXEC",
                target=f"the playbook run on the hosts of {clone} over SSH, with no GitHub request",
            ),
        )
    read = f"HTTP {MESSAGES.roadmap.intake_request_read}"
    write = f"HTTP {MESSAGES.roadmap.intake_request_write}"
    path = f"/repos/{repo}/issues/{pull}/comments"
    return (
        PlannedRequest(method=read, target="the comments of the pull request", argv=("GET", path)),
        PlannedRequest(
            method=write,
            target="the marked comment of the step",
            argv=("POST", path),
            condition="when the pull request has no marked comment; else a PATCH of that comment",
        ),
    )


__all__ = ["dry_run_phase_requests", "phase_access_allows"]
