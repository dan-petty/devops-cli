"""`devops roadmap step infra-plan`: plan an open infra pull request and post or update its marked comment (#5129).

A runner Job runs the step on the three phases of the template (#9286): `prepare` clones the infra
repository, `agent` runs the plan on the clone with no GitHub credential, and `publish` posts the
marked comment. A phase runs only with `--work`. With no `--phase`, one process runs the plan on the
configured checkout, as it did before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error
from devops_cli.roadmap.phases.names import StagePhase


@dry_run_class("request-plan")
def infra_plan_cmd(
    repo: Annotated[str, typer.Option("--repo", "-R", help=HELP.roadmap.repo)],
    pull: Annotated[
        int, typer.Option("--pull", "-p", min=1, help=HELP.roadmap.step_infra_plan_pull)
    ],
    head: Annotated[str, typer.Option("--head", help=HELP.roadmap.step_infra_plan_head)],
    playbook: Annotated[
        str, typer.Option("--playbook", help=HELP.infra.plan_playbook)
    ] = "site.yaml",
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.step_infra_plan_phase)
    ] = None,
    work: Annotated[
        Path | None, typer.Option("--work", help=HELP.roadmap.step_infra_plan_work)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_review_dry_run)
    ] = False,
) -> None:
    """Plan an open infra pull request and post or update its marked comment (#5129)."""
    from devops_cli.roadmap.steps.infra_plan import run_infra_plan

    if phase is None:
        code = run_infra_plan(repo, pull, head, playbook=playbook, dry_run=dry_run or is_dry_run())
        if code != 0:
            raise typer.Exit(code)
        return

    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import render_dry_run
        from devops_cli.roadmap.steps.infra_phase_dry_run import dry_run_phase_requests

        render_dry_run("infra-plan", repo, dry_run_phase_requests(repo, pull, phase, work=work))
        return

    try:
        code = _run_phase(repo, pull, head, playbook, phase, work)
    except DevOpsCLIError as exc:
        print_error(f"Could not plan the infra repo: {exc}", safe=True)
        raise typer.Exit(1) from exc
    if code != 0:
        raise typer.Exit(code)


def _run_phase(
    repo: str, pull: int, head: str, playbook: str, phase: StagePhase, work: Path | None
) -> int:
    """The phase of the step that `--phase` names, on the run folder `--work`."""
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps import infra_plan

    if work is None:
        print_error(MESSAGES.roadmap.infra_plan_phase_needs_work)
        raise typer.Exit(1)
    from devops_cli.roadmap.steps.infra_phase_dry_run import phase_access_allows

    # Below the access level, no phase does work and the Job exits 0, as the one-run form does.
    if not phase_access_allows(repo, "infra-plan"):
        return 0
    folders = RunFolders(work)
    if phase is StagePhase.PREPARE:
        infra_plan.prepare_infra_plan(repo, head, folders)
        return 0
    if phase is StagePhase.AGENT:
        from devops_cli.core import process_hardening
        from devops_cli.roadmap.phases.guard import require_agent_runner

        # The plan runs the playbooks of the clone as the user of the Job, so the process is
        # unreadable to its children before anything else, and the phase starts only with no
        # GitHub credential (#2667, #9286).
        process_hardening.deny_environment_reads()
        require_agent_runner()
        infra_plan.collect_infra_plan(repo, folders, playbook=playbook)
        return 0
    return infra_plan.publish_infra_plan(repo, pull, head, folders)


__all__ = ["infra_plan_cmd"]
