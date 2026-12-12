"""`devops roadmap step docs-audit`: audit docs links, lint, style, stale pages, and gaps (#5155).

With no `--phase`, one process clones the repository, runs the checks and reconciles the finding
issues, as the CronWorkflow `roadmap-docs-audit` runs it. A runner Job runs each part in its own
container with `--phase` and the run folder `--work` (#9270): `prepare` clones, `agent` runs the
checks with no GitHub credential, and `publish` reconciles. `--phase` has no `all`, as #8540 asks of
a phased step. A run, or the `publish` phase, writes one `docs_audit` result line, and a run or a
phase that an error stops writes `result=failed` (#8889).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.commands.roadmap_shared import SkipIfPausedOption, _skip_scheduled_run_if_paused
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout
from devops_cli.roadmap.phases.names import StagePhase

if TYPE_CHECKING:
    from devops_cli.roadmap.steps.docs_audit import DocsAuditResult


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def docs_audit_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_docs_audit_confirm)
    ] = False,
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.step_docs_audit_phase)
    ] = None,
    work: Annotated[
        Path | None, typer.Option("--work", help=HELP.roadmap.step_docs_audit_work)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_docs_audit_dry_run)
    ] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Audit repository docs links, lint, style, stale pages, and undocumented code (#5155)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.docs_audit import dry_run_docs_audit

    target = _repository(repo)
    if dry_run or is_dry_run():
        planned = dry_run_docs_audit(target)
        render_dry_run("docs-audit", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)

    try:
        with (
            job_lines_to_stderr(),
            request_scope(repo=target, row="docs_audit"),
        ):
            result = _run_with_result_line(target, confirm, phase, work)
    except DevOpsCLIError as exc:
        print_error(f"Could not audit docs: {exc}", safe=True)
        raise typer.Exit(1) from exc

    if result is not None:
        write_stdout(result.to_json() + "\n")


def _run_with_result_line(
    target: str, confirm: bool, phase: StagePhase | None, work: Path | None
) -> DocsAuditResult | None:
    """`_run`, with the one result line of the run (#8889): `failed` when an error stops the run
    or a phase, and the outcome of the reconcile after a run or `publish`. `prepare` and `agent`
    write no line when they end, and mode `off` writes none."""
    from devops_cli.roadmap.finding_issues import log_finding_step_result
    from devops_cli.roadmap.job_result import FindingStepResult, RoadmapJob, log_job_result

    try:
        result = _run(target, confirm, phase, work)
    except Exception:
        log_job_result(RoadmapJob.DOCS_AUDIT, target, None, FindingStepResult.FAILED.value)
        raise
    if result is not None and result.mode != "off":
        log_finding_step_result(
            RoadmapJob.DOCS_AUDIT,
            target,
            groups=len(result.groups),
            plan=result.plan,
            writes=result.mode == "on" and confirm,
        )
    return result


def _run(
    target: str, confirm: bool, phase: StagePhase | None, work: Path | None
) -> DocsAuditResult | None:
    """The run, or the phase of it, that the options ask for: the result of one run or of
    `publish`, or None for `prepare` and `agent`, which print nothing."""
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.steps import docs_audit

    if phase is None:
        return docs_audit.run_docs_audit(target, confirm=confirm)
    if work is None:
        raise ValidationError(MESSAGES.roadmap.docs_audit_phase_needs_work)
    folders = RunFolders(work)
    if phase is StagePhase.PREPARE:
        docs_audit.prepare_docs_audit(target, folders)
        return None
    if phase is StagePhase.AGENT:
        from devops_cli.core import process_hardening
        from devops_cli.roadmap.phases.guard import require_agent_runner

        # The checks run code of the clone as the user of the Job, so the process is unreadable to
        # its children before anything else, as the fix-checks agent is (#2667), and the phase
        # starts only with no GitHub credential.
        process_hardening.deny_environment_reads()
        require_agent_runner()
        docs_audit.collect_docs_audit(target, folders)
        return None
    return docs_audit.publish_docs_audit(target, folders, confirm=confirm)
