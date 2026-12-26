"""`devops roadmap step review`: give a bot pull request one verdict (#5969, #7426).

In a runner Job, `--phase` picks the phase of the review on `--work`: `prepare` (App key only:
reads facts, clones the repo, writes review input and state), `agent` (model key only, no App key:
runs the review judge and writes the verdict), `publish` (App key only, read-only run folder:
writes the label, COMMENT review, and next action), or `all` (all in one process).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError, RoadmapImplementError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout
from devops_cli.roadmap.phases.names import RunPhase

if TYPE_CHECKING:
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps.review import ReviewReport, Withdraw
    from devops_cli.roadmap.steps.review_phases import ReviewPhaseReport

# The operation that a failed git call of the withdraw names.
_OPERATION = "roadmap.step.review"


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


def job_withdraw(repo: str, source: Path | None) -> Withdraw:
    """The delete of a branch of `origin` in the clone `source`, or in the clone `model-clone`,
    which is made or updated only when a discard needs it. The push carries a lease on the judged
    head, so a push of another writer keeps the branch. A branch that is gone needs no delete, so
    a call that ends an earlier discard can run it again (#6024)."""

    def withdraw(branch: str, lease: str) -> None:
        from devops_cli.roadmap.clone_git import git
        from devops_cli.roadmap.run import model_clone

        clone = source or model_clone(repo)
        ref = f"refs/heads/{branch}"
        if git(clone, "ls-remote", "--heads", "origin", ref, operation=_OPERATION):
            lease_on = f"--force-with-lease={ref}:{lease}"
            git(clone, "push", "--quiet", lease_on, "origin", f":{ref}", operation=_OPERATION)

    return withdraw


@dry_run_class("request-plan")
def review_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    pull: Annotated[
        int | None, typer.Option("--pull", "-p", min=1, help=HELP.roadmap.step_review_pull)
    ] = None,
    head: Annotated[str | None, typer.Option("--head", help=HELP.roadmap.step_review_head)] = None,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.step_review_source)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_review_confirm)
    ] = False,
    phase: Annotated[
        RunPhase | None, typer.Option("--phase", help=HELP.roadmap.step_review_phase)
    ] = None,
    work: Annotated[Path | None, typer.Option("--work", help=HELP.roadmap.step_review_work)] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_review_dry_run)
    ] = False,
) -> None:
    """Give a bot pull request one verdict (#5969, #7426). With `--confirm` or a single `--phase`,
    the command runs only in a runner Job."""
    if pull is None:
        print_error("Pass --pull <number>.")
        raise typer.Exit(1)
    if phase is not None and work is None:
        print_error("A phase of a review runs only with --work <folder>.")
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        return

    from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled, sigterm_raises
    from devops_cli.roadmap.job_result import job_lines_to_stderr, log_job_line
    from devops_cli.roadmap.steps.review import ReviewReport, ReviewResult

    target = _repository(repo)
    with job_lines_to_stderr():
        try:
            with sigterm_raises():
                report = _run(target, pull, head, source, confirm, phase, work)
        except RoadmapImplementError as exc:
            stopped = ReviewReport(
                target,
                pull,
                ReviewResult.STOPPED,
                head=head or "",
                reason=str(exc),
            )
            write_stdout(stopped.to_json() + "\n")
            print_error(f"Could not review PR #{pull}: {exc}", safe=True)
            raise typer.Exit(1) from exc
        except DevOpsCLIError as exc:
            print_error(f"Could not review PR #{pull}: {exc}", safe=True)
            raise typer.Exit(1) from exc
        except AttemptKilled:
            log_job_line(f"Review of PR #{pull} stopped on SIGTERM.", level=logging.ERROR)
            raise typer.Exit(AttemptKilled(AttemptKill.EVICTED).exit_status) from None

    if report is not None:
        write_stdout(report.to_json() + "\n")


def _run(
    target: str,
    pull: int,
    head: str | None,
    source: Path | None,
    confirm: bool,
    phase: RunPhase | None,
    work: Path | None,
) -> ReviewReport | ReviewPhaseReport | None:
    if confirm or phase is not None:
        from devops_cli.core import process_hardening
        from devops_cli.telemetry import set_root_span_attribute

        process_hardening.deny_environment_reads()
        set_root_span_attribute("service.row", "review")
    from devops_cli.github.request_scope import request_scope
    from devops_cli.telemetry.repo_context import repo_scope

    with request_scope(repo=target, row="review"), repo_scope(target):
        return _run_in_scope(target, pull, head, source, confirm, phase, work)


def _run_in_scope(
    target: str,
    pull: int,
    head: str | None,
    source: Path | None,
    confirm: bool,
    phase: RunPhase | None,
    work: Path | None,
) -> ReviewReport | ReviewPhaseReport | None:
    from devops_cli.roadmap.phases.guard import require_agent_runner, require_runner

    if confirm or phase is not None:
        if phase is RunPhase.AGENT:
            require_agent_runner()
        else:
            require_runner(target)

    if phase is None:
        from devops_cli.config.settings import load_settings
        from devops_cli.roadmap.steps.review import run_review
        from devops_cli.roadmap.stores.store import get_roadmap_store

        withdraw: Withdraw | None = (
            job_withdraw(target, source)
            if confirm and load_settings().roadmap.review.mode == "on"
            else None
        )
        store = get_roadmap_store(target)
        return run_review(store, target, pull, head=head, confirm=confirm, withdraw=withdraw)

    if work is None:
        raise ValidationError("A phase of a review needs --work")

    from devops_cli.roadmap.phases.files import RunFolders

    return _phase(target, pull, head, source, confirm, phase, RunFolders(work))


def _phase(
    target: str,
    pull: int,
    head: str | None,
    source: Path | None,
    confirm: bool,
    phase: RunPhase,
    folders: RunFolders,
) -> ReviewReport | ReviewPhaseReport | None:
    from devops_cli.roadmap.steps.review_phases import (
        agent_phase,
        prepare_phase,
        publish_phase,
    )

    if phase is RunPhase.AGENT:
        return agent_phase(folders)

    from devops_cli.roadmap.stores.store import get_roadmap_store

    store = get_roadmap_store(target)
    if phase is RunPhase.PREPARE:
        return prepare_phase(store, target, pull, head=head, folders=folders)

    withdraw = job_withdraw(target, source) if confirm else None
    return publish_phase(
        store,
        target,
        pull,
        folders=folders,
        confirm=confirm,
        withdraw=withdraw,
    )
