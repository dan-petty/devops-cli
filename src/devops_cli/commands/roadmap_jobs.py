"""Pipeline job commands for `devops roadmap`: intake, refine, alternatives, retitle, consolidate,
stage, run, implement and repair."""

from __future__ import annotations

import tempfile
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, NoReturn

import typer

from devops_cli.commands.roadmap_shared import (
    RefOption,
    RepoOption,
    SkipIfPausedOption,
    _exit_on_failure,
    _one_mode,
    _open_store,
    _refuse,
    _row_targets,
    _skip_scheduled_run_if_paused,
    _target,
)
from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT,
    CONST_ROADMAP_IMPLEMENT_LOCAL_CLONE_DIR,
    CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN,
    CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD,
    CONST_ROADMAP_SWEEP_EVENT_VARIABLE,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_IMPLEMENT_LIMIT,
    DEFAULT_ROADMAP_REFINE_LIMIT,
    RowMode,
)
from devops_cli.core import clock
from devops_cli.core.process import token_permissions_scope
from devops_cli.core.repo import get_repo_origin_name
from devops_cli.dry_run import PlannedRequest, dry_run_class, is_dry_run
from devops_cli.exceptions import RoadmapRunError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_info, print_success, print_warning, write_stdout
from devops_cli.roadmap.intake.intake import (
    Filer,
    NewCandidate,
    Outcome,
    apply_intake,
    dry_run_intake,
    plan_intake,
    raise_for_failed_placements,
    render_intake,
    render_intake_dry_run,
)
from devops_cli.roadmap.intake.intake_model import build_intake_model
from devops_cli.roadmap.intake.intake_requests import SpendMeter
from devops_cli.roadmap.intake.timing import IntakeTiming, append_timing_record
from devops_cli.roadmap.phases.names import RefinePhase, RunPhase, StagePhase
from devops_cli.roadmap.request_plan import render_dry_run
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.listing_snapshot import intake_listing, lane_listing
from devops_cli.roadmap.stores.store import RoadmapStore

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.resolve import ResolveResult
    from devops_cli.roadmap.run import JobRow
    from devops_cli.roadmap.stage.stage_job import StageJobRun
    from devops_cli.roadmap.stores.listing_snapshot import IncrementalListing
    from devops_cli.roadmap.sweep import FailedPart, SweepResult


def _new_candidate(title: str | None, body_file: Path | None) -> tuple[str, str] | None:
    """The title and body `--title` and `--body-file` give together, or None when neither is."""
    if title is None and body_file is None:
        return None
    if title is None or body_file is None:
        _refuse(MESSAGES.roadmap.intake_title_needs_body)
    return title, body_file.read_text(encoding="utf-8")


def _intake_dry_run(
    repo: str | None,
    ref: str | None,
    issues: Collection[int],
    new: NewCandidate | None,
    limit: int | None,
    full: bool,
) -> None:
    """Print the requests an intake run makes, making none: no store opens, no model is built."""
    target = _target(repo)
    with _exit_on_failure("Could not plan intake"):
        planned = dry_run_intake(target, ref=ref, issues=issues, new=new, limit=limit, full=full)
    render_intake_dry_run(planned, repo=target)


@dry_run_class("request-plan")
def intake_cmd(
    repo: RepoOption = None,
    ref: RefOption = None,
    issue: Annotated[
        list[int] | None, typer.Option("--issue", min=1, help=HELP.roadmap.intake_issue)
    ] = None,
    title: Annotated[str | None, typer.Option("--title", help=HELP.roadmap.intake_title)] = None,
    body_file: Annotated[
        Path | None,
        typer.Option(
            "--body-file", exists=True, dir_okay=False, help=HELP.roadmap.intake_body_file
        ),
    ] = None,
    source: Annotated[str | None, typer.Option("--source", help=HELP.roadmap.intake_source)] = None,
    filed_by: Annotated[
        Filer, typer.Option("--filed-by", help=HELP.roadmap.intake_filed_by)
    ] = Filer.AGENT,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help=HELP.roadmap.intake_limit)
    ] = None,
    full: Annotated[bool, typer.Option("--full", help=HELP.roadmap.intake_full)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.intake_dry_run)] = False,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.roadmap.intake_plan)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.intake_confirm)] = False,
    timing_json: Annotated[
        Path | None,
        typer.Option("--timing-json", dir_okay=False, help=HELP.roadmap.intake_timing_json),
    ] = None,
) -> None:
    """Turn candidates into items: possible duplicates, type, priority, Value, Effort and
    placement."""
    _one_mode(dry_run=dry_run, plan=plan_only, confirm=confirm)
    given = _new_candidate(title, body_file)
    if given is not None and issue:
        _refuse(MESSAGES.roadmap.intake_issue_or_title)
    new = (
        NewCandidate(title=given[0], body=given[1], source=source, filed_by=filed_by)
        if given is not None
        else None
    )
    if new is not None:
        with _exit_on_failure("Could not plan intake"):
            new.refuse_long_summary()
            new.refuse_task_scope()
            new.refuse_invalid_signals()
    if dry_run or is_dry_run():
        _intake_dry_run(repo, ref, issue or (), new, limit, full)
        return
    if not (plan_only or confirm):
        print_info(MESSAGES.roadmap.intake_plain_note)
    _intake(
        repo,
        ref,
        issue or (),
        new,
        limit,
        confirm=confirm,
        full=full,
        timing_json=timing_json,
    )


def _record_intake_timing(
    timing_json: Path | None, timing: IntakeTiming, started_mono: float, started_at: datetime
) -> None:
    """Append the run's timing JSONL line when `--timing-json` is given."""
    if timing_json is None:
        return
    from devops_cli.config.settings import load_settings

    model_name = load_settings().ai.for_task("intake").model
    append_timing_record(
        timing_json,
        timing.to_record(
            total=clock.monotonic() - started_mono, model=model_name, started_at=started_at
        ),
    )


def _intake(
    repo: str | None,
    ref: str | None,
    issues: Sequence[int],
    new: NewCandidate | None,
    limit: int | None,
    *,
    confirm: bool,
    full: bool,
    timing_json: Path | None = None,
) -> None:
    started_at = datetime.now(UTC)
    started_mono = clock.monotonic()
    timing = IntakeTiming()
    try:
        with _exit_on_failure("Could not plan intake"):
            # Counts from here the requests the identity's ledger paces, gh's and the session's.
            meter = SpendMeter()
            target = _target(repo)
            store = roadmap_store.get_roadmap_store(target, listing=intake_listing(full=full))
            plan = plan_intake(
                store,
                repo=target,
                model=meter.model(build_intake_model()),
                ref=ref,
                issues=issues,
                new=new,
                limit=limit,
                timing=timing,
            )
        if not confirm:
            plan = replace(plan, spend=meter.spend())
        write_stdout(render_intake(plan, repo=target))
        if not plan.has_writes:
            if (
                new is not None
                and confirm
                and any(d.outcome is Outcome.SKIP for d in plan.decisions)
            ):
                raise typer.Exit(1)
            return
        if not confirm:
            print_info(MESSAGES.roadmap.intake_preview)
            return

        def _print_filed(number: int) -> None:
            print_info(MESSAGES.roadmap.intake_filed.format(number=number))

        with _exit_on_failure("Intake stopped part-way; run it again to finish"):
            applied = apply_intake(store, plan, repo=target, timing=timing, on_filed=_print_filed)
        print_success(MESSAGES.roadmap.intake_applied.format(placed=applied.placed))
        with _exit_on_failure("Intake finished with candidates it could not write"):
            raise_for_failed_placements(applied)
    finally:
        _record_intake_timing(timing_json, timing, started_mono, started_at)


@contextmanager
def _refine_unit(target: str) -> Iterator[RoadmapStore]:
    """The roadmap of `target` for a refine unit in a pod, with the token of the refine row, the
    shared request windows and the result lines on stderr (#4568)."""
    from contextlib import ExitStack

    from devops_cli.github.app_installation import row_token_permissions
    from devops_cli.github.rate_limiter import disable_quota_ledger, set_request_gate
    from devops_cli.github.repo_ref import ServiceRow
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.shared_state import install_shared_windows
    from devops_cli.telemetry.repo_context import repo_scope

    with ExitStack() as stack:
        stack.enter_context(token_permissions_scope(row_token_permissions(ServiceRow.REFINE)))
        _set_runner_row("refine")
        stack.enter_context(job_lines_to_stderr())
        stack.enter_context(request_scope(repo=target, row="refine"))
        stack.enter_context(repo_scope(target))
        if install_shared_windows(target, optional=True) is not None:
            stack.callback(set_request_gate, None)
            stack.callback(disable_quota_ledger, disabled=False)
        yield _open_store(target)[1]


def _run_refine_phase(
    phase: RefinePhase, work: Path, target: str, job_item: int, source: Path | None
) -> None:
    """Run one phase of the refine unit of `job_item` on the run folder `work` (#10265). The model
    phases open no store and refuse to start with a GitHub credential in the environment."""
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.phases.parallel import end_with_late_runs
    from devops_cli.roadmap.refine import refine_phases as phases
    from devops_cli.roadmap.refine.refine import render_refine_plan
    from devops_cli.roadmap.run import _current_actor, status_clone
    from devops_cli.telemetry.repo_context import repo_scope

    folders = RunFolders(work)

    def clone(folder: Path) -> Path:
        return source or status_clone(target, blobless=True, data_dir=folder)

    if phase in (RefinePhase.AGENT, RefinePhase.JUDGE):
        run = phases.agent_refine if phase is RefinePhase.AGENT else phases.judge_refine
        with (
            _exit_on_failure("Could not run the model phase of refine"),
            job_lines_to_stderr(),
            repo_scope(target),
        ):
            report = run(folders)
    else:
        with _exit_on_failure("Could not refine the item"), _refine_unit(target) as store:
            if phase is RefinePhase.PUBLISH:
                plan = phases.publish_refine(store, folders, repo=target, item=job_item)
                write_stdout(render_refine_plan(plan) + "\n")
                return
            if phase is RefinePhase.READ:
                report = phases.read_refine(store, folders, repo=target, item=job_item)
            else:
                actor = _current_actor(store)
                report = phases.prepare_refine(
                    store, folders, repo=target, item=job_item, actor=actor, clone=clone
                )
    result = "nothing to do" if report is None else report.result
    print_info(MESSAGES.roadmap.refine_phase_done.format(phase=phase, item=job_item, result=result))
    if report is not None and report.late_runs:
        end_with_late_runs()


def _run_refine_job_item(target: str, job_item: int, source: Path | None, *, confirm: bool) -> None:
    """Run the refine unit of `job_item` in one process: the rules of a round for that item alone
    (#4568). The unit clones the repository blobless when no `--source` is given, as a stage unit
    does (#5483)."""
    from devops_cli.roadmap.refine.refine import raise_for_failed_items, render_refine_plan
    from devops_cli.roadmap.refine.refine_job import run_refine_job
    from devops_cli.roadmap.run import _current_actor, status_clone

    with _exit_on_failure("Could not refine the item"), _refine_unit(target) as store:
        clone = source if source is not None else status_clone(target, blobless=True)
        plan = run_refine_job(
            store,
            repo=target,
            source=clone,
            job_item=job_item,
            actor=_current_actor(store),
            confirm=confirm,
        )
    write_stdout(render_refine_plan(plan) + "\n")
    if not confirm:
        print_info(MESSAGES.roadmap.preview_only)
    with _exit_on_failure("Refinement incomplete"):
        raise_for_failed_items(plan)


@dry_run_class("request-plan")
def refine_cmd(
    repo: RepoOption = None,
    source: Annotated[Path, typer.Option("--source", help=HELP.roadmap.refine_source)] = Path("."),
    item: Annotated[int | None, typer.Option("--item", help=HELP.roadmap.refine_item)] = None,
    job_item: Annotated[
        int | None, typer.Option("--job-item", min=1, help=HELP.roadmap.refine_job_item)
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", help=HELP.roadmap.refine_limit)
    ] = DEFAULT_ROADMAP_REFINE_LIMIT,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.refine_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.refine_confirm)] = False,
    phase: Annotated[
        RefinePhase | None, typer.Option("--phase", help=HELP.roadmap.refine_phase)
    ] = None,
    work: Annotated[
        Path | None, typer.Option("--work", file_okay=False, help=HELP.roadmap.refine_work)
    ] = None,
) -> None:
    """Refine roadmap items to Ready with proposed design, tasks and acceptance criteria."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    if item is not None and job_item is not None:
        _refuse(MESSAGES.roadmap.refine_item_and_job_item)
    if (phase is None) != (work is None):
        _refuse(MESSAGES.roadmap.refine_phase_and_work)
    if phase is not None and (job_item is None or not (confirm or dry_run)):
        _refuse(MESSAGES.roadmap.refine_phase_needs_job_item)
    folder = source
    target_repo = repo or get_repo_origin_name(folder)
    if not target_repo or "/" not in target_repo:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        from devops_cli.roadmap.refine.refine import dry_run_refine

        plan = dry_run_refine(target_repo, item=item or job_item, limit=limit)
        render_dry_run("refine", target_repo, plan.requests, plan.write_requests)
        return
    if job_item is not None:
        # A pod passes no `--source`, so the default `.` means "clone the repository".
        given = None if source == Path(".") else source
        if phase is not None and work is not None:
            _run_refine_phase(phase, work, target_repo, job_item, given)
        else:
            _run_refine_job_item(target_repo, job_item, given, confirm=confirm)
        return

    from devops_cli.roadmap.refine.refine import (
        apply_refine,
        plan_refine,
        raise_for_failed_items,
        render_refine_plan,
    )

    with _exit_on_failure("Could not plan refinement"):
        _, store = _open_store(target_repo)
        plan = plan_refine(store, repo=target_repo, source=folder, item_number=item, limit=limit)
    write_stdout(render_refine_plan(plan) + "\n")
    unwritten: tuple[int, ...] = ()
    if not confirm:
        print_info(MESSAGES.roadmap.preview_only)
    elif plan.has_writes:
        with _exit_on_failure("Could not apply refinement"):
            applied = apply_refine(store, plan)
            unwritten = applied.unwritten
            print_success(
                f"Refined {applied.refined_count} item(s): {applied.readied_count} set to "
                f"Ready, {applied.split_count} marked for split."
            )
    with _exit_on_failure("Refinement incomplete"):
        raise_for_failed_items(plan, unwritten=unwritten)


def _run_alternatives_phase(
    *,
    phase: StagePhase,
    work: Path,
    target: str,
    selected_item: int,
    job_item: int | None,
    source: Path | None,
    confirm: bool,
) -> None:
    """Run one phase (`prepare`, `agent`, or `publish`) of the alternatives unit (#5506)."""
    from contextlib import ExitStack

    from devops_cli.github.app_installation import row_token_permissions
    from devops_cli.github.repo_ref import ServiceRow
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap import alternatives as job
    from devops_cli.roadmap import alternatives_phases as alt_phases
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.shared_state import install_shared_windows
    from devops_cli.telemetry.repo_context import repo_scope

    if phase is StagePhase.AGENT:
        with _exit_on_failure("Could not run alternatives agent phase"), ExitStack() as stack:
            if job_item is not None:
                stack.enter_context(job_lines_to_stderr())
                stack.enter_context(repo_scope(target))
            report = alt_phases.agent_alternatives(work_dir=work)
        write_stdout(report.to_json() + "\n")
        return
    with _exit_on_failure("Could not check for alternatives"), ExitStack() as stack:
        perms = (
            CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS
            if phase is StagePhase.PREPARE
            else row_token_permissions(ServiceRow.ALTERNATIVES)
        )
        stack.enter_context(token_permissions_scope(perms))
        if job_item is not None:
            from devops_cli.github.rate_limiter import disable_quota_ledger, set_request_gate

            _set_runner_row("alternatives")
            stack.enter_context(job_lines_to_stderr())
            stack.enter_context(request_scope(repo=target, row="alternatives"))
            stack.enter_context(repo_scope(target))
            if install_shared_windows(target, optional=True) is not None:
                stack.callback(set_request_gate, None)
                stack.callback(disable_quota_ledger, disabled=False)
        _, store = _open_store(target)
        if phase is StagePhase.PREPARE:
            report = alt_phases.prepare_alternatives(
                store,
                repo=target,
                item_number=selected_item,
                work_dir=work,
                source=source,
                job_item=job_item is not None,
            )
            write_stdout(report.to_json() + "\n")
            return
        plan = alt_phases.publish_alternatives(
            store,
            repo=target,
            work_dir=work,
            confirm=confirm,
        )
    write_stdout(job.render_alternatives_plan(plan) + "\n")
    with _exit_on_failure("The check is incomplete"):
        job.raise_for_failed_checks(plan)


def _validate_alternatives_phase(
    phase: StagePhase | None,
    work: Path | None,
    item: int | None,
    job_item: int | None,
) -> tuple[StagePhase, Path, int] | None:
    """Validate `--phase` and `--work` on `devops roadmap alternatives`; return inputs when phased."""
    if (phase is None) != (work is None):
        _refuse("--phase and --work must be passed together.")
    if phase is None or work is None:
        return None
    selected = job_item if job_item is not None else item
    if selected is None:
        _refuse("--phase requires --item or --job-item.")
    return (phase, work, selected)


def alternatives_cmd(
    repo: RepoOption = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.alternatives_item)
    ] = None,
    job_item: Annotated[
        int | None, typer.Option("--job-item", min=1, help=HELP.roadmap.alternatives_job_item)
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help=HELP.roadmap.alternatives_limit)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.alternatives_dry_run)
    ] = False,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.roadmap.alternatives_plan)] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.alternatives_confirm)
    ] = False,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.alternatives_source)
    ] = None,
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.stage_phase)
    ] = None,
    work: Annotated[
        Path | None,
        typer.Option("--work", file_okay=False, help=HELP.roadmap.stage_work),
    ] = None,
) -> None:
    """Check open items for an open, maintained tool that already covers their need."""
    _one_mode(dry_run=dry_run, plan=plan_only, confirm=confirm)
    if item is not None and job_item is not None:
        _refuse(MESSAGES.roadmap.alternatives_item_and_job_item)
    phased = _validate_alternatives_phase(phase, work, item, job_item)
    target = _target(repo)
    from devops_cli.roadmap import alternatives as job

    if dry_run or is_dry_run():
        planned = job.dry_run_alternatives(target, item=item or job_item, limit=limit)
        render_dry_run("alternatives", target, planned.requests, planned.write_requests)
        return
    if phased is not None:
        phased_stage, phased_work, selected_item = phased
        _run_alternatives_phase(
            phase=phased_stage,
            work=phased_work,
            target=target,
            selected_item=selected_item,
            job_item=job_item,
            source=source,
            confirm=confirm,
        )
        return
    from contextlib import ExitStack

    from devops_cli.github.app_installation import row_token_permissions
    from devops_cli.github.repo_ref import ServiceRow
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.shared_state import install_shared_windows
    from devops_cli.telemetry.repo_context import repo_scope

    with _exit_on_failure("Could not check for alternatives"), ExitStack() as stack:
        stack.enter_context(token_permissions_scope(row_token_permissions(ServiceRow.ALTERNATIVES)))
        if job_item is not None:
            from devops_cli.github.rate_limiter import disable_quota_ledger, set_request_gate

            _set_runner_row("alternatives")
            stack.enter_context(job_lines_to_stderr())
            stack.enter_context(request_scope(repo=target, row="alternatives"))
            stack.enter_context(repo_scope(target))
            if install_shared_windows(target, optional=True) is not None:
                stack.callback(set_request_gate, None)
                stack.callback(disable_quota_ledger, disabled=False)
        _, store = _open_store(target)
        writer = job.AlternativesWriter(store, target) if confirm else None
        plan = job.plan_alternatives(
            store,
            repo=target,
            item_number=item,
            job_item=job_item,
            limit=limit,
            writer=writer,
            source=source,
        )
    write_stdout(job.render_alternatives_plan(plan) + "\n")
    if writer is None:
        if plan.has_writes:
            print_info(MESSAGES.roadmap.preview_only)
    elif plan.has_writes:
        print_success(MESSAGES.roadmap.alternatives_applied.format(count=writer.written))
    with _exit_on_failure("The check is incomplete"):
        job.raise_for_failed_checks(plan)


def _run_resolve_phase(
    phase: StagePhase,
    work: Path,
    *,
    repo: str | None,
    source: Path | None,
    item: int | None,
    limit: int | None,
    plan_only: bool,
    skip_if_paused: bool,
    settings: object,
    effective_mode: str,
) -> None:
    """Dispatch `prepare`, `agent`, or `publish` for `devops roadmap resolve` (#7280)."""
    from typing import cast

    from devops_cli.config.defaults import RowMode
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap import resolve as job
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.resolve_phases import (
        agent_resolve,
        prepare_resolve,
        publish_resolve,
    )

    typed_settings = cast(Settings, settings)
    typed_mode = cast(RowMode, effective_mode)
    if typed_mode == "off":
        write_stdout("Resolve mode is off; skipping.\n")
        return
    if phase is StagePhase.AGENT:
        with _exit_on_failure("Could not run resolve agent phase"), job_lines_to_stderr():
            agent_resolve(work_dir=work, settings=typed_settings)
        return
    if phase is StagePhase.PREPARE:
        _skip_scheduled_run_if_paused(skip_if_paused)
        targets = _row_targets(repo, source, item)
        if not targets:
            write_stdout(MESSAGES.roadmap.resolve_no_repos + "\n")
            return
        with _exit_on_failure("Could not prepare resolve phase"):
            prepare_resolve(
                targets,
                work_dir=work,
                store_factory=lambda t: _open_store(t)[1],
                source=source,
                item=item,
                limit=limit,
                settings=typed_settings,
            )
        return
    with _exit_on_failure("Could not publish resolve phase"):
        report = publish_resolve(
            work_dir=work,
            store_factory=lambda t: _open_store(t)[1],
            mode=typed_mode,
            plan_only=plan_only,
            settings=typed_settings,
        )
    for target, result in report.results_by_repo.items():
        write_stdout(
            MESSAGES.roadmap.resolve_repo_heading.format(repo=target)
            + "\n"
            + job.render_resolve_plan(result)
            + "\n"
        )


def _run_resolve_inline(
    targets: Sequence[str],
    *,
    source: Path | None,
    item: int | None,
    effective_limit: int,
    effective_plan: bool,
    settings: object,
) -> None:
    """Run resolve inline across `targets` when no `--phase` is passed."""
    from typing import cast

    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.settings import Settings
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap import resolve as job
    from devops_cli.roadmap.resolve_answer import SpendCap

    typed_settings = cast(Settings, settings)
    limits = typed_settings.roadmap.resolve
    now = datetime.now(UTC)
    remaining = effective_limit
    # One cap for the whole run: `roadmap.resolve.run_cap_usd` bounds the spend of all repositories.
    cap = SpendCap(limit_usd=limits.run_cap_usd)
    with _exit_on_failure("Could not resolve open questions"):
        model = get_task_model("refine")
        # The start of the row moves for each run, and a repository takes its share of the limit,
        # so a plan run reaches each repository though it writes no mark (#9456).
        ordered_targets = job.rotated_targets(targets, now)
        for index, target in enumerate(ordered_targets):
            with request_scope(repo=target, row="resolve"):
                result, resolved = _resolve_one_target(
                    target,
                    model=model,
                    cap=cap,
                    settings=typed_settings,
                    index=index,
                    total=len(ordered_targets),
                    remaining=remaining,
                    source=source,
                    item=item,
                    plan_only=effective_plan,
                    now=now,
                )
            remaining -= resolved
            # Stop before the next repository when the cap has no room for the next model call.
            # The run then lists and clones no later repository. The items of those repositories
            # wait for a later run, also the items whose questions need no model call.
            more = remaining > 0 and index < len(ordered_targets) - 1
            if more and result.stopped is None and not cap.allows():
                result = replace(result, stopped="spend_cap")
            write_stdout(
                MESSAGES.roadmap.resolve_repo_heading.format(repo=target)
                + "\n"
                + job.render_resolve_plan(result)
                + "\n"
            )
            if remaining <= 0 or result.stopped == "spend_cap":
                break


def _resolve_one_target(
    target: str,
    *,
    model: Any,
    cap: Any,
    settings: Settings,
    index: int,
    total: int,
    remaining: int,
    source: Path | None,
    item: int | None,
    plan_only: bool,
    now: datetime,
) -> tuple[ResolveResult, int]:
    """The resolve pass of `target`, and how many candidates of it the run took."""
    from devops_cli.roadmap import resolve as job
    from devops_cli.roadmap.refine.refine import inspect_checkout
    from devops_cli.roadmap.resolve_answer import AgentAnswerer, CheckoutSources
    from devops_cli.roadmap.resolve_measure import measure_useful
    from devops_cli.roadmap.resolve_question_class import question_class_of

    limits = settings.roadmap.resolve
    _, store = _open_store(target)
    candidates = job.select_resolve_candidates(
        store,
        item_number=item,
        limit=job.repo_share(remaining, total - index),
        now=now,
    )
    if not candidates:
        # No clone: the run only measures the answered items of the repository, as `run_resolve`
        # does for each repository that it reads.
        share = measure_useful(store, now=now, write=not plan_only)
        return job.ResolveResult(processed=0, skipped=0, useful_share=share), 0
    with _checkout_of(target, source) as checkout:
        sha = inspect_checkout(checkout, target)
        answerer = AgentAnswerer(
            model=model,
            source=checkout,
            sha=sha,
            cap=cap,
            max_tool_calls=limits.max_tool_calls,
            max_tokens=limits.max_tokens,
        )
        reader = CheckoutSources(source=checkout, sha=sha, store=store, repo=target)
        result = job.run_resolve(
            store,
            candidates=candidates,
            answerer=answerer,
            reader=reader,
            plan_only=plan_only,
            now=now,
            max_questions=limits.max_questions,
            question_chain=question_class_of(settings),
        )
    return result, len(candidates)


@dry_run_class("request-plan")
def resolve_cmd(
    repo: Annotated[
        str | None, typer.Option("--repo", "-R", help=HELP.roadmap.resolve_repo)
    ] = None,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.resolve_source)
    ] = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.resolve_item)
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help=HELP.roadmap.resolve_limit)
    ] = None,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.roadmap.resolve_plan)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.resolve_dry_run)] = False,
    skip_if_paused: SkipIfPausedOption = False,
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.stage_phase)
    ] = None,
    work: Annotated[
        Path | None,
        typer.Option("--work", file_okay=False, help=HELP.roadmap.stage_work),
    ] = None,
) -> None:
    """Find, classify and answer open questions on eligible roadmap items (#4805, #4808, #7280)."""
    _one_mode(dry_run=dry_run, plan=plan_only)
    if (phase is None) != (work is None):
        _refuse("--phase and --work must be passed together.")
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap import resolve as job
    from devops_cli.roadmap.resolve_phases import resolve_effective_mode

    settings = load_settings()
    limits = settings.roadmap.resolve
    effective_mode = resolve_effective_mode(plan_only=plan_only, settings=settings)
    effective_plan = effective_mode == "plan"

    if phase is not None and work is not None:
        from devops_cli.github.request_scope import request_scope

        with request_scope(repo=repo, row="resolve"):
            _run_resolve_phase(
                phase,
                work,
                repo=repo,
                source=source,
                item=item,
                limit=limit,
                plan_only=plan_only,
                skip_if_paused=skip_if_paused,
                settings=settings,
                effective_mode=effective_mode,
            )
        return

    targets = _row_targets(repo, source, item)
    if not targets:
        write_stdout(MESSAGES.roadmap.resolve_no_repos + "\n")
        return
    effective_limit = limits.limit if limit is None else limit
    if dry_run or is_dry_run():
        for target in targets:
            planned = job.dry_run_resolve(target, item=item, limit=effective_limit, source=source)
            render_dry_run("resolve", target, planned.requests, planned.write_requests)
        return
    if effective_mode == "off":
        write_stdout("Resolve mode is off; skipping.\n")
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    if not effective_plan:
        from devops_cli.roadmap.resolve_measure import live_run_problem

        if (problem := live_run_problem()) is not None:
            print_error(problem)
            raise typer.Exit(1)
    _run_resolve_inline(
        targets,
        source=source,
        item=item,
        effective_limit=effective_limit,
        effective_plan=effective_plan,
        settings=settings,
    )


@contextmanager
def _checkout_of(target: str, source: Path | None) -> Iterator[Path]:
    """`source` when it is given, else a shallow clone of `target` in a temporary folder that the
    block removes, whose HEAD the answer step reads (#8884)."""
    if source is not None:
        yield source
        return
    from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
    from devops_cli.git.operations import clone_repo

    with tempfile.TemporaryDirectory(prefix="roadmap-resolve-") as folder:
        clone_repo(CONST_GITHUB_CLONE_URL.format(repo=target), Path(folder), depth=1)
        yield Path(folder)


def _resolve_split_mode(*, plan_only: bool) -> RowMode:
    """Return the active mode for `devops roadmap split` (#8629).

    `--plan` wins over every setting value; otherwise `roadmap.split.mode` decides.
    """
    if plan_only:
        return "plan"
    from devops_cli.config.settings import load_settings

    return load_settings().roadmap.split.mode


@dry_run_class("request-plan")
def split_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.split_repo)] = None,
    source: Annotated[Path, typer.Option("--source", help=HELP.roadmap.split_source)] = Path("."),
    item: Annotated[int | None, typer.Option("--item", min=1, help=HELP.roadmap.split_item)] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, max=2, help=HELP.roadmap.split_limit)
    ] = None,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.roadmap.split_plan)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.split_dry_run)] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Split stalled roadmap items into smaller non-overlapping sub-issues (#4819)."""
    _one_mode(dry_run=dry_run, plan=plan_only)
    mode = _resolve_split_mode(plan_only=plan_only)
    if not (dry_run or is_dry_run()) and mode == "off":
        print_info(MESSAGES.roadmap.split_mode_off)
        return
    targets = _row_targets(repo, item=item)
    if not targets:
        write_stdout(MESSAGES.roadmap.split_no_repos + "\n")
        return
    from devops_cli.roadmap.split import split as job

    if dry_run or is_dry_run():
        for target in targets:
            planned = job.dry_run_split(target, item=item, limit=limit)
            render_dry_run("split", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)
    effective_plan_only = mode == "plan"
    # The bounds of items and of USD count all the repositories of the run.
    remaining = CONST_ROADMAP_SPLIT_MAX_ITEMS_PER_RUN if limit is None else limit
    spent_usd = 0.0
    from devops_cli.github.request_scope import request_scope

    with _exit_on_failure("Could not split stalled items"):
        for target in targets:
            with request_scope(repo=target, row="split"):
                _, store = _open_store(target)
                result = job.run_split(
                    store,
                    repo=target,
                    source=source,
                    item_number=item,
                    limit=remaining,
                    plan_only=effective_plan_only,
                    spent_usd=spent_usd,
                )
            remaining -= sum(1 for entry in result.entries if entry.action != "skipped")
            spent_usd += result.cost_usd
            write_stdout(
                MESSAGES.roadmap.split_repo_heading.format(repo=target)
                + "\n"
                + job.render_split_plan(result)
                + "\n"
            )
            if remaining <= 0 or spent_usd >= CONST_ROADMAP_SPLIT_MAX_RUN_COST_USD:
                break


@dry_run_class("request-plan")
def consolidate_cmd(
    repo: RepoOption = None,
    ref: Annotated[str | None, typer.Option("--ref", help=HELP.roadmap.consolidate_ref)] = None,
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit",
            min=1,
            max=CONST_ROADMAP_CONSOLIDATE_MAX_LIMIT,
            help=HELP.roadmap.consolidate_limit,
        ),
    ] = None,
    apply: Annotated[
        str | None, typer.Option("--apply", help=HELP.roadmap.consolidate_apply)
    ] = None,
    decline: Annotated[
        str | None, typer.Option("--decline", help=HELP.roadmap.consolidate_decline)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.consolidate_dry_run)
    ] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.consolidate_confirm)
    ] = False,
) -> None:
    """Write a local plan of groups of open items that share a root cause."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    if confirm and decline is None and apply is None:
        _refuse(MESSAGES.roadmap.consolidate_confirm_needs_decline)
    if apply is not None and not confirm:
        _refuse(MESSAGES.roadmap.consolidate_apply_needs_confirm)
    target = _target(repo)
    from datetime import UTC, datetime

    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_data_path
    from devops_cli.roadmap import consolidate as job
    from devops_cli.valkey.cache import roadmap_state_tier

    today = datetime.now(UTC).date()
    if dry_run or is_dry_run():
        planned = job.dry_run_consolidate(target, today=today, limit=limit, decline=decline)
        render_dry_run("consolidate", target, planned.requests, planned.write_requests)
        return
    directory = resolve_data_path(load_settings().data.dir)
    texts = MESSAGES.roadmap
    with _exit_on_failure("Could not consolidate"):
        _, store = _open_store(target)
        if apply is not None:
            plan = job.last_plan(directory, target)
            if plan is None:
                _refuse(MESSAGES.roadmap.consolidate_apply_unknown.format(group=apply))
            from devops_cli.roadmap.consolidate_apply import apply_group

            apply_group(store, plan, apply, confirm=confirm)
            return
        if decline is not None:
            declined = job.decline_group(
                store, decline, repo=target, directory=directory, confirm=confirm
            )
            template = (
                texts.consolidate_decline_done
                if declined.written
                else texts.consolidate_decline_preview
            )
            print_info(template.format(group=declined.group, anchor=declined.anchor))
            return
        edges = job.edges_for(target, ref)
        plan = job.run_consolidate(
            store,
            edges,
            repo=target,
            directory=directory,
            today=today,
            limit=limit,
            tier=roadmap_state_tier(),
        )
    write_stdout(job.render_plan(plan) + "\n")
    print_info(texts.consolidate_written.format(path=job.plan_path(directory, plan.day)))
    if plan.budget_exceeded:
        print_warning(
            texts.consolidate_budget_diagnostic.format(unjudged=plan.unjudged),
            to_stderr=True,
            safe=True,
        )


def stage_cmd(
    repo: RepoOption = None,
    source: Annotated[Path | None, typer.Option("--source", help=HELP.roadmap.stage_source)] = None,
    job_item: Annotated[
        int | None, typer.Option("--job-item", min=1, help=HELP.roadmap.stage_job_item)
    ] = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.stage_confirm)] = False,
    phase: Annotated[
        StagePhase | None, typer.Option("--phase", help=HELP.roadmap.stage_phase)
    ] = None,
    work: Annotated[Path | None, typer.Option("--work", help=HELP.roadmap.stage_work)] = None,
) -> None:
    """Run one phase of the stage Job of one item: a plan pull request that holds an OpenSpec change."""
    if job_item is None or not confirm or phase is None or work is None:
        _refuse(MESSAGES.roadmap.stage_phase_options)
    if source is not None and phase is not StagePhase.PREPARE:
        _refuse(MESSAGES.roadmap.stage_phase_source)
    _stage_phase(_target(repo), job_item, source, phase, work)


def _end_stage_job(run: StageJobRun, number: int, *, handed_on: bool = False) -> NoReturn:
    """Print the plan and the end of the stage Job of item `number`, and exit with its code. With
    `handed_on`, the end is recorded in the state file of the run and the command exits 0: `publish`
    exits with the code of the end (#6594)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.stage.stage import render_stage_plan

    if run.plan is not None:
        write_stdout(render_stage_plan(run.plan) + "\n")
    print_info(
        MESSAGES.roadmap.stage_job_ended.format(
            number=number,
            result=run.result,
            code=int(run.exit_code),
            requests=run.windows.spent() if run.windows is not None else 0,
            limit=(
                run.windows.limit
                if run.windows is not None
                else load_settings().service.github_requests_per_hour
            ),
        )
    )
    raise typer.Exit(0 if handed_on else int(run.exit_code))


def _set_runner_row(row: str) -> None:
    """Tag the runner Job's root trace span with `service.row` (#5415)."""
    from devops_cli.telemetry import set_root_span_attribute

    set_root_span_attribute("service.row", row)


def _stage_phase(
    target: str, number: int, source: Path | None, phase: StagePhase, work: Path
) -> NoReturn:
    """One phase of the stage Job of item `number` on the run folder `work` (#6705). The process
    is unreadable to its children before anything else, as in the phases of the implement job.
    The agent phase holds the model key only, so it opens no store, and it exits with the status
    of the class of a kill. Argo reads only the exit code of the main container, which runs
    `publish`, and retries only 75 (#6594). So `prepare` exits 0 when it hands the run on and when
    it ends the run: it records the end in the state file, and `publish` exits with that code. The
    phase `publish` exits with the code of its own end."""
    from devops_cli.core import process_hardening

    process_hardening.deny_environment_reads()
    _set_runner_row("stage")
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.attempt_kill import AttemptKilled
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.stage import stage_job_phases
    from devops_cli.telemetry.repo_context import repo_scope

    folders = RunFolders(work)
    with (
        _exit_on_failure("Could not run the phase of the stage Job"),
        job_lines_to_stderr(),
        request_scope(repo=target, row="stage"),
        repo_scope(target),
    ):
        if phase is StagePhase.AGENT:
            try:
                stage_job_phases.run_stage_agent(folders)
            except AttemptKilled as killed:
                raise typer.Exit(killed.exit_status) from None
            raise typer.Exit(0)
        _, store = _open_store(target)
        if phase is StagePhase.PREPARE:
            run = stage_job_phases.prepare_stage_job(
                store, folders.make(), repo=target, item=number, source=source
            )
            if run is None:
                raise typer.Exit(0)
        else:
            run = stage_job_phases.publish_stage_job(store, folders, repo=target, item=number)
    _end_stage_job(run, number, handed_on=phase is StagePhase.PREPARE)


def _render_roadmap_run_dry_run(target: str) -> None:
    from devops_cli.dry_run.requests import both
    from devops_cli.roadmap.request_plan import (
        StoreRequests,
        planned_session_read,
        render_dry_run,
        within,
    )
    from devops_cli.roadmap.stores import github_store as gh
    from devops_cli.roadmap.stores.github_store import newest_issues_path

    store = StoreRequests(target)
    texts = MESSAGES.roadmap
    urgent = texts.plan_conditions["urgent_unchecked"]
    reads = [
        *store.open_items(),
        *within([store.gh(gh.is_private_args(target), "visibility")], urgent),
        *within(
            store.label_changes("<item>"),
            both(urgent, texts.plan_conditions["check_on"]),
            repeat=texts.plan_repeat["urgent_item"],
        ),
        planned_session_read(
            f"/repos/{target}/issues/events",
            "the issue events to judge what jobs are due",
            repeat=texts.plan_repeat_page,
        ),
        planned_session_read(
            newest_issues_path(target), "the newest issue to judge whether intake is due"
        ),
    ]
    render_dry_run("run", target, reads, ())


def _try_open_store(repo: RepoOption) -> RoadmapStore | None:
    try:
        _, store = _open_store(repo)
        return store
    except AssertionError:
        return None


def _show_due_jobs(target: str, store: RoadmapStore) -> None:
    from devops_cli.roadmap.run import run_due_jobs

    due = run_due_jobs(target, store, batch={("poll", "", ""): 1}, dry_run=True)
    if due:
        write_stdout(f"Due: {', '.join(due)}\n")
    else:
        write_stdout("Due: (none)\n")


@dry_run_class("request-plan")
def run_cmd(
    repo: RepoOption = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.run_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.run_confirm)] = False,
) -> None:
    """Run the roadmap jobs that are due, in order: metrics, intake, refinement and the alternatives check."""
    if dry_run or is_dry_run():
        target = _target(repo)
        store = _try_open_store(repo)
        from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore

        if store is not None and not isinstance(store, GitHubRoadmapStore):
            _show_due_jobs(target, store)
        _render_roadmap_run_dry_run(target)
        return

    target, store = _open_store(repo)
    run_roadmap_command(target, store, confirm=confirm)


def run_roadmap_command(
    target: str,
    store: RoadmapStore,
    *,
    confirm: bool,
    table: Sequence[JobRow] | None = None,
) -> None:
    """List the due jobs of `target`, or with `confirm` run them and name each that ran. A failed
    row prints its error as plain text and exits 1. `table` is the due table of the round, the
    default table when None: a test gives a stub table through it (#3885)."""
    from devops_cli.roadmap.run import run_due_jobs

    if not confirm:
        due = run_due_jobs(target, store, batch={("poll", "", ""): 1}, dry_run=True, table=table)
        if due:
            write_stdout(f"Due: {', '.join(due)}\n")
        else:
            write_stdout("Due: (none)\n")
        return

    try:
        ran = run_due_jobs(target, store, batch={("poll", "", ""): 1}, dry_run=False, table=table)
        if ran:
            print_success(f"Roadmap jobs completed: {', '.join(ran)}")
    except RoadmapRunError as exc:
        print_error(str(exc), safe=True)
        raise typer.Exit(1) from exc


def _start_implement_job(
    target: str,
    item: int,
    *,
    source: Path | None,
    filters: list[str] | None,
    limit: int,
    rebase: bool = True,
    context: str | None,
    wait: bool,
    preview: bool,
) -> None:
    """Outside a runner, start the runner Job for one item with the code of `devops k8s run-job`
    (#2913), or print the Job with `preview`. The repository is checked first, then the item, and a
    refused item starts no Job. The options that need the runner are refused with `--confirm`; a
    preview ignores them, as it did before. The pod makes the full plan."""
    from devops_cli.commands.k8s.cluster_jobs import (
        DEFAULT_JOB_START_TIMEOUT_SECONDS,
        check_repo,
        start_job,
    )
    from devops_cli.k8s.cluster_job import TemplateName
    from devops_cli.roadmap.implement import implement_outside as outside

    check_repo(target)
    options = outside.runner_only_options(
        source=source, filters=filters, limit=limit, rebase=rebase
    )
    if options and not preview:
        _refuse(outside.refusal(target, options=options))
    before: list[PlannedRequest] = []
    if preview:
        before = outside.read_requests(target, item)
    else:
        with _exit_on_failure("Could not start the job"):
            _, store = _open_store(target)
            outside.require_startable(store, item)
    start_job(
        outside.job_args(target, item),
        context=context,
        template=TemplateName.RUNNER,
        repo=target,
        wait=wait,
        start_timeout=DEFAULT_JOB_START_TIMEOUT_SECONDS,
        dry_run=preview,
        before=before,
    )


def _implement_job(
    repo: str | None,
    source: Path | None,
    item: int | None,
    filters: list[str] | None,
    limit: int,
    *,
    dry_run: bool,
    plan_only: bool,
    confirm: bool,
    rebase: bool = True,
    why: bool,
    context: str | None = None,
    wait: bool = True,
    phase: RunPhase | None = None,
    work: Path | None = None,
) -> None:
    """Take the Staged and Planned items that the filter names to a draft pull request. Outside a
    runner, `--confirm` and `--dry-run` with `--item` start the runner Job instead (#2913). A
    `--phase` runs that phase of one item (#3702, #8540)."""
    _one_mode(dry_run=dry_run, plan=plan_only, confirm=confirm)
    if phase is not None:
        if not confirm or work is None or item is None:
            _refuse(MESSAGES.roadmap.implement_phase_options)
        _implement_phase(repo, source, item, phase, work, rebase=rebase)
        return
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.implement.implement import (
        dry_run_implement,
        parse_implement_filters,
        plan_implement,
        render_implement_plan,
    )

    with _exit_on_failure("Could not read the options"):
        parsed = parse_implement_filters(filters or ())
    target = _target(repo)
    preview = dry_run or is_dry_run()
    outside = not load_settings().roadmap.implement.in_runner
    if outside and item is not None and (confirm or preview):
        _start_implement_job(
            target,
            item,
            source=source,
            filters=filters,
            limit=limit,
            rebase=rebase,
            context=context,
            wait=wait,
            preview=preview,
        )
        return
    if preview:
        planned = dry_run_implement(target, item=item, limit=limit, rebase=rebase)
        render_dry_run("implement", target, planned.requests, planned.write_requests)
        return
    if confirm and outside:
        from devops_cli.roadmap.implement.implement_outside import refusal, runner_only_options

        options = runner_only_options(source=source, filters=filters, limit=limit, rebase=rebase)
        _refuse(refusal(target, options=options))
    if confirm:
        raise typer.BadParameter(
            "In a runner, --confirm requires --phase (prepare, agent, or publish).",
            param_hint="'--phase'",
        )
    if not plan_only:
        print_info(MESSAGES.roadmap.implement_job_plain_note)
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.run import model_clone
    from devops_cli.telemetry.repo_context import repo_scope

    with request_scope(repo=target, row="implement"), repo_scope(target):
        with _exit_on_failure("Could not plan the job"):
            _, store = _open_store(target)
            clone = source or model_clone(target)
            plan = plan_implement(
                store,
                repo=target,
                source=clone,
                filters=parsed,
                item_number=item,
                limit=limit,
                why=why,
            )
        write_stdout(render_implement_plan(plan) + "\n")
        print_info(MESSAGES.roadmap.preview_only)


def _implement_phase(
    repo: str | None,
    source: Path | None,
    item: int,
    phase: RunPhase,
    work: Path,
    *,
    rebase: bool,
) -> None:
    """One phase of the run of `item` on the run folder `work` (#3702). The process is unreadable
    to its children before anything else. The agent phase holds the model key only, so it reads no
    store and gets no plan; the other phases act as the App."""
    from devops_cli.core import process_hardening

    process_hardening.deny_environment_reads()
    _set_runner_row("implement")
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.implement import implement_phases as phases
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.phases.files import RunFolders
    from devops_cli.roadmap.phases.guard import require_agent_runner, require_runner
    from devops_cli.telemetry.repo_context import repo_scope

    folders = RunFolders(work)
    target = _target(repo)
    with (
        _exit_on_failure("Could not run the phase"),
        job_lines_to_stderr(),
        request_scope(repo=target, row="implement"),
        repo_scope(target),
    ):
        if phase is RunPhase.AGENT:
            require_agent_runner()
            from devops_cli.ai.client.factory import task_model_for_item
            from devops_cli.config.settings import load_settings
            from devops_cli.core.repo import resolve_data_path

            # Only this container holds no GitHub credential, so only it installs the git hooks.
            settings = load_settings()
            tools = phases.AgentTools(
                task_model_for_item("implement", item=item),
                settings.ai.for_task("implement").context_window,
                install_hooks=True,
                local=resolve_data_path(settings.data.dir)
                / CONST_ROADMAP_IMPLEMENT_LOCAL_CLONE_DIR,
            )
            phases.agent_implement(folders, tools)
            return
        require_runner(target)
        _, store = _open_store(target)
        if phase is RunPhase.PUBLISH:
            phases.publish_phase(store, folders, repo=target, item=item)
            return
        from devops_cli.roadmap.implement.implement import (
            parse_implement_filters,
            plan_implement,
            render_implement_plan,
        )
        from devops_cli.roadmap.run import model_clone

        with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
            plan = plan_implement(
                store,
                repo=target,
                source=source or model_clone(target),
                filters=parse_implement_filters(()),
                item_number=item,
                limit=1,
            )
            write_stdout(render_implement_plan(plan) + "\n")
            if not plan.selected:
                phases.prepare_left_out(plan, item, folders)
            for selected in plan.selected:
                phases.prepare_implement(store, target, selected, folders, rebase=rebase)


def implement_cmd(
    repo: RepoOption = None,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.implement_source)
    ] = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.implement_item)
    ] = None,
    filters: Annotated[
        list[str] | None, typer.Option("--filter", help=HELP.roadmap.implement_filter)
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help=HELP.roadmap.implement_limit)
    ] = DEFAULT_ROADMAP_IMPLEMENT_LIMIT,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.implement_dry_run)
    ] = False,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.roadmap.implement_plan)] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.implement_confirm)
    ] = False,
    rebase: Annotated[
        bool, typer.Option("--rebase/--no-rebase", help=HELP.roadmap.implement_rebase)
    ] = True,
    why: Annotated[bool, typer.Option("--why", help=HELP.roadmap.implement_why)] = False,
    context: Annotated[
        str | None, typer.Option("--context", "-c", help=HELP.options.context)
    ] = None,
    wait: Annotated[
        bool, typer.Option("--wait/--no-wait", help=HELP.roadmap.implement_wait)
    ] = True,
    phase: Annotated[
        RunPhase | None, typer.Option("--phase", help=HELP.roadmap.implement_phase)
    ] = None,
    work: Annotated[Path | None, typer.Option("--work", help=HELP.roadmap.implement_work)] = None,
) -> None:
    """Take the Staged and Planned items that the filter names to a draft pull request."""
    _implement_job(
        repo,
        source,
        item,
        filters,
        limit,
        dry_run=dry_run,
        plan_only=plan_only,
        confirm=confirm,
        rebase=rebase,
        why=why,
        context=context,
        wait=wait,
        phase=phase,
        work=work,
    )


@dry_run_class("request-plan")
def repair_cmd(
    repo: RepoOption = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.repair_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.repair_confirm)] = False,
) -> None:
    """List the items that a placeholder reply stalled, and with --confirm set them back."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    target = _target(repo)

    from devops_cli.roadmap.repair import (
        apply_repair,
        dry_run_repair,
        plan_repair,
        render_repair_plan,
    )
    from devops_cli.roadmap.stage.stage import raise_for_failed

    texts = MESSAGES.roadmap
    if dry_run or is_dry_run():
        plan = dry_run_repair(target)
        render_dry_run("repair", target, plan.requests, plan.write_requests)
        return
    with _exit_on_failure("Could not plan the repair"):
        _, store = _open_store(target)
        plan = plan_repair(store, repo=target)
    write_stdout(render_repair_plan(plan) + "\n")
    if not confirm:
        print_info(texts.preview_only)
        return
    with _exit_on_failure("Could not apply the repair"):
        done = apply_repair(store, plan)
        print_success(texts.repair_done.format(count=len(done.reset)))
    with _exit_on_failure("Repair incomplete"):
        raise_for_failed(done.failed, summary=texts.repair_failed)


@dry_run_class("request-plan")
def finding_issues_cmd(
    repo: RepoOption = None,
    findings_file: Annotated[
        Path | None,
        typer.Option(
            "--findings-file", exists=True, dir_okay=False, help=HELP.roadmap.finding_issues_file
        ),
    ] = None,
    job: Annotated[str | None, typer.Option("--job", help=HELP.roadmap.finding_issues_job)] = None,
    commit: Annotated[str, typer.Option("--commit", help=HELP.roadmap.finding_issues_commit)] = "",
    last_run: Annotated[
        str | None, typer.Option("--last-run", help=HELP.roadmap.finding_issues_last_run)
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.finding_issues_dry_run)
    ] = False,
    plan_only: Annotated[
        bool, typer.Option("--plan", help=HELP.roadmap.finding_issues_plan)
    ] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.finding_issues_confirm)
    ] = False,
) -> None:
    """Reconcile finding groups with fingerprint-marked GitHub issues."""
    _one_mode(dry_run=dry_run, plan=plan_only, confirm=confirm)
    target = _target(repo)
    from devops_cli.roadmap.finding_issues import (
        dry_run_finding_issues,
        load_finding_groups,
        reconcile_finding_issues,
        render_finding_issues_plan,
    )

    groups = (
        load_finding_groups(findings_file, default_repo=target, default_job=job or "")
        if findings_file is not None
        else ()
    )
    parsed_last_run = datetime.fromisoformat(last_run) if last_run else None
    if dry_run or is_dry_run():
        planned = dry_run_finding_issues(
            target, groups, job=job, commit=commit, last_run=parsed_last_run
        )
        render_dry_run("finding-issues", target, planned.requests, planned.writes)
        return
    with _exit_on_failure("Could not reconcile finding issues"):
        result = reconcile_finding_issues(
            groups,
            repo=target,
            job=job,
            commit=commit,
            last_run=parsed_last_run,
            confirm=confirm,
        )
    write_stdout(render_finding_issues_plan(result) + "\n")
    if not confirm:
        print_info(MESSAGES.roadmap.preview_only)


@dry_run_class("request-plan")
def pause_cmd(
    until: Annotated[str | None, typer.Option("--until", help=HELP.roadmap.pause_until)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.pause_dry_run)] = False,
) -> None:
    """Pause new Service runner Jobs until `--until` in shared Valkey state (#7454)."""
    if until is None:
        raise typer.BadParameter("Missing option '--until'.", param_hint="'--until'")
    from devops_cli.config.constants import CONST_ROADMAP_PAUSE_KEY
    from devops_cli.roadmap.pause import format_utc_iso, parse_pause_until, pause_service

    if dry_run or is_dry_run():
        with _exit_on_failure("Could not plan pause"):
            parsed, ttl = parse_pause_until(until, now=datetime.now(UTC))
        write_stdout(
            f"Would write {CONST_ROADMAP_PAUSE_KEY}={format_utc_iso(parsed)} (TTL {ttl} s)\n"
        )
        return
    with _exit_on_failure("Could not pause Service work"):
        paused_until = pause_service(until, now=datetime.now(UTC))
    print_success(f"Paused Service runner Jobs until {format_utc_iso(paused_until)}.")


@dry_run_class("request-plan")
def resume_cmd(
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.resume_dry_run)] = False,
) -> None:
    """Clear the Service maintenance pause key in shared Valkey state (#7454)."""
    from devops_cli.config.constants import CONST_ROADMAP_PAUSE_KEY
    from devops_cli.roadmap.pause import resume_service

    if dry_run or is_dry_run():
        write_stdout(f"Would unlink {CONST_ROADMAP_PAUSE_KEY}\n")
        return
    with _exit_on_failure("Could not resume Service work"):
        cleared = resume_service()
    if cleared:
        print_success("Cleared roadmap maintenance pause.")
    else:
        print_info("No roadmap maintenance pause was active.")


@dry_run_class("request-plan")
def renovate_artifacts_cmd(
    repo: RepoOption = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.renovate_artifacts_dry_run)
    ] = False,
) -> None:
    """Inspect failed Renovate uv.lock pull requests and file or link fix(deps) items (#8847)."""
    from devops_cli.roadmap.renovate_artifacts import (
        render_renovate_artifacts_report,
        run_renovate_artifacts,
    )

    target = _target(repo)
    with _exit_on_failure("Could not inspect Renovate artifact failures"):
        report = run_renovate_artifacts(target, dry_run=dry_run or is_dry_run())
    write_stdout(render_renovate_artifacts_report(report))


@dry_run_class("request-plan")
def sweep_cmd(
    repo: Annotated[
        str, typer.Option("--repo", help="Repository owner/name, or empty for all.")
    ] = "",
    event: Annotated[
        str,
        typer.Option(
            "--event", envvar=CONST_ROADMAP_SWEEP_EVENT_VARIABLE, help=HELP.roadmap.sweep_event
        ),
    ] = "",
    skip_if_paused: Annotated[
        bool, typer.Option("--skip-if-paused", help=HELP.roadmap.sweep_skip_if_paused)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print planned sweep repositories without running.")
    ] = False,
) -> None:
    """Run one locked reconcile sweep pass over due deterministic rows and unit submissions (#4574)."""
    if skip_if_paused:
        _tell_paused_sweep(event)
    from devops_cli.config.settings import load_settings

    settings = load_settings()
    targets = [repo.strip()] if repo.strip() else list(settings.service.repos)
    if dry_run or is_dry_run():
        write_stdout(f"Dry run: would sweep {len(targets)} repos: {', '.join(targets)}\n")
        return

    from devops_cli.roadmap.attempt_kill import AttemptKilled
    from devops_cli.roadmap.pause import service_poll_context
    from devops_cli.roadmap.run import service_state_dir
    from devops_cli.roadmap.sweep import known_sweep_event

    if not targets:
        write_stdout("No repositories configured for sweep.\n")
        return

    event = known_sweep_event(event)
    listing = lane_listing(service_state_dir(), "sweep")
    try:
        with service_poll_context(active=skip_if_paused):
            failed = _sweep_targets(targets, listing, event)
    except AttemptKilled as killed:
        raise typer.Exit(killed.exit_status) from None
    if not repo.strip():
        _run_absent_repo_cleanup(targets, service_state_dir().parent)
    _raise_for_failed_parts(failed, retry_transient=True)


def _tell_paused_sweep(event: str) -> None:
    """Print the end time of a maintenance pause in force, and the `event` that made the sweep
    (#11132). A scheduled sweep then still runs its rows, which read the pause again before each
    create, so it reads the end of the units that run (#7454, #11130). A store that gives no reply
    ends the sweep with exit 75."""
    from devops_cli.roadmap.pause import format_utc_iso, read_pause_for_scheduled_run

    until = read_pause_for_scheduled_run()
    if until is None:
        return
    message = MESSAGES.roadmap.sweep_paused.format(until=format_utc_iso(until))
    if event:
        message += MESSAGES.roadmap.sweep_paused_event.format(event=event)
    print_info(message)


def _sweep_targets(
    targets: Sequence[str], listing: IncrementalListing, event: str
) -> list[FailedPart]:
    """Run the sweep of each repository and return the failed parts.

    The rows run in this process, and the job grades read the log of its container (#11250).
    """
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.sweep import halt_on_refusal, halted, keep_going
    from devops_cli.telemetry.repo_context import repo_scope

    failed: list[FailedPart] = []
    with job_lines_to_stderr():
        for target in targets:
            with (
                repo_scope(target),
                keep_going(failed, "sweep", target),
                halt_on_refusal(target),
            ):
                if halted(target):
                    continue
                result = _sweep_repository(target, listing, event)
                failed.extend(result.failed)
                if result.skipped_locked:
                    write_stdout(f"Skipped {target}: sweep lock held.\n")
                else:
                    write_stdout(
                        f"Swept {target}: ran={len(result.ran)} "
                        f"skipped_budget={len(result.skipped_budget)} failed={len(result.failed)}\n"
                    )
    return failed


def _run_absent_repo_cleanup(configured_repos: Sequence[str], data_dir: Path) -> None:
    """Run absent-repository tracking and 7-day cleanup after a full sweep (#11134).

    A failure logs an error and never alters the row results of the sweep.
    """
    from devops_cli.config.settings import get_roadmap_state_brain_password, load_settings
    from devops_cli.roadmap.sweep import cleanup_absent_repositories

    brain_client = None
    try:
        brain_password = get_roadmap_state_brain_password(load_settings())
        if brain_password:
            from devops_cli.valkey.cache import roadmap_state_client_as

            brain_client = roadmap_state_client_as("brain", brain_password)
        cleanup_absent_repositories(
            configured_repos,
            brain_client=brain_client,
            data_dir=data_dir,
        )
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Absent repository cleanup failed after sweep")


def _sweep_repository(target: str, listing: IncrementalListing, event: str) -> SweepResult:
    """Run the pass of one repository over the rows of `SWEEP_ROWS` that are due by `event`, a name
    of `SWEEP_EVENTS` or an empty text, or by their interval (#11132)."""
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.run import run_due_jobs
    from devops_cli.roadmap.shared_state import install_shared_windows
    from devops_cli.roadmap.stores.store import get_roadmap_store
    from devops_cli.roadmap.sweep import (
        SWEEP_ROWS,
        row_batch,
        rows_of_event_first,
        run_sweep_for_repo,
    )

    windows = install_shared_windows(target, optional=True)
    with request_scope(repo=target, row="sweep"):
        # The store sends no request here: it reads and keeps the listing at the first read of a
        # step, which runs under the sweep lock, so one sweep at a time writes the snapshot.
        store = get_roadmap_store(target, listing=listing)

        def _run_step(name: str) -> None:
            selected = tuple(row for row in SWEEP_ROWS if row.name == name)
            if selected:
                run_due_jobs(target, store, batch=row_batch(selected[0], event), table=selected)

        return run_sweep_for_repo(
            target,
            due_names=rows_of_event_first(event),
            remaining_ratio=None if windows is None else windows.remaining_ratio,
            step_runner=_run_step,
            event=event,
        )


def _raise_for_failed_parts(failed: Sequence[FailedPart], *, retry_transient: bool = False) -> None:
    """Raise the error that names each failed part of a run over all repositories, after the other
    parts did their work. The command then ends with status 1 (#11128). With `retry_transient` it
    ends with status 75 when each failure is transient, such as a short outage of GitHub, so the
    WorkflowTemplate runs the sweep again (#12219)."""
    if not failed:
        return
    names = [part.name for part in failed]
    retries = retry_transient and all(part.is_transient for part in failed)
    raise RoadmapRunError(
        MESSAGES.roadmap.run_parts_failed.format(parts=", ".join(names)),
        failed_jobs=names,
        exit_code=CONST_EXIT_TEMPFAIL if retries else None,
    )


@dry_run_class("request-plan")
def metrics_cmd(
    skip_if_paused: SkipIfPausedOption = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print planned metrics repositories without running.")
    ] = False,
) -> None:
    """Read GitHub and Cloudflare status pages once and collect project metrics across service.repos."""
    _skip_scheduled_run_if_paused(skip_if_paused)
    from devops_cli.config.settings import load_settings

    settings = load_settings()
    targets = list(settings.service.repos)
    if dry_run or is_dry_run():
        write_stdout(
            f"Dry run: would collect status and metrics for {len(targets)} repos: {', '.join(targets)}\n"
        )
        return

    from devops_cli.github.item_label_times import ITEM_LABEL_TIMES_FILE
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.run import (
        _resolve_data_dir,
        _resolve_roadmap_repo_path,
        _run_metrics_adapter,
        repo_clone_path,
        service_state_dir,
    )
    from devops_cli.roadmap.shared_state import install_shared_windows
    from devops_cli.roadmap.stores.store import get_roadmap_store
    from devops_cli.roadmap.sweep import run_metrics_sweep
    from devops_cli.telemetry.service_status import (
        emit_service_status_telemetry,
        fetch_cloudflare_status,
        fetch_github_status,
    )

    if not targets:
        write_stdout("No repositories configured for metrics.\n")
        return

    data_dir = _resolve_data_dir()
    listing = lane_listing(service_state_dir(data_dir), "metrics")
    emitted_sources: set[str] = set()

    def _emit_once(status: object, source: str, _repo: str) -> None:
        if source not in emitted_sources:
            emitted_sources.add(source)
            emit_service_status_telemetry(status, source)  # type: ignore[arg-type]

    def _collect(repo_name: str) -> None:
        with request_scope(repo=repo_name, row="metrics"):
            install_shared_windows(repo_name, optional=True)
            store = get_roadmap_store(repo_name, listing=listing)
            _run_metrics_adapter(
                store,
                repo=repo_name,
                clone_path=repo_clone_path(data_dir, repo_name),
                repo_dir=_resolve_roadmap_repo_path(
                    data_dir, repo_name, ITEM_LABEL_TIMES_FILE
                ).parent,
            )

    result = run_metrics_sweep(
        targets,
        fetch_github=fetch_github_status,  # type: ignore[arg-type]
        fetch_cloudflare=fetch_cloudflare_status,  # type: ignore[arg-type]
        emit_status=_emit_once,
        run_repo_metrics=_collect,
    )
    write_stdout(
        f"Metrics collected for {len(result.repos)} repo(s) "
        f"(github_ok={result.github_ok} cloudflare_ok={result.cloudflare_ok})\n"
    )
    _raise_for_failed_parts(result.failed)
