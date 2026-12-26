"""`devops roadmap step infra-apply`: plan and apply a merged infra pull request (#5130).

A runner Job runs the step on the three phases of the template (#9286): `prepare` clones the infra
repository and checks that `origin` holds the commit, `agent` plans and applies on the clone with no
GitHub credential, and `publish` posts the comment, manages the failure issue and writes the
`infra_apply` result line. A phase runs only with `--work`. With no `--phase`, one process runs the
plan and the apply on the configured checkout, as it did before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.request_scope import request_scope
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error
from devops_cli.roadmap.phases.names import StagePhase


@dry_run_class("request-plan")
def infra_apply_cmd(
    repo: Annotated[str, typer.Option("--repo", "-R", help=HELP.roadmap.repo)],
    pull: Annotated[
        int, typer.Option("--pull", "-p", min=1, help=HELP.roadmap.step_infra_apply_pull)
    ],
    commit: Annotated[str, typer.Option("--commit", help=HELP.roadmap.step_infra_apply_commit)],
    playbook: Annotated[
        str, typer.Option("--playbook", help=HELP.roadmap.step_infra_apply_playbook)
    ] = "site.yaml",
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.step_infra_apply_phase)
    ] = None,
    work: Annotated[
        Path | None, typer.Option("--work", help=HELP.roadmap.step_infra_apply_work)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_infra_apply_dry_run)
    ] = False,
) -> None:
    """Apply a merged infra pull request in a step job (#5130)."""
    from devops_cli.roadmap.steps.infra_apply import run_infra_apply

    if phase is None:
        with request_scope(repo=repo, row="infra_apply"):
            code = run_infra_apply(
                repo, pull, commit, playbook=playbook, dry_run=dry_run or is_dry_run()
            )
        if code != 0:
            raise typer.Exit(code)
        return

    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import render_dry_run
        from devops_cli.roadmap.steps.infra_phase_dry_run import dry_run_phase_requests

        render_dry_run("infra-apply", repo, dry_run_phase_requests(repo, pull, phase, work=work))
        return

    from devops_cli.roadmap.job_result import job_lines_to_stderr

    try:
        with job_lines_to_stderr(), request_scope(repo=repo, row="infra_apply"):
            code = _run_phase(repo, pull, commit, playbook, phase, work)
    except DevOpsCLIError as exc:
        print_error(f"Could not apply the infra repo: {exc}", safe=True)
        raise typer.Exit(1) from exc
    if code != 0:
        raise typer.Exit(code)


def _run_phase(
    repo: str, pull: int, commit: str, playbook: str, phase: StagePhase, work: Path | None
) -> int:
    """The phase of the step that `--phase` names, on the run folder `--work`."""
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps import infra_apply

    if work is None:
        print_error(MESSAGES.roadmap.infra_apply_phase_needs_work)
        raise typer.Exit(1)
    from devops_cli.roadmap.steps.infra_phase_dry_run import phase_access_allows

    # Below the access level, no phase does work and the Job exits 0, as the one-run form does.
    if not phase_access_allows(repo, "infra-apply"):
        return 0
    folders = RunFolders(work)
    if phase is StagePhase.PREPARE:
        infra_apply.prepare_infra_apply(repo, commit, folders)
        return 0
    if phase is StagePhase.AGENT:
        from devops_cli.core import process_hardening
        from devops_cli.roadmap.phases.guard import require_agent_runner

        # The plan and the apply run the playbooks of the clone as the user of the Job, so the
        # process is unreadable to its children before anything else, and the phase starts only
        # with no GitHub credential (#2667, #9286).
        process_hardening.deny_environment_reads()
        require_agent_runner()
        infra_apply.collect_infra_apply(repo, pull, folders, playbook=playbook)
        return 0
    return infra_apply.publish_infra_apply(repo, pull, commit, folders)


__all__ = ["infra_apply_cmd"]
