"""`devops roadmap step infra-plan`: plan an open infra pull request and post or update its marked comment (#5129).

A runner Job runs the step on the three phases of the template (#9286): `prepare` clones the infra
repository, `agent` runs the plan on the clone with no GitHub credential, and `publish` posts the
marked comment. A phase runs only with `--work`. With no `--phase`, one process runs the plan on the
configured checkout, as it did before.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error
from devops_cli.roadmap.phases.names import StagePhase

if TYPE_CHECKING:
    from devops_cli.roadmap.job_result import InfraPlanResult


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
    dry = dry_run or is_dry_run()
    if phase is not None and dry:
        from devops_cli.roadmap.request_plan import render_dry_run
        from devops_cli.roadmap.steps.infra_phase_dry_run import dry_run_phase_requests

        render_dry_run("infra-plan", repo, dry_run_phase_requests(repo, pull, phase, work=work))
        return
    if phase is not None and work is None:
        print_error(MESSAGES.roadmap.infra_plan_phase_needs_work)
        raise typer.Exit(1)

    from devops_cli.roadmap.job_result import job_lines_to_stderr

    try:
        with job_lines_to_stderr():
            _run_with_result_line(repo, pull, head, playbook, phase, work, dry)
    except DevOpsCLIError as exc:
        if phase is None:
            raise
        print_error(f"Could not plan the infra repo: {exc}", safe=True)
        raise typer.Exit(1) from exc


def _run_with_result_line(
    repo: str,
    pull: int,
    head: str,
    playbook: str,
    phase: StagePhase | None,
    work: Path | None,
    dry_run: bool,
) -> None:
    """`_run`, with the one result line of a publish (#10277): `planned` for a plan that passed,
    and `failed` with `class=infra_plan` for a plan that failed. An error that stops the run or a
    phase writes `failed` with its class, or `infra_plan_publish` when it has none. A run that
    posts no comment writes no line when it ends. A posted plan exits 0 (#10489)."""
    from devops_cli.roadmap.failure import FailureClass, failure_class_of
    from devops_cli.roadmap.job_result import InfraPlanResult, RoadmapJob, log_job_result

    def write(result: InfraPlanResult, failure: FailureClass | None) -> None:
        log_job_result(
            RoadmapJob.INFRA_PLAN,
            repo,
            pull,
            result.value,
            names={"playbook": playbook},
            failure=failure,
        )

    from devops_cli.github.request_scope import request_scope

    try:
        with request_scope(repo=repo, row="infra_plan"):
            result = _run(repo, pull, head, playbook, phase, work, dry_run)
    except Exception as exc:
        typed = failure_class_of(exc) if isinstance(exc, DevOpsCLIError) else None
        write(InfraPlanResult.FAILED, typed or FailureClass.INFRA_PLAN_PUBLISH)
        raise
    if result is None:
        return
    if result is InfraPlanResult.FAILED:
        write(result, FailureClass.INFRA_PLAN)
        return
    write(result, None)


def _run(
    repo: str,
    pull: int,
    head: str,
    playbook: str,
    phase: StagePhase | None,
    work: Path | None,
    dry_run: bool,
) -> InfraPlanResult | None:
    """The run, or the phase of it that `--phase` names on the run folder `work`: the result of a
    run that posts the comment, and None for one that posts none."""
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps import infra_plan
    from devops_cli.roadmap.steps.infra_phase_dry_run import phase_access_allows

    if phase is None and dry_run:
        infra_plan.run_infra_plan(repo, pull, head, playbook=playbook, dry_run=True)
        return None
    # Below the access level, nothing does work and the Job exits 0.
    if not phase_access_allows(repo, "infra-plan"):
        return None
    if phase is None or work is None:
        return infra_plan.run_infra_plan(repo, pull, head, playbook=playbook)
    folders = RunFolders(work)
    if phase is StagePhase.PREPARE:
        infra_plan.prepare_infra_plan(repo, head, folders)
        return None
    if phase is StagePhase.AGENT:
        from devops_cli.core import process_hardening
        from devops_cli.roadmap.phases.guard import require_agent_runner

        # The plan runs the playbooks of the clone as the user of the Job, so the process is
        # unreadable to its children before anything else, and the phase starts only with no
        # GitHub credential (#2667, #9286).
        process_hardening.deny_environment_reads()
        require_agent_runner()
        infra_plan.collect_infra_plan(repo, folders, playbook=playbook)
        return None
    return infra_plan.publish_infra_plan(repo, pull, head, folders)


__all__ = ["infra_plan_cmd"]
