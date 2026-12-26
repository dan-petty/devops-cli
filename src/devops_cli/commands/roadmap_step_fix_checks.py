"""`devops roadmap step fix-checks`: repair a failed check on a pull request (#5023).

The fix-checks Job of the watch row runs this command with `--head` and `--check` (#5027). With
`--confirm`, `--phase` picks the phase of the repair (#6601): `prepare`, `agent` or `publish` on the
run folder `--work`, or `all`, the three in one process. Without `--confirm`, a Job in mode `plan`
on the phases runs the plan in `prepare`, and `agent` and `publish` do nothing (#6690). Each phase first
makes the process unreadable to its children (`deny_environment_reads`), before it reads a file or
starts a child. While
the step runs, the first SIGTERM, from an eviction, a drain or the deadline of the Job, ends the
command with exit 75 (`EX_TEMPFAIL`) and no result line, so the Service starts the next attempt
within its cap (`sigterm_raises`).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout
from devops_cli.roadmap.phases.names import RunPhase

if TYPE_CHECKING:
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps.fix_checks import FixChecksReport, Repair


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def fix_checks_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    pull: Annotated[
        int | None, typer.Option("--pull", "-p", min=1, help=HELP.roadmap.step_fix_checks_pull)
    ] = None,
    head: Annotated[
        str | None, typer.Option("--head", help=HELP.roadmap.step_fix_checks_head)
    ] = None,
    check: Annotated[
        str | None, typer.Option("--check", help=HELP.roadmap.step_fix_checks_check)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_fix_checks_confirm)
    ] = False,
    phase: Annotated[
        RunPhase | None, typer.Option("--phase", help=HELP.roadmap.step_fix_checks_phase)
    ] = None,
    work: Annotated[
        Path | None, typer.Option("--work", help=HELP.roadmap.step_fix_checks_work)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_fix_checks_dry_run)
    ] = False,
) -> None:
    """Repair a failed check on a pull request (#5023). With `--confirm` the command runs only in
    a runner Job, and gives the step the checkout of the pull request and its agent (#5971)."""
    if pull is None:
        print_error("Pass --pull <number>.")
        raise typer.Exit(1)
    if phase is not None and confirm and work is None:
        print_error("A phase of a repair runs only with --work <folder>.")
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        return
    if confirm and phase is None:
        from devops_cli.config.settings import load_settings

        if load_settings().roadmap.implement.in_runner:
            raise typer.BadParameter(
                "In a runner, --confirm requires --phase (prepare, agent, or publish).",
                param_hint="'--phase'",
            )
    from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled, sigterm_raises
    from devops_cli.roadmap.job_result import job_lines_to_stderr, log_job_line

    with job_lines_to_stderr():
        try:
            with sigterm_raises():
                report = _run(repo, pull, head, check, confirm, phase, work)
        except DevOpsCLIError as exc:
            log_job_line(f"Could not fix checks on PR #{pull}: {exc}", level=logging.ERROR)
            raise typer.Exit(1) from exc
        except AttemptKilled:
            log_job_line(MESSAGES.roadmap.fix_checks_sigterm, level=logging.ERROR)
            raise typer.Exit(AttemptKilled(AttemptKill.EVICTED).exit_status) from None
    if report is not None:
        write_stdout(report.to_json() + "\n")


def _run(
    repo: str | None,
    pull: int,
    head: str | None,
    check: str | None,
    confirm: bool,
    phase: RunPhase | None,
    work: Path | None,
) -> FixChecksReport | None:
    """The round, or the phase of it, that the options ask for: the report, or None for the agent
    phase, for a `prepare` that hands the round on, for a `publish` of a round that `prepare`
    ended and reported, and for `agent` and `publish` of a plan."""
    if confirm:
        from devops_cli.core import process_hardening

        # The repair runs an agent step whose shell has the user of the Job, so the process is
        # unreadable to its children before anything else, as the implement Job is (#2667,
        # #6601).
        process_hardening.deny_environment_reads()
        from devops_cli.telemetry import set_root_span_attribute

        set_root_span_attribute("service.row", "fix_checks")
    target = _repository(repo)
    from devops_cli.github.request_scope import request_scope
    from devops_cli.telemetry.repo_context import repo_scope

    with request_scope(repo=target, row="fix_checks"), repo_scope(target):
        return _run_in_scope(target, pull, head, check, confirm, phase, work)


def _run_in_scope(
    target: str,
    pull: int,
    head: str | None,
    check: str | None,
    confirm: bool,
    phase: RunPhase | None,
    work: Path | None,
) -> FixChecksReport | None:
    """Execute fix-checks inside the repository scope."""
    from devops_cli.roadmap.steps.fix_checks import run_fix_checks
    from devops_cli.roadmap.stores.store import get_roadmap_store

    repair: Repair | None = None
    if confirm:
        from devops_cli.roadmap.phases.guard import require_agent_runner, require_runner
        from devops_cli.roadmap.steps.fix_checks_phases import job_repair

        # The agent phase holds the model key only; the other phases act as the App (#6601).
        if phase is RunPhase.AGENT:
            require_agent_runner()
        else:
            require_runner(target)
        if phase is None:
            raise ValidationError(
                "A confirmed repair requires --phase (prepare, agent, or publish)."
            )
        repair = job_repair(target)
    # A run with no `--confirm` is a plan (#6690): no `--phase` or `prepare` runs the plan round
    # and prints its result, and `agent` and `publish` do nothing.
    if repair is None and (phase is None or phase is RunPhase.PREPARE):
        return run_fix_checks(
            get_roadmap_store(target),
            target,
            pull,
            head=head,
            check=check,
            confirm=False,
        )
    if repair is None or phase is None:
        return None
    from devops_cli.roadmap.phases.files import RunFolders

    if work is None:
        raise ValidationError("A phase of a repair needs --work")
    return _phase(target, pull, head, check, repair, phase, RunFolders(work))


def _phase(
    target: str,
    pull: int,
    head: str | None,
    check: str | None,
    repair: Repair,
    phase: RunPhase,
    folders: RunFolders,
) -> FixChecksReport | None:
    """One phase on the run folder `folders`. The agent phase makes no GitHub call, so it reads
    no store and gets no client."""
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.steps.fix_checks_phases import (
        agent_phase,
        prepare_phase,
        publish_phase,
    )
    from devops_cli.roadmap.stores.store import get_roadmap_store

    if phase is RunPhase.AGENT:
        # Only this container holds no GitHub credential, so only it installs the git hooks.
        agent_phase(folders, repair, install_hooks=True)
        return None
    store = get_roadmap_store(target)
    client = get_github_session().client
    if phase is RunPhase.PREPARE:
        return prepare_phase(
            store, client, target, pull, head=head, check=check, repair=repair, folders=folders
        )
    return publish_phase(
        store, client, folders, repair, repo=target, pull=pull, head=head, check=check
    )
