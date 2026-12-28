"""AI Code Review CLI command group (branch, path, PR, findings, verify, stats, score)."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

if TYPE_CHECKING:
    from devops_cli.ai.analyze.symbols import BaseRevision
    from devops_cli.ai.review_schema import ReviewResult
    from devops_cli.config.settings import Settings
    from devops_cli.review.handoff import HandOff
    from devops_cli.review.score import Agreement, ScoreReport
    from devops_cli.roadmap.intake.intake_requests import SpendMeter

import typer

from devops_cli.ai.review.flags import ReviewStageFlags, resolve_stage_flags
from devops_cli.config.commands import BIN_OSV_SCANNER
from devops_cli.config.constants import (
    CONST_AI_BACKEND_HOST_UNKNOWN,
    CONST_GIT_MAIN_BRANCH,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_REVIEW_CANDIDATES_FILENAME,
    CONST_REVIEW_FINDINGS_FILENAME,
    CONST_STATUS_INVALIDATED,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_MATCH_ALL_PATTERN,
    DEFAULT_REVIEW_BENCHMARK_RUNS,
    DEFAULT_REVIEW_CORPUS_SEED,
    DEFAULT_SEMGREP_CONFIG,
)
from devops_cli.core.cli import new_typer
from devops_cli.core.repo import find_repo_root
from devops_cli.core.untrusted_trees import reading_untrusted_trees
from devops_cli.dry_run import (
    PlannedRequest,
    dry_run_class,
    is_dry_run,
    render_request_plan,
    set_dry_run,
)
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output.serialization import emit_serialized, normalize_format, resolve_format
from devops_cli.review.review_plans import (
    plan_review_benchmark,
    plan_review_branch,
    plan_review_corpus_score,
    plan_review_findings,
    plan_review_path,
    plan_review_pr,
    plan_review_samples_fetch,
    plan_review_samples_validate,
    plan_review_score,
    plan_review_templates_check,
)
from devops_cli.telemetry import trace_span

__all__ = [
    "app",
    "export_invalidated_feedback",
]

from devops_cli.ai.review.adjudication import (
    Verdict,
    adjudicating,
    judge_candidate,
    judge_reported,
    number_by_title,
    write_session_files,
)
from devops_cli.ai.review.defects import (
    CORPUS_FILES_DIR,
    RUN_FIGURE_DECIMALS,
    TEMPLATES,
    CorpusRunsScore,
    CorpusScore,
    DefectCorpus,
    DefectTemplate,
    generate_corpus,
    score_corpus,
    score_corpus_runs,
    select_templates,
)
from devops_cli.ai.review.exporter import export_invalidated_feedback
from devops_cli.ai.review.history import load_review_history
from devops_cli.ai.review.profile import (
    BenchmarkSummary,
    ReviewProfile,
    StageSummary,
    collect_profiles,
    summarize_profiles,
)
from devops_cli.ai.review.runner import (
    ReviewClients,
    _corpus_digest,
    _find_session_dir,
    _git_repo_root,
    _make_review_clients,
    _prepare_path_content,
    _prepare_pr_content,
    _prepare_watch_content,
    _review_candidate_files,
    execute_review_workflow,
    prepare_branch_content,
)
from devops_cli.ai.review.sample_validation import (
    CategoryReport,
    CorpusReview,
    review_problems,
    sample_files,
    validate_category,
)
from devops_cli.ai.review.samples import (
    SampleCategory,
    SampleRepository,
    checkout_problems,
    fetch_sample,
    load_sample_catalog,
    samples_dir,
)
from devops_cli.ai.review.template_sweep import (
    TemplateSweepReport,
    save_sweep_run,
    sweep_templates,
)
from devops_cli.ai.review_schema import (
    ReviewSessionPayload,
    SavedFinding,
    format_clean_text_field,
    severity_named,
)
from devops_cli.ai.run_store import (
    Mechanism,
    digest,
    keep_runs,
    new_run,
    record_run,
    review_setup,
    unpinned_groups,
)
from devops_cli.commands.ai_runs import announce_run, announce_runs
from devops_cli.config.settings import load_settings
from devops_cli.output import (
    SEV_COLOR_MAP,
    escape_text,
    format_duration,
    print_error,
    print_info,
    print_panel,
    print_section,
    print_success,
    print_table,
    print_warning,
)
from devops_cli.output.serialization import SerializationFormat
from devops_cli.review.session import (
    ReviewSessionStore,
    load_session_payload,
    load_session_payload_text,
    new_session_name,
)

app = new_typer(help=HELP.review.app, no_args_is_help=True)


@app.callback(invoke_without_command=True)
@dry_run_class("no-external-request")
def review_main(
    ctx: typer.Context,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-e", help=HELP.review.explain_review),
    ] = False,
) -> None:
    """Automated code review and security audits with finding verification."""
    # Every review command reads a tree devops-cli does not own, or what a review of one wrote,
    # so none takes the project config or the data directory from the repository it starts in,
    # unless that is devops-cli's own repository (#972); the commands that read a session resolve
    # the data directory as the review did.
    ctx.with_resource(reading_untrusted_trees())
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("review")
        raise typer.Exit(0)


def _init_logfire_if_enabled(logfire: bool | None, settings: Settings) -> None:
    """Initialize Logfire observability if explicitly flagged or configured."""
    is_enabled = logfire if logfire is not None else getattr(settings.telemetry, "logfire", False)
    if not is_enabled:
        return

    from devops_cli.telemetry.logfire import get_logfire_bridge

    if logfire is True:
        get_logfire_bridge().configure(settings=settings)
    else:
        import contextlib

        with contextlib.suppress(Exception):
            get_logfire_bridge().configure(settings=settings)


# =============================================================================
# Command: devops review path
# =============================================================================


@dataclass(frozen=True)
class _PathReviewPlan:
    """What a path review reads: its pages, title, the files it routes to the secret scan alone,
    the directory the review runs in, the reference of its targets, the directory that the pages
    of a review of several targets label their files from, and the targets that those labels
    resolve inside (#12007)."""

    pages: list[str]
    title: str
    routed_files: list[str]
    target_dir: Path
    target_ref: str
    label_root: Path | None
    label_targets: tuple[Path, ...] = ()


def _multi_target_label_root(targets: Sequence[Path]) -> Path | None:
    """The directory that a path review of several targets labels its files from.

    It is None when every target is in one repository: such a review keeps the labels relative to
    that repository. Otherwise it is the deepest directory that holds every target, so each label
    names its file on its own and no label of one target can resolve inside another.
    """
    repo_roots = {_git_repo_root(target) for target in targets}
    if len(repo_roots) == 1 and None not in repo_roots:
        return None
    common = Path(os.path.commonpath([str(target) for target in targets]))
    return common if common.is_dir() else common.parent


def _resolve_single_target_details(
    target_path: Path,
    pattern: str,
    working_directory: Path,
    override_pages: list[str] | None,
) -> _PathReviewPlan:
    from devops_cli.git.operations import git_show_toplevel

    target = working_directory / target_path
    target_resolved = target.resolve()
    if override_pages is None:
        pages, title, routed_files = _prepare_path_content(
            target, pattern, working_directory=working_directory
        )
    else:
        pages = override_pages
        repo_root = _git_repo_root(target_resolved)
        file_label = (
            str(target_resolved.relative_to(repo_root))
            if repo_root and target_resolved.is_relative_to(repo_root)
            else target_resolved.name
        )
        title = str(file_label) if target_resolved.is_file() else str(target_resolved)
        routed_files = []
    top = git_show_toplevel(target_resolved)
    target_dir = (
        top
        if top is not None
        else (target_resolved if target_resolved.is_dir() else target_resolved.parent)
    )
    return _PathReviewPlan(
        pages, title, routed_files, target_dir, str(target_resolved), label_root=None
    )


def _resolve_multi_target_details(
    path_targets: Sequence[Path],
    pattern: str,
    working_directory: Path,
    override_pages: list[str] | None,
) -> _PathReviewPlan:
    resolved_targets = [(working_directory / t).resolve() for t in path_targets]
    label_root = _multi_target_label_root(resolved_targets)
    all_pages: list[str] = []
    target_names: list[str] = []
    routed_files: list[str] = []
    first_target_dir = working_directory
    for t_resolved in resolved_targets:
        if override_pages is None:
            t_pages, _, t_routed = _prepare_path_content(
                t_resolved,
                pattern,
                working_directory=working_directory,
                label_root=label_root,
            )
            all_pages.extend(t_pages)
            routed_files.extend(t_routed)
        target_names.append(str(t_resolved))
        if first_target_dir == working_directory and t_resolved.exists() and t_resolved.is_dir():
            first_target_dir = t_resolved

    pages = override_pages if override_pages is not None else all_pages
    title = f"Multiple targets ({len(path_targets)} paths)"
    target_ref = ", ".join(target_names[:3]) + (
        f" (+{len(target_names) - 3} more)" if len(target_names) > 3 else ""
    )
    return _PathReviewPlan(
        pages,
        title,
        routed_files,
        first_target_dir,
        target_ref,
        label_root=label_root,
        label_targets=tuple(resolved_targets) if label_root is not None else (),
    )


def _execute_path_review(
    *,
    path_targets: Sequence[Path],
    pattern: str,
    working_directory: Path,
    summary: bool,
    clients: ReviewClients,
    stage_flags: ReviewStageFlags,
    concurrency: int | None,
    parallel: bool,
    full: bool,
    in_runner: bool,
    override_pages: list[str] | None = None,
) -> None:
    print_info("Scanning in place (uncommitted work)...", prefix=False)
    if len(path_targets) == 1:
        plan = _resolve_single_target_details(
            path_targets[0], pattern, working_directory, override_pages
        )
    else:
        plan = _resolve_multi_target_details(
            path_targets, pattern, working_directory, override_pages
        )

    execute_review_workflow(
        plan.pages,
        plan.title,
        summary,
        clients,
        target_type="path",
        target_ref=plan.target_ref,
        target_dir=plan.target_dir,
        stage_flags=stage_flags,
        concurrency=concurrency,
        parallel=parallel,
        full_output=full,
        routed_files=plan.routed_files,
        in_runner=in_runner,
        label_root=plan.label_root,
        label_targets=plan.label_targets,
    )


def _run_path_watcher(
    *,
    path_targets: Sequence[Path],
    pattern: str,
    working_directory: Path,
    debounce_ms: int,
    summary: bool,
    clients: ReviewClients,
    stage_flags: ReviewStageFlags,
    concurrency: int | None,
    parallel: bool,
    full: bool,
    in_runner: bool,
) -> None:
    """Watch target paths and review changed files on modifications."""
    from devops_cli.watchers.file_watcher import DebouncedFileWatcher

    resolved_targets = [(working_directory / t).resolve() for t in path_targets]
    label_root = _multi_target_label_root(resolved_targets)

    def _on_change(changed: list[Path]) -> None:
        pages = _prepare_watch_content(
            changed,
            path_targets,
            pattern,
            working_directory=working_directory,
            label_root=label_root,
        )
        if not pages:
            print_info(MESSAGES.review.no_reviewable_files_changed)
            return

        print_info(f"Detected changes in {len(pages)} file(s). Running review...")
        _execute_path_review(
            path_targets=path_targets,
            pattern=pattern,
            working_directory=working_directory,
            summary=summary,
            clients=clients,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            full=full,
            in_runner=in_runner,
            override_pages=pages,
        )

    print_info(f"Watching {len(path_targets)} target(s)... Press Ctrl+C to stop.")
    watcher = DebouncedFileWatcher(
        path_targets,
        on_change=_on_change,
        debounce_ms=debounce_ms,
    )
    watcher.watch()


@app.command()
@dry_run_class("request-plan")
def path(
    targets: Annotated[
        list[Path] | None,
        typer.Argument(help=HELP.review.target_path),
    ] = None,
    pattern: Annotated[
        str,
        typer.Option("--pattern", "-g", help=HELP.options.pattern),
    ] = DEFAULT_MATCH_ALL_PATTERN,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    summary: Annotated[
        bool,
        typer.Option("--summary", "-s", help=HELP.review.summary),
    ] = False,
    full: Annotated[
        bool,
        typer.Option("--full", help=HELP.review.full_output),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-e", help=HELP.review.explain_review),
    ] = False,
    no_pre_analysis: Annotated[
        bool,
        typer.Option("--no-pre-analysis", help=HELP.review.no_pre_analysis),
    ] = False,
    pre_analysis_only: Annotated[
        bool,
        typer.Option("--pre-analysis-only", help=HELP.review.pre_analysis_only),
    ] = False,
    no_static_scan: Annotated[
        bool,
        typer.Option("--no-static-scan", help=HELP.review.no_static_scan),
    ] = False,
    static_scan_only: Annotated[
        bool,
        typer.Option("--static-scan-only", help=HELP.review.static_scan_only),
    ] = False,
    no_group_analysis: Annotated[
        bool,
        typer.Option("--no-group-analysis", help=HELP.review.no_group_analysis),
    ] = False,
    no_reporting: Annotated[
        bool,
        typer.Option("--no-reporting", help=HELP.review.no_reporting),
    ] = False,
    reporting_only: Annotated[
        bool,
        typer.Option("--reporting-only", help=HELP.review.reporting_only),
    ] = False,
    no_cache: Annotated[
        bool,
        typer.Option("--no-cache", help=HELP.review.no_cache),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.review.force_review),
    ] = False,
    append_cache: Annotated[
        bool,
        typer.Option("--append-cache", help=HELP.review.append_cache),
    ] = False,
    watch: Annotated[
        bool,
        typer.Option("--watch", "-w", help=HELP.options.watch),
    ] = False,
    debounce_ms: Annotated[
        int,
        typer.Option("--debounce-ms", help=HELP.options.debounce_ms),
    ] = 500,
    concurrency: Annotated[
        int | None,
        typer.Option("--concurrency", "-c", help=HELP.review.concurrency),
    ] = None,
    parallel: Annotated[
        bool,
        typer.Option("--parallel/--no-parallel", help=HELP.review.parallel),
    ] = True,
    logfire: Annotated[
        bool | None,
        typer.Option("--logfire/--no-logfire", help=HELP.review.logfire),
    ] = None,
) -> None:
    """Review source files directly (no git required)."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("review")
        return
    set_dry_run(dry_run)
    if (dry_run or is_dry_run()) and not summary:
        render_request_plan(
            "Plan for review path",
            plan_review_path(targets=targets, pattern=pattern),
        )
        return
    settings = load_settings()
    _init_logfire_if_enabled(logfire, settings)
    stage_flags = resolve_stage_flags(
        no_pre_analysis=no_pre_analysis,
        pre_analysis_only=pre_analysis_only,
        no_static_scan=no_static_scan,
        static_scan_only=static_scan_only,
        no_group_analysis=no_group_analysis,
        no_reporting=no_reporting,
        reporting_only=reporting_only,
    )
    try:
        clients = (
            _make_review_clients(
                settings,
                cache_enabled=False if (no_cache or force) else None,
                append_cache=append_cache,
            )
            if stage_flags.needs_model()
            else ReviewClients()
        )
    except ConfigurationError as exc:
        print_error(f"Configuration error: {exc.message} ({exc.key})", prefix=False)
        raise typer.Exit(1) from exc
    # The one read of the working directory: every target and boundary comes from it (#2098).
    working_directory = Path.cwd().resolve()
    path_targets = targets or [DEFAULT_CURRENT_PATH]

    if watch:
        _run_path_watcher(
            path_targets=path_targets,
            pattern=pattern,
            working_directory=working_directory,
            debounce_ms=debounce_ms,
            summary=summary,
            clients=clients,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            full=full,
            in_runner=settings.roadmap.implement.in_runner,
        )
        return

    _execute_path_review(
        path_targets=path_targets,
        pattern=pattern,
        working_directory=working_directory,
        summary=summary,
        clients=clients,
        stage_flags=stage_flags,
        concurrency=concurrency,
        parallel=parallel,
        full=full,
        in_runner=settings.roadmap.implement.in_runner,
    )


# =============================================================================
# Command: devops review branch
# =============================================================================


@app.command()
@dry_run_class("request-plan")
def branch(
    branch_name: Annotated[
        str | None,
        typer.Argument(help=HELP.review.target_branch),
    ] = None,
    base: Annotated[
        str,
        typer.Option("--base", "-b", help=HELP.options.base_branch),
    ] = CONST_GIT_MAIN_BRANCH,
    repo_path: Annotated[
        Path,
        typer.Option("--repo", help=HELP.options.repo),
    ] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    summary: Annotated[
        bool,
        typer.Option("--summary", "-s", help=HELP.review.summary),
    ] = False,
    full: Annotated[
        bool,
        typer.Option("--full", help=HELP.review.full_output),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-e", help=HELP.review.explain_review),
    ] = False,
    no_pre_analysis: Annotated[
        bool,
        typer.Option("--no-pre-analysis", help=HELP.review.no_pre_analysis),
    ] = False,
    pre_analysis_only: Annotated[
        bool,
        typer.Option("--pre-analysis-only", help=HELP.review.pre_analysis_only),
    ] = False,
    no_static_scan: Annotated[
        bool,
        typer.Option("--no-static-scan", help=HELP.review.no_static_scan),
    ] = False,
    static_scan_only: Annotated[
        bool,
        typer.Option("--static-scan-only", help=HELP.review.static_scan_only),
    ] = False,
    no_group_analysis: Annotated[
        bool,
        typer.Option("--no-group-analysis", help=HELP.review.no_group_analysis),
    ] = False,
    no_reporting: Annotated[
        bool,
        typer.Option("--no-reporting", help=HELP.review.no_reporting),
    ] = False,
    reporting_only: Annotated[
        bool,
        typer.Option("--reporting-only", help=HELP.review.reporting_only),
    ] = False,
    no_cache: Annotated[
        bool,
        typer.Option("--no-cache", help=HELP.review.no_cache),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.review.force_review),
    ] = False,
    append_cache: Annotated[
        bool,
        typer.Option("--append-cache", help=HELP.review.append_cache),
    ] = False,
    concurrency: Annotated[
        int | None,
        typer.Option("--concurrency", "-c", help=HELP.review.concurrency),
    ] = None,
    parallel: Annotated[
        bool,
        typer.Option("--parallel/--no-parallel", help=HELP.review.parallel),
    ] = True,
    logfire: Annotated[
        bool | None,
        typer.Option("--logfire/--no-logfire", help=HELP.review.logfire),
    ] = None,
) -> None:
    """Review a git branch diff."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("review")
        return
    set_dry_run(dry_run)
    if (dry_run or is_dry_run()) and not summary:
        render_request_plan(
            "Plan for review branch",
            plan_review_branch(branch=branch_name, base=base),
        )
        return
    settings = load_settings()
    _init_logfire_if_enabled(logfire, settings)
    stage_flags = resolve_stage_flags(
        no_pre_analysis=no_pre_analysis,
        pre_analysis_only=pre_analysis_only,
        no_static_scan=no_static_scan,
        static_scan_only=static_scan_only,
        no_group_analysis=no_group_analysis,
        no_reporting=no_reporting,
        reporting_only=reporting_only,
    )
    try:
        clients = (
            _make_review_clients(
                settings,
                cache_enabled=False if (no_cache or force) else None,
                append_cache=append_cache,
            )
            if stage_flags.needs_model()
            else ReviewClients()
        )
    except ConfigurationError as exc:
        print_error(f"Configuration error: {exc.message} ({exc.key})", prefix=False)
        raise typer.Exit(1) from exc
    # The one read of the working directory: the repository and the boundary come from it (#2098).
    working_directory = Path.cwd().resolve()
    repo_path = (working_directory / repo_path).resolve()
    pages, title, target_ref, base_revision = prepare_branch_content(
        branch_name, base, repo_path, working_directory=working_directory
    )
    session_id = new_session_name()
    if base_revision is None or getattr(base_revision, "read_head", None) is None:
        print_info("Scanning in place (uncommitted work)...", prefix=False)
        execute_review_workflow(
            pages,
            title,
            summary,
            clients,
            target_type="branch",
            target_ref=target_ref,
            target_dir=repo_path,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            base_revision=base_revision,
            full_output=full,
            session_id=session_id,
            in_runner=settings.roadmap.implement.in_runner,
        )
        return

    from devops_cli.git.worktree import review_worktrees_context

    with review_worktrees_context(
        repo_path,
        commit_rev=target_ref,
        base_rev=getattr(base_revision, "revision", None),
        session_id=session_id,
    ) as rw:
        execute_review_workflow(
            pages,
            title,
            summary,
            clients,
            target_type="branch",
            target_ref=target_ref,
            target_dir=rw.commit_worktree or repo_path,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            base_revision=base_revision,
            full_output=full,
            session_id=session_id,
            partial_context=rw.partial_context,
            in_runner=settings.roadmap.implement.in_runner,
        )


# =============================================================================
# Command: devops review pr
# =============================================================================


def _run_pr_review_workflow(
    pages: list[str],
    title: str,
    number: int,
    head_dir: Path,
    base_revision: BaseRevision | None,
    summary: bool,
    clients: ReviewClients,
    stage_flags: Any,
    concurrency: int | None,
    parallel: bool,
    full: bool,
    session_id: str,
    repo_arg: str | None = None,
    *,
    checkout: Path,
    in_runner: bool,
) -> list[ReviewResult | str]:
    """Execute PR review workflow, using detached worktree if available, else partial context.

    `checkout` is the local checkout of the PR's repository, which the command gives. The base
    worktree is at the merge base that `base_revision` names, which the fetch of the PR head
    brings (#5346)."""
    from devops_cli.core.repo import get_repo_origin_name
    from devops_cli.git.worktree import fetch_pr_head, review_worktrees_context

    local_repo = get_repo_origin_name(checkout)
    if repo_arg is not None and local_repo is not None and repo_arg != local_repo:
        pr_commit = None
    else:
        pr_commit = fetch_pr_head(checkout, number)
    if pr_commit is None:
        print_warning(
            f"PR head unavailable from refs/pull/{number}/head; marked partial context",
            prefix=False,
        )
        return execute_review_workflow(
            pages,
            title,
            summary,
            clients,
            target_type="pr",
            target_ref=str(number),
            target_dir=head_dir,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            base_revision=base_revision,
            full_output=full,
            session_id=session_id,
            partial_context=True,
            in_runner=in_runner,
            repo=repo_arg or local_repo,
        )

    with review_worktrees_context(
        checkout,
        commit_rev=pr_commit,
        base_rev=base_revision.revision if base_revision is not None else None,
        session_id=session_id,
    ) as rw:
        return execute_review_workflow(
            pages,
            title,
            summary,
            clients,
            target_type="pr",
            target_ref=str(number),
            target_dir=rw.commit_worktree or head_dir,
            stage_flags=stage_flags,
            concurrency=concurrency,
            parallel=parallel,
            base_revision=base_revision,
            full_output=full,
            session_id=session_id,
            partial_context=rw.partial_context,
            in_runner=in_runner,
            repo=repo_arg or local_repo,
        )


@app.command()
@dry_run_class("request-plan")
def pr(
    number: Annotated[int, typer.Argument(help=HELP.review.pr_number)],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-r", help=HELP.pr.target_repo),
    ] = None,
    post_comment: Annotated[
        bool,
        typer.Option("--post", help=HELP.review.post_pr),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
    summary: Annotated[
        bool,
        typer.Option("--summary", "-s", help=HELP.review.summary),
    ] = False,
    full: Annotated[
        bool,
        typer.Option("--full", help=HELP.review.full_output),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-e", help=HELP.review.explain_review),
    ] = False,
    no_pre_analysis: Annotated[
        bool,
        typer.Option("--no-pre-analysis", help=HELP.review.no_pre_analysis),
    ] = False,
    pre_analysis_only: Annotated[
        bool,
        typer.Option("--pre-analysis-only", help=HELP.review.pre_analysis_only),
    ] = False,
    no_static_scan: Annotated[
        bool,
        typer.Option("--no-static-scan", help=HELP.review.no_static_scan),
    ] = False,
    static_scan_only: Annotated[
        bool,
        typer.Option("--static-scan-only", help=HELP.review.static_scan_only),
    ] = False,
    no_group_analysis: Annotated[
        bool,
        typer.Option("--no-group-analysis", help=HELP.review.no_group_analysis),
    ] = False,
    no_reporting: Annotated[
        bool,
        typer.Option("--no-reporting", help=HELP.review.no_reporting),
    ] = False,
    reporting_only: Annotated[
        bool,
        typer.Option("--reporting-only", help=HELP.review.reporting_only),
    ] = False,
    no_cache: Annotated[
        bool,
        typer.Option("--no-cache", help=HELP.review.no_cache),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.review.force_review),
    ] = False,
    append_cache: Annotated[
        bool,
        typer.Option("--append-cache", help=HELP.review.append_cache),
    ] = False,
    concurrency: Annotated[
        int | None,
        typer.Option("--concurrency", "-c", help=HELP.review.concurrency),
    ] = None,
    parallel: Annotated[
        bool,
        typer.Option("--parallel/--no-parallel", help=HELP.review.parallel),
    ] = True,
    logfire: Annotated[
        bool | None,
        typer.Option("--logfire/--no-logfire", help=HELP.review.logfire),
    ] = None,
) -> None:
    """Review a GitHub pull request."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("review")
        return
    set_dry_run(dry_run)
    if dry_run or is_dry_run():
        notes = [f"Would post PR comment on #{number}"] if post_comment else ()
        render_request_plan(
            "Plan for review pr",
            plan_review_pr(number=number, repo=repo, post_comment=post_comment),
            notes=notes,
        )
        return
    settings = load_settings()
    _init_logfire_if_enabled(logfire, settings)
    stage_flags = resolve_stage_flags(
        no_pre_analysis=no_pre_analysis,
        pre_analysis_only=pre_analysis_only,
        no_static_scan=no_static_scan,
        static_scan_only=static_scan_only,
        no_group_analysis=no_group_analysis,
        no_reporting=no_reporting,
        reporting_only=reporting_only,
    )
    from devops_cli.github.session import get_github_session

    get_github_session()

    try:
        clients = (
            _make_review_clients(
                settings,
                cache_enabled=False if (no_cache or force) else None,
                append_cache=append_cache,
            )
            if stage_flags.needs_model()
            else ReviewClients()
        )
    except ConfigurationError as exc:
        print_error(f"Configuration error: {exc.message} ({exc.key})", prefix=False)
        raise typer.Exit(1) from exc
    # The review reads the PR head's files, not the local checkout's version of them.
    session_id = new_session_name()
    # The one read of the working directory: the root of the local checkout of the PR's
    # repository (#2098, #2127).
    checkout = find_repo_root(Path.cwd())
    with tempfile.TemporaryDirectory(prefix=f"devops-review-pr-{number}-") as head_parent:
        head_dir = Path(head_parent)
        pages, title, pull, repo_name, base_revision = _prepare_pr_content(
            number, repo, checkout=checkout, head_dir=head_dir
        )
        reviews = _run_pr_review_workflow(
            pages,
            title,
            number,
            head_dir,
            base_revision,
            summary,
            clients,
            stage_flags,
            concurrency,
            parallel,
            full,
            session_id,
            repo_arg=repo,
            checkout=checkout,
            in_runner=settings.roadmap.implement.in_runner,
        )

    if post_comment and reviews:
        from devops_cli.ai.review.runner import post_pr_review_comment

        post_pr_review_comment(
            reviews=reviews,
            pages=pages,
            head_dir=head_dir,
            repo_name=repo_name,
            number=number,
            base_revision=base_revision,
            head_sha=pull.head.sha,
        )


# =============================================================================
# Command: devops review findings
# =============================================================================


def _render_finding_badge(status: str) -> str:
    """Format finding verification status badge."""
    st = status.upper()
    if st == "VERIFIED":
        return "[status.ok]✓ VERIFIED[/status.ok]"
    if st == "INVALIDATED":
        return "[status.error]✗ INVALIDATED[/status.error]"
    if st == "MITIGATED":
        return "[accent]~ MITIGATED[/accent]"
    return f"[status.warn]? {status}[/status.warn]"


def _build_finding_panel_lines(f: Any) -> list[str]:
    """Format rich text lines for an individual finding panel."""
    producer = (
        getattr(f, "producer", "") or getattr(f, "persona_title", None) or getattr(f, "persona", "")
    )
    producer_badge = (
        f"  |  [bold]Producer:[/bold] [accent]{escape_text(producer)}[/accent]" if producer else ""
    )
    lines = [
        f"[bold]Location:[/bold] [accent]{escape_text(f.location)}[/accent]{producer_badge}",
    ]
    state = getattr(f, "state", None)
    if state:
        confirmed_by = getattr(f, "confirmed_by", None)
        state_str = f"{state} (by {confirmed_by})" if confirmed_by else str(state)
        lines.append(f"[bold]State:[/bold] [status.warn]{escape_text(state_str)}[/status.warn]")
    if f.description:
        clean_desc = escape_text(format_clean_text_field(f.description).strip())
        lines.extend(["", "[bold]Description:[/bold]", clean_desc])
    if f.fix:
        clean_fix = escape_text(format_clean_text_field(f.fix).strip())
        lines.extend(["", "[bold]Suggested Fix:[/bold]", clean_fix])
    if f.invalidation_reason:
        clean_inv = escape_text(f.invalidation_reason.strip())
        lines.extend(
            ["", f"[bold][status.warn]Invalidation Reason:[/status.warn][/bold] {clean_inv}"]
        )
    if f.references:
        refs_list = f.references if isinstance(f.references, list) else [str(f.references)]
        lines.extend(["", f"[muted]References: {escape_text(', '.join(refs_list))}[/muted]"])
    return lines


_STATUS_COLORS = {"VERIFIED": "status.ok", "INVALIDATED": "status.error", "MITIGATED": "accent"}
_VERDICT_STATUSES = frozenset({"VERIFIED", "INVALIDATED", "MITIGATED", "UNVERIFIED"})


def _listed_status(
    status_filter: str | None, unverified: bool, invalidated: bool, verified: bool, mitigated: bool
) -> str | None:
    """The status `review findings` keeps; a status flag wins over `--status`."""
    flags = (
        (unverified, "UNVERIFIED"),
        (invalidated, "INVALIDATED"),
        (verified, "VERIFIED"),
        (mitigated, "MITIGATED"),
    )
    return next((st for on, st in flags if on), status_filter.upper() if status_filter else None)


def _listed_findings(
    findings: list[SavedFinding], status: str | None, severities: list[str]
) -> list[tuple[int, SavedFinding]]:
    """Each finding with `status`, when given, and one of `severities`, spelled as a review
    accepts them (`informational` is INFO), under its number: its place in the file."""
    wanted = {severity_named(s) or s.upper() for s in severities}
    return [
        (number, f)
        for number, f in enumerate(findings, 1)
        if (status is None or f.status == status) and (not wanted or f.severity.upper() in wanted)
    ]


def _finding_row(number: int, f: SavedFinding) -> list[str]:
    """A finding's `devops review findings` table cells, its text escaped."""
    color = _STATUS_COLORS.get(f.status)
    st_fmt = f"[{color}]{f.status}[/{color}]" if color else "[status.warn]UNVERIFIED[/status.warn]"
    by = f.verified_by or ""
    reason = f.invalidation_reason or ""
    info = f"{by}: {reason}".strip(": ") if (by or reason) else "—"
    conf_str = f"{f.confidence_score:.2f}" if f.confidence_score is not None else "N/A"
    producer = getattr(f, "producer", "") or getattr(f, "persona", "")
    return [
        str(number),
        escape_text(producer),
        escape_text(f.severity),
        conf_str,
        escape_text(f.location),
        escape_text(f.title),
        st_fmt,
        escape_text(info),
    ]


def _print_finding_details(numbered: Sequence[tuple[int, SavedFinding]], noun: str) -> None:
    for number, f in numbered:
        sev_upper = f.severity.upper()
        sev_color = SEV_COLOR_MAP.get(sev_upper, "sev.info")
        st_badge = _render_finding_badge(f.status)
        title_header = f"[{sev_color} bold]{noun} #{number}: [{sev_upper}] {escape_text(f.title)}[/{sev_color} bold]  {st_badge}"
        print_panel(
            "\n".join(_build_finding_panel_lines(f)),
            title=title_header,
            border_style=sev_color,
        )


def _resolve_findings_repo_and_prefix(
    target_session: str | None,
) -> tuple[Any | None, str]:
    """Resolve the checkout's `RepoRef` (if any) and store session prefix for findings reads."""
    from devops_cli.core.repo import get_repo_origin_name
    from devops_cli.github.repo_ref import RepoRef, is_name_segment
    from devops_cli.store.kinds import resolve_session_target
    from devops_cli.store.sessions import session_store_prefix

    checkout_root = find_repo_root(Path.cwd())
    origin_name = get_repo_origin_name(checkout_root)
    repo_ref: RepoRef | None = None
    if origin_name:
        try:
            repo_ref = RepoRef(origin_name)
        except ValidationError:
            repo_ref = None
    base_prefix = resolve_session_target().prefix
    if repo_ref is not None and target_session and is_name_segment(target_session):
        store_prefix = session_store_prefix(repo_ref, target_session, prefix=base_prefix)
    else:
        owner_repo = repo_ref.key if repo_ref is not None else "<owner>/<repo>"
        store_prefix = f"{base_prefix}{owner_repo}/{target_session or '<session-id>'}/"
    return repo_ref, store_prefix


def _load_findings_payload(
    *,
    target_session: str | None,
    file_name: str,
    dry_run_requested: bool,
) -> tuple[str, ReviewSessionPayload] | None:
    """Load findings from a local session first, then from the `cache` store prefix."""
    session_dir = _find_session_dir(target_session)
    if session_dir is not None:
        source = session_dir / file_name
        if not source.exists():
            print_warning(f"No {file_name} in session {session_dir.name}", prefix=False)
            return None
        return session_dir.name, load_session_payload(source)

    repo_ref, store_prefix = _resolve_findings_repo_and_prefix(target_session)
    if dry_run_requested:
        render_request_plan(
            "Plan for review findings",
            plan_review_findings(target_session, file_name=file_name, repo=repo_ref),
        )
        return None

    from devops_cli.github.repo_ref import is_name_segment
    from devops_cli.store.sessions import read_review_session_file

    if repo_ref is not None and target_session and is_name_segment(target_session):
        stored = read_review_session_file(file_name, repo=repo_ref, session_id=target_session)
        if stored is not None:
            return target_session, load_session_payload_text(
                stored.decode("utf-8"), source_name=f"{store_prefix}{file_name}"
            )

    reviews_dir = ReviewSessionStore.root()
    print_warning(
        MESSAGES.review.no_review_sessions_found.format(
            reviews_dir=reviews_dir,
            store_prefix=store_prefix,
        ),
        prefix=False,
    )
    return None


@app.command("findings")
@dry_run_class("request-plan")
def list_findings(
    session: Annotated[
        str | None,
        typer.Argument(help=HELP.review.session),
    ] = None,
    session_opt: Annotated[
        str | None,
        typer.Option("--session", "-s", help=HELP.review.session),
    ] = None,
    status_filter: Annotated[
        str | None,
        typer.Option("--status", help=HELP.review.status_filter),
    ] = None,
    unverified: Annotated[bool, typer.Option("--unverified", help=HELP.review.unverified)] = False,
    invalidated: Annotated[
        bool, typer.Option("--invalidated", help=HELP.review.invalidated)
    ] = False,
    verified: Annotated[bool, typer.Option("--verified", help=HELP.review.verified)] = False,
    mitigated: Annotated[
        bool, typer.Option("--mitigated", help="Filter findings by MITIGATED status")
    ] = False,
    candidates: Annotated[bool, typer.Option("--candidates", help=HELP.review.candidates)] = False,
    severities: Annotated[
        list[str] | None,
        typer.Option("--severity", help=HELP.review.severity_filter),
    ] = None,
    details: Annotated[
        bool,
        typer.Option("--details", "-d", help=HELP.review.details),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect structured findings for a review session.

    Each finding keeps its number, its place in findings.json, whatever filter the list
    applies, and `devops review verify --index` takes that number. With `--candidates` the list
    is candidates.json: every finding the review raised, the ones verification invalidated
    included, numbered for `devops review verify --candidate`.
    """

    target_session = session or session_opt
    file_name = CONST_REVIEW_CANDIDATES_FILENAME if candidates else CONST_REVIEW_FINDINGS_FILENAME
    loaded = _load_findings_payload(
        target_session=target_session,
        file_name=file_name,
        dry_run_requested=dry_run or is_dry_run(),
    )
    if loaded is None:
        return
    session_title, payload = loaded
    target_status = _listed_status(status_filter, unverified, invalidated, verified, mitigated)
    # Each keeps its place in the file whatever the filter, the number `verify` takes.
    numbered = _listed_findings(payload.findings, target_status, severities or [])
    noun = "Candidate" if candidates else "Finding"
    print_table(
        title=f"{noun}s: {session_title}",
        columns=[
            ("#", "right"),
            ("Producer", "accent"),
            ("Sev", "bold"),
            ("Conf", "right"),
            "Location",
            "Title",
            "Status",
            "Verified By / Reason",
        ],
        rows=[_finding_row(number, f) for number, f in numbered],
    )
    if details:
        _print_finding_details(numbered, noun)


# =============================================================================
# Command: devops review verify
# =============================================================================


def _require_session_dir(target_session: str | None) -> Path:
    session_dir = _find_session_dir(target_session)
    if not session_dir:
        print_error(MESSAGES.review.session_not_found.format(session=target_session), prefix=False)
        raise typer.Exit(1)
    return session_dir


def _read_session_file(session_dir: Path, file_name: str) -> tuple[Path, ReviewSessionPayload]:
    path = session_dir / file_name
    if not path.is_file():
        print_error(f"No {file_name} in {session_dir}", prefix=False)
        raise typer.Exit(1)
    return path, load_session_payload(path)


def _require_findings(payload: ReviewSessionPayload) -> None:
    if not payload.findings:
        print_warning(MESSAGES.review.no_findings_to_update, prefix=False)
        raise typer.Exit(0)


def _judge_reported(
    session_dir: Path, index: int | None, title_pattern: str | None, verdict: Verdict
) -> str:
    """Record the verdict on a finding in findings.json, named by number or title, and on the
    candidates in candidates.json it reports."""
    with adjudicating(session_dir):
        findings_file, payload = _read_session_file(session_dir, CONST_REVIEW_FINDINGS_FILENAME)
        _require_findings(payload)
        files = [(findings_file, payload)]
        candidates = None
        if (session_dir / CONST_REVIEW_CANDIDATES_FILENAME).is_file():
            candidates_file, candidates = _read_session_file(
                session_dir, CONST_REVIEW_CANDIDATES_FILENAME
            )
            files.append((candidates_file, candidates))
        number = (
            index if index is not None else number_by_title(payload.findings, title_pattern or "")
        )
        judge_reported(payload, candidates, number, verdict)
        write_session_files(files)
    return MESSAGES.review.updated_finding_status.format(index=number, status=verdict.status)


def _judge_candidate(session_dir: Path, number: int, verdict: Verdict) -> str:
    """Record the verdict on a candidate, moving it into findings.json when it is reported."""
    with adjudicating(session_dir):
        candidates_file, candidates = _read_session_file(
            session_dir, CONST_REVIEW_CANDIDATES_FILENAME
        )
        _require_findings(candidates)
        findings_file, reported = _read_session_file(session_dir, CONST_REVIEW_FINDINGS_FILENAME)
        moved = judge_candidate(candidates, reported, number, verdict)
        write_session_files([(candidates_file, candidates), (findings_file, reported)])
    done = MESSAGES.review.updated_candidate_status.format(index=number, status=verdict.status)
    if not moved:
        return done
    added = MESSAGES.review.candidate_moved.format(index=number, number=len(reported.findings))
    return f"{done}\n{added}"


@app.command("verify")
@dry_run_class("no-external-request")
def verify_finding(
    session: Annotated[
        str | None,
        typer.Argument(help=HELP.review.session),
    ] = None,
    session_opt: Annotated[
        str | None,
        typer.Option("--session", "-s", help=HELP.review.session),
    ] = None,
    index: Annotated[
        int | None,
        typer.Option("--index", "-i", help=HELP.review.finding_index),
    ] = None,
    title_pattern: Annotated[
        str | None,
        typer.Option("--title", "-t", help=HELP.review.title_match),
    ] = None,
    candidate: Annotated[
        int | None,
        typer.Option("--candidate", help=HELP.review.candidate_index),
    ] = None,
    *,
    status: Annotated[
        str,
        typer.Option("--status", help=HELP.review.status_target),
    ],
    reason: Annotated[
        str,
        typer.Option("--reason", "-r", help=HELP.review.reason),
    ] = "",
) -> None:
    """Record a person's verdict on a review finding or candidate.

    Name one finding: `--index` takes the number `devops review findings` shows, `--title` a
    substring of exactly one title, and `--candidate` the number `review findings --candidates`
    shows. There is no default verdict, so `--status` is required. A candidate given VERIFIED
    or MITIGATED moves into findings.json, unless findings.json already reports its defect under
    another title: give that finding the verdict instead.

    A verdict on a finding in findings.json is recorded on the candidate it reports too, and a
    verdict on a candidate on its copy in findings.json, so both lists agree. When that copy also
    reports another candidate of the same persona, title, location and description, give the
    verdict to the copy with `--index`. Verdicts given on one session at once take turns.

    The verdict is a label on the session's files and ranks review history; later reviews do not
    learn from it. To stop a false positive coming back, add a `[[suppressions]]` entry with a
    reason and an expiry to `.devops/review.toml`.
    """
    new_status = status.upper().strip()
    if new_status not in _VERDICT_STATUSES:
        print_error(MESSAGES.review.invalid_status_choices, prefix=False)
        raise typer.Exit(1)
    if [index, title_pattern, candidate].count(None) != 2:
        print_error(MESSAGES.review.specify_one_finding, prefix=False)
        raise typer.Exit(1)

    session_dir = _require_session_dir(session or session_opt)
    verdict = Verdict(new_status, reason)
    try:
        done = (
            _judge_candidate(session_dir, candidate, verdict)
            if candidate is not None
            else _judge_reported(session_dir, index, title_pattern, verdict)
        )
    except ValidationError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from None
    except (AssertionError, ValueError) as exc:
        print_error(f"Cannot update finding: verdict invariants violated: {exc}", prefix=False)
        raise typer.Exit(1) from None
    except OSError as exc:
        print_error(MESSAGES.review.session_write_failed.format(error=exc), prefix=False)
        raise typer.Exit(1) from None
    print_success(done)


# =============================================================================
# Command: devops review intake
# =============================================================================


def _intake_target(repo: str | None, checkout: Path) -> str:
    """The repository the hand-off files in: `--repo`, or the origin of the checkout."""
    from devops_cli.core.repo import get_repo_origin_name

    target = repo or get_repo_origin_name(checkout)
    if not target or "/" not in target:
        print_error(MESSAGES.review.hand_off_no_repo, prefix=False)
        raise typer.Exit(1)
    return target


def _render_hand_off_dry_run(hand_off: HandOff, repo: str) -> None:
    from devops_cli.output import write_stdout
    from devops_cli.roadmap.request_plan import render_dry_run

    texts = MESSAGES.review
    titles = [f"  {n}. {c.title}" for n, c in enumerate(hand_off.candidates, start=1)]
    heading = texts.hand_off_dry_run_candidates.format(count=len(hand_off.candidates))
    write_stdout("\n".join([heading, *titles, ""]) + "\n")
    notes = [texts.hand_off_dry_run_note]
    render_dry_run("review intake", repo, hand_off.requests, hand_off.writes, notes=notes)


def _run_hand_off(hand_off: HandOff, repo: str, meter: SpendMeter, *, confirm: bool) -> None:
    """Hand the candidates to intake and print the report; a confirmed run that skipped a
    candidate exits 1."""
    from devops_cli.output import write_stdout
    from devops_cli.review.handoff import run_hand_off
    from devops_cli.roadmap.intake.intake_model import build_intake_model
    from devops_cli.roadmap.stores import store as roadmap_store

    store = roadmap_store.get_roadmap_store(repo)
    model = build_intake_model()
    report = run_hand_off(
        hand_off, repo=repo, store=store, model=model, confirm=confirm, meter=meter
    )
    write_stdout(report.render(confirm=confirm))
    if confirm and report.skipped:
        raise typer.Exit(1)


@app.command("intake", help=HELP.review.intake_cmd)
@dry_run_class("request-plan")
def intake(
    session: Annotated[str | None, typer.Argument(help=HELP.review.session)] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.review.intake_repo)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.review.intake_dry_run)] = False,
    plan_only: Annotated[bool, typer.Option("--plan", help=HELP.review.intake_plan)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.review.intake_confirm)] = False,
) -> None:
    """Hand the qualifying findings of a session on merged code to roadmap intake.

    The session is on merged code when it reviewed a path in a clean tree at a commit that
    `origin/main` of this checkout holds. A finding qualifies when admission gave it a
    fingerprint v2 and no verdict invalidated or mitigated it. A finding that an issue already
    carries is left out. `--dry-run` makes no request; `--plan`, the default, reads GitHub and
    calls the model for each candidate, and writes nothing; `--confirm` files and places each.
    """
    if sum((dry_run, plan_only, confirm)) > 1:
        modes = "--dry-run, --plan and --confirm"
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes=modes), prefix=False)
        raise typer.Exit(1)
    from devops_cli.core.repo import nearest_checkout
    from devops_cli.review.handoff import prepare_hand_off
    from devops_cli.roadmap.intake.intake_requests import SpendMeter

    session_dir = _require_session_dir(session)
    checkout = nearest_checkout(Path.cwd().resolve())
    if checkout is None:
        print_error(MESSAGES.review.hand_off_no_checkout, prefix=False)
        raise typer.Exit(1)
    target = _intake_target(repo, checkout)
    planned = dry_run or is_dry_run()
    # Counts from here what the run spends: the issue search, then intake's requests.
    meter = SpendMeter()
    hand_off = prepare_hand_off(session_dir, checkout, repo=target, dry_run=planned)
    texts = MESSAGES.review
    if not hand_off.qualifying:
        print_info(texts.hand_off_none.format(session=hand_off.session), prefix=False)
        return
    if planned:
        _render_hand_off_dry_run(hand_off, target)
        return
    if hand_off.settled:
        print_info(texts.hand_off_settled.format(count=hand_off.settled), prefix=False)
    if not hand_off.candidates:
        done = texts.hand_off_all_filed.format(count=hand_off.qualifying, session=hand_off.session)
        print_info(done, prefix=False)
        return
    _run_hand_off(hand_off, target, meter, confirm=confirm)


# =============================================================================
# Command: devops review stats
# =============================================================================


def _render_status_breakdown_table(by_status: dict[str, int], total_findings: int) -> None:
    """Render findings status distribution table."""
    status_rows = []
    for st, count in by_status.items():
        pct = (count / total_findings * 100) if total_findings else 0.0
        status_rows.append([st, str(count), f"{pct:.1f}%"])

    print_table(
        title="Finding Status Breakdown",
        columns=[("Status", "accent"), ("Count", "right"), ("Percentage", "right")],
        rows=status_rows,
    )


def _render_producer_stats_table(
    by_producer_total: dict[str, int], by_producer_invalidated: dict[str, int]
) -> None:
    """Render per-producer false-positive rate table."""
    if not by_producer_total:
        return
    producer_rows = []
    for producer, count in by_producer_total.items():
        inval = by_producer_invalidated.get(producer, 0)
        rate = (inval / count * 100) if count else 0.0
        producer_rows.append([producer, str(count), str(inval), f"{rate:.1f}%"])

    print_table(
        title="Producer False Positive Rate (Invalidated)",
        columns=[
            ("Producer", "accent"),
            ("Total Findings", "right"),
            ("Invalidated", "right"),
            ("False-Positive Rate", "right"),
        ],
        rows=producer_rows,
    )


def _render_category_stats_table(category_metrics: dict[str, Any]) -> None:
    """Render per-category false-positive rate table across historical review runs."""
    if not category_metrics:
        return
    cat_rows = []
    for cat, metric in category_metrics.items():
        cat_rows.append(
            [
                cat,
                str(metric.total),
                str(metric.invalidated),
                str(metric.verified),
                f"{metric.false_positive_rate:.1f}%",
            ]
        )

    print_table(
        title="Category False Positive Rate (Invalidated)",
        columns=[
            ("Category", "accent"),
            ("Total Findings", "right"),
            ("Invalidated", "right"),
            ("Verified", "right"),
            ("False-Positive Rate", "right"),
        ],
        rows=cat_rows,
    )


@app.command("stats")
@dry_run_class("no-external-request")
def review_stats(
    reviews_dir: Annotated[
        Path | None,
        typer.Option("--reviews-dir", help=HELP.review.reviews_dir),
    ] = None,
) -> None:
    """Compute and display review accuracy statistics across saved sessions."""
    r_dir = reviews_dir or ReviewSessionStore.root()
    if not r_dir.exists():
        print_warning(MESSAGES.review.no_review_dir_found, prefix=False)
        raise typer.Exit(0)

    # Each subject counts once. Findings come from findings.json: the reported findings, with
    # the verdicts `devops review verify` gave them, and the candidates a VERIFIED or MITIGATED
    # verdict moved there. A verdict on a candidate kept out of findings.json ranks its session
    # in history, but these figures do not count the candidate.
    history = load_review_history(r_dir)
    if not history.sessions:
        print_warning(MESSAGES.review.no_saved_sessions, prefix=False)
        raise typer.Exit(0)

    from devops_cli.ai.review.history import tally_findings

    findings = [f for session in history.counted for f in session.findings]
    by_status, by_producer_total, by_producer_invalidated = tally_findings(findings)

    print_section(" AI Code Review Accuracy & Verification Stats ", style="accent")
    print_info(
        MESSAGES.review.sessions_counted.format(
            total=len(history.sessions),
            counted=len(history.counted),
            repeats=history.repeats,
            target_only=history.target_only,
            unkeyed=history.unkeyed,
        ),
        prefix=False,
    )
    print_info(MESSAGES.review.total_findings_count.format(count=len(findings)), prefix=False)

    _render_status_breakdown_table(by_status, len(findings))
    _render_producer_stats_table(by_producer_total, by_producer_invalidated)

    from devops_cli.ai.review.category_metrics import compute_category_metrics
    from devops_cli.review.precision import format_precision_line, review_precision

    category_metrics = compute_category_metrics(findings)
    _render_category_stats_table(category_metrics)
    print_info(format_precision_line(review_precision(findings)), prefix=False)


# =============================================================================
# Command: devops review benchmark
# =============================================================================


def _backend_host(served_by: str) -> str:
    """Shorten a serving backend's API base to its host, and an in-cluster host to its pod or service.

    The host never holds userinfo, and a value that names no server shows as `unknown`.
    """
    import dns.exception
    import dns.name

    from devops_cli.ai.client.models import served_by_authority

    authority = served_by_authority(served_by)
    if authority is None:
        return CONST_AI_BACKEND_HOST_UNKNOWN
    host = authority.host
    try:
        h_name = dns.name.from_text(host)
        if h_name.is_subdomain(dns.name.from_text("svc.cluster.local")):
            return h_name.labels[0].decode("ascii", errors="replace")
    except dns.exception.DNSException, ValueError, AttributeError:
        pass
    return host


def _busy_shares(stage: StageSummary) -> str:
    """Each backend's share of the stage it spent serving calls, busiest first, with its peak."""
    shares = sorted(stage.backend_busy_share.items(), key=lambda item: -item[1])
    return ", ".join(
        f"{_backend_host(backend)} {share:.0%} ×{stage.backend_peak_concurrency.get(backend, 0)}"
        for backend, share in shares
    )


def _render_benchmark(summary: BenchmarkSummary, saved: Path) -> None:
    """Show the median review and the median of each stage."""
    per_candidate = summary.median_seconds_per_candidate
    print_section(" Review Benchmark ", style="accent")
    median = format_duration(summary.median_wall_seconds)
    print_info(
        f"[bold]{summary.runs} run(s)[/bold] over {escape_text(summary.target)} "
        f"({summary.files} files, corpus {summary.corpus_digest}): median {median}, "
        f"{summary.median_llm_calls:g} LLM calls, {summary.median_candidate_findings:g} candidate "
        f"and {summary.median_reported_findings:g} reported findings"
        + (f", {per_candidate:.1f}s per candidate" if per_candidate else ""),
        prefix=False,
    )
    if summary.static_analyzers:
        analyzers = ", ".join(
            f"{name} {' / '.join(states)}" for name, states in summary.static_analyzers.items()
        )
        print_info(f"Static analyzers: {escape_text(analyzers)}", prefix=False)
    rows = [
        [
            stage.name,
            f"{stage.median_wall_seconds:.1f}",
            f"{stage.median_llm_calls:g}",
            f"{stage.median_prompt_tokens:g}",
            f"{stage.median_completion_tokens:g}",
            ", ".join(
                f"{_backend_host(backend)} {calls}"
                for backend, calls in sorted(stage.backends.items(), key=lambda item: -item[1])
            ),
            _busy_shares(stage),
        ]
        for stage in summary.stages
    ]
    print_table(
        title="Median per Stage",
        columns=[
            ("Stage", "accent"),
            ("Wall (s)", "right"),
            ("LLM Calls", "right"),
            ("Prompt Tokens", "right"),
            ("Completion Tokens", "right"),
            ("Backends (calls, all runs)", "magenta"),
            ("Busy (median share, peak in flight)", "magenta"),
        ],
        rows=rows,
    )
    print_success(f"Saved benchmark → [bold]{saved}[/bold]")


@app.command("benchmark")
@dry_run_class("request-plan")
def benchmark(
    targets: Annotated[
        list[Path],
        typer.Argument(help=HELP.review.benchmark_targets),
    ],
    runs: Annotated[
        int,
        typer.Option("--runs", "-n", min=1, help=HELP.review.benchmark_runs),
    ] = DEFAULT_REVIEW_BENCHMARK_RUNS,
    pattern: Annotated[
        str,
        typer.Option("--pattern", "-g", help=HELP.options.pattern),
    ] = DEFAULT_MATCH_ALL_PATTERN,
    no_pre_analysis: Annotated[
        bool,
        typer.Option("--no-pre-analysis", help=HELP.review.no_pre_analysis),
    ] = False,
    no_static_scan: Annotated[
        bool,
        typer.Option("--no-static-scan", help=HELP.review.no_static_scan),
    ] = False,
    concurrency: Annotated[
        int | None,
        typer.Option("--concurrency", "-c", help=HELP.review.concurrency),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Review the same files several times and report median time, LLM calls, tokens and backend busy share per stage."""
    if dry_run or is_dry_run():
        render_request_plan(
            "Plan for review benchmark",
            plan_review_benchmark(targets=targets, runs=runs),
        )
        return
    # Each run bypasses the response cache and writes its session's profile.json. Findings vary
    # between identical runs, so the summary takes medians, and time per candidate finding
    # normalises for runs that happen to verify more findings.
    with collect_profiles() as profiles:
        for run in range(1, runs + 1):
            print_section(f" Benchmark Run {run}/{runs} ", style="accent")
            path(
                targets=targets,
                pattern=pattern,
                no_pre_analysis=no_pre_analysis,
                no_static_scan=no_static_scan,
                no_cache=True,
                concurrency=concurrency,
            )
    if not profiles:
        print_warning("No review was profiled; check that the targets contain files to review.")
        raise typer.Exit(1)
    summary = summarize_profiles(profiles)
    summary.corpus_digest = _corpus_digest(targets, pattern)
    _render_benchmark(summary, summary.write(ReviewSessionStore.root()))
    setup = review_setup(
        pre_analysis=not no_pre_analysis,
        static_scan=not no_static_scan,
        # The file workers the reviews ran with: through the gateway, at most its slot sum.
        concurrency=(
            __import__(
                "devops_cli.ai.review.pipeline", fromlist=["effective_review_concurrency"]
            ).effective_review_concurrency(load_settings().ai.for_task("analysis"), concurrency)
        ),
    )
    subject = {"corpus_digest": summary.corpus_digest, "target": Path(summary.target).name}
    announce_run(
        record_run(
            Mechanism.REVIEW_BENCHMARK,
            setup=setup,
            subject=subject,
            results=summary.model_dump(mode="json"),
        )
    )


# =============================================================================
# Command: devops review score
# =============================================================================


def _agreement_text(agreement: Agreement, unit: str) -> str:
    if agreement.value is None:
        return f"not computable ({agreement.reason})"
    return f"{agreement.value:.3f} (n={agreement.n} {unit})"


def _render_score(report: ScoreReport) -> None:
    """Show each session's precision and recall, each input's stability, and what is unlabelled."""
    print_section(" Review Score ", style="accent")
    sessions = report.sessions
    print_table(
        title="Precision per Session",
        columns=[
            ("Session", "accent"),
            ("Input", ""),
            ("Rows", "right"),
            ("Lenient", "right"),
            ("Strict", "right"),
            ("Per Defect", "right"),
        ],
        rows=[
            [escape_text(s.session), escape_text(s.input), str(s.rows)]
            + [str(ratio) for ratio in (s.lenient, s.strict, s.distinct)]
            for s in sessions
        ],
    )
    print_table(
        title="VERIFIED, HIGH/CRITICAL and Recall per Session",
        columns=[
            ("Session", "accent"),
            ("VERIFIED", "right"),
            ("VERIFIED, Strict", "right"),
            ("HIGH/CRITICAL", "right"),
            ("Recall Set", "right"),
            ("Known Defects", "right"),
        ],
        rows=[
            [escape_text(s.session)]
            + [
                str(ratio)
                for ratio in (s.verified, s.verified_strict, s.high, s.recall_set, s.known_defects)
            ]
            for s in sessions
        ],
    )
    print_table(
        title="Precision by Producer",
        columns=[
            ("Session", "accent"),
            ("Producer", ""),
            ("Rows", "right"),
            ("Lenient", "right"),
            ("Strict", "right"),
            ("Per Defect", "right"),
        ],
        rows=[
            [escape_text(s.session), escape_text(name), str(p.rows)]
            + [str(ratio) for ratio in (p.lenient, p.strict, p.distinct)]
            for s in sessions
            for name, p in s.by_producer.items()
        ],
    )
    _render_score_inputs(report)


def _render_score_inputs(report: ScoreReport) -> None:
    print_table(
        title="Inputs: Pooled Precision and Stability",
        columns=[
            ("Input", "accent"),
            ("Split", ""),
            ("Sessions", "right"),
            ("Lenient", "right"),
            ("Strict", "right"),
            ("Jaccard", "right"),
            ("Fleiss κ", "right"),
        ],
        rows=[
            [
                escape_text(g.input),
                g.split or "unlabelled input",
                str(g.sessions),
                str(g.lenient),
                str(g.strict),
                _agreement_text(g.jaccard, "pairs"),
                _agreement_text(g.kappa, "identities"),
            ]
            for g in report.groups
        ],
    )
    if report.recall_set:
        print_table(
            title="Recall Set",
            columns=[("Finding", "accent"), ("Reported In", "right")],
            rows=[
                [escape_text(e.location), f"{e.reported_in}/{e.sessions}"]
                for e in report.recall_set
            ],
        )
    if report.unlabelled:
        print_table(
            title=f"Unlabelled Rows ({len(report.unlabelled)})",
            columns=[
                ("Session", "accent"),
                ("Row", "right"),
                ("Location", ""),
                ("Producer", ""),
                ("Identity", "muted"),
            ],
            rows=[
                [escape_text(u.session), str(u.row), escape_text(u.location), u.producer]
                + [escape_text(u.identity or "")]
                for u in report.unlabelled
            ],
        )


def _materialise_golden(
    labels: Path, destination: Path, sessions: list[Path] | None, resolved: str
) -> None:
    if sessions:
        print_error(MESSAGES.review.score_golden_takes_no_sessions)
        raise typer.Exit(1)
    from devops_cli.review.score import materialise_golden

    try:
        golden = materialise_golden(labels, destination)
    except ValidationError as exc:
        print_error(exc.message)
        raise typer.Exit(1) from exc
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(golden.model_dump(mode="json"), resolved)
        return
    print_success(
        MESSAGES.review.score_golden_written.format(
            path=escape_text(golden.path), files=golden.files, commit=golden.commit
        )
    )
    print_table(
        title="Accepted Recall Loss",
        columns=[("Defect", "accent"), ("Why No Tool Can Express It", "")],
        rows=[
            [escape_text(loss.defect_id), escape_text(loss.reason)] for loss in golden.accepted_loss
        ],
    )


def _score_setup(sessions: Sequence[Path]) -> dict[str, Any]:
    """What could change the scored reviews: their prompts, the tools that ran and the
    registry rules Semgrep scanned with."""
    profiles = [p for p in (ReviewProfile.load(d) for d in sessions) if p is not None]
    return {
        name: sorted({digest for p in profiles if (digest := getattr(p, name))})
        for name in (
            "prompt_digest",
            "tool_versions_digest",
            "semgrep_registry_digest",
        )
    }


@app.command("score")
@dry_run_class("request-plan")
def review_score(
    labels: Annotated[
        Path,
        typer.Option("--labels", metavar="FILE", help=HELP.review.score_labels),
    ],
    sessions: Annotated[
        list[Path] | None,
        typer.Argument(metavar="SESSION...", help=HELP.review.score_sessions),
    ] = None,
    materialise_golden_dir: Annotated[
        Path | None,
        typer.Option(
            "--materialise-golden", metavar="DIR", help=HELP.review.score_materialise_golden
        ),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Score saved review sessions against a label file: precision, recall and stability, each with its n."""
    resolved = resolve_format(output_format, json_output=json_output)
    if dry_run or is_dry_run():
        requests = plan_review_score(sessions=sessions, labels=labels)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in requests]}, resolved)
        else:
            render_request_plan("Plan for scoring review sessions", requests)
        return
    if materialise_golden_dir is not None:
        _materialise_golden(labels, materialise_golden_dir, sessions, resolved)
        return
    if not sessions:
        print_error(MESSAGES.review.score_no_sessions)
        raise typer.Exit(1)
    from devops_cli.review.score import score_sessions

    try:
        report = score_sessions(sessions, labels)
    except ValidationError as exc:
        print_error(exc.message)
        raise typer.Exit(1) from exc
    saved = record_run(
        Mechanism.REVIEW_SCORE,
        setup=_score_setup(sessions),
        subject={
            "labels_digest": report.labels_digest,
            "inputs": sorted({s.digest for s in report.sessions}),
        },
        results={**report.model_dump(mode="json"), **report.run_metrics()},
    )
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), resolved)
    else:
        _render_score(report)
    announce_run(saved, to_stderr=(resolved != CONST_OUTPUT_FORMAT_TABLE))


# =============================================================================
# Commands: devops review corpus generate | score
# =============================================================================

corpus_app = new_typer(help=HELP.review.corpus, no_args_is_help=True)
app.add_typer(corpus_app, name="corpus")

CORPORA_DIRNAME = "corpora"


def _corpus_sources(sources: list[Path], pattern: str) -> list[tuple[Path, str]]:
    """The files a review of each source reads, under the source's name in the corpus."""
    files: list[tuple[Path, str]] = []
    for source in sources:
        root = source.resolve()
        if root.is_file():
            files.append((root, root.name))
            continue
        files.extend(
            (path, f"{root.name}/{path.relative_to(root).as_posix()}")
            for path in _review_candidate_files(root, pattern)
        )
    return files


@corpus_app.command("generate")
@dry_run_class("no-external-request")
def corpus_generate(
    sources: Annotated[list[Path], typer.Argument(help=HELP.review.corpus_source)],
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help=HELP.review.corpus_out),
    ] = None,
    seed: Annotated[
        int,
        typer.Option("--seed", help=HELP.review.corpus_seed),
    ] = DEFAULT_REVIEW_CORPUS_SEED,
    pattern: Annotated[
        str,
        typer.Option("--pattern", "-g", help=HELP.options.pattern),
    ] = DEFAULT_MATCH_ALL_PATTERN,
    template: Annotated[
        list[str] | None,
        typer.Option("--template", "-t", help=HELP.review.corpus_template),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Copy source files with one known defect injected into each, and record where."""
    try:
        templates = select_templates(template)
    except ValueError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc
    names = [source.resolve().name for source in sources]
    corpus_dir = out or ReviewSessionStore.root() / CORPORA_DIRNAME / (f"{'-'.join(names)}-{seed}")
    if len(set(names)) < len(names):
        print_error(
            f"Sources must have distinct names, since each is a folder of the corpus: {names}"
        )
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        planned_files = [
            corpus_dir / CORPUS_FILES_DIR / rel for _src, rel in _corpus_sources(sources, pattern)
        ]
        notes = [
            f"Output folder: {corpus_dir}",
            f"Manifest: {corpus_dir / 'corpus.json'}",
            *(f"File: {target}" for target in planned_files),
            "External requests: 0",
        ]
        render_request_plan(
            "Plan for generating review corpus (no external requests)",
            [],
            notes=notes,
        )
        return
    if corpus_dir.exists() and any(corpus_dir.iterdir()):
        print_error(f"{corpus_dir} already exists; choose another --seed or --out.")
        raise typer.Exit(1)
    corpus = generate_corpus(
        _corpus_sources(sources, pattern),
        corpus_dir,
        sources=[str(source.resolve()) for source in sources],
        seed=seed,
        templates=templates,
    )
    if not corpus.injections:
        print_warning("No source file had a place for the selected defect templates.")
        raise typer.Exit(1)
    counts: dict[str, int] = {}
    for injection in corpus.injections:
        counts[injection.template] = counts.get(injection.template, 0) + 1
    print_table(
        title=f"{len(corpus.injections)} Injected Defect(s)",
        columns=[("Template", "accent"), ("Injections", "right")],
        rows=[[name, str(count)] for name, count in sorted(counts.items())],
    )
    files_dir = corpus_dir / CORPUS_FILES_DIR
    print_success(f"Corpus written → [bold]{corpus_dir}[/bold]")
    print_info(f"Review it:  devops review path {files_dir}", prefix=False)
    print_info(f"Score it:   devops review corpus score {corpus_dir}", prefix=False)
    print_info(f"[muted]{corpus.caveat}[/muted]", prefix=False)


def _corpus_session_dirs(files_dir: Path) -> list[Path]:
    """Every session whose profile shows it reviewed the corpus, oldest first."""
    reviews_dir = ReviewSessionStore.root()
    if not reviews_dir.exists():
        return []
    target = str(files_dir.resolve())
    reviews = [
        d
        for d in reviews_dir.iterdir()
        if (d / "findings.json").exists()
        and (profile := ReviewProfile.load(d)) is not None
        and profile.target == target
    ]
    return sorted(reviews, key=lambda d: d.name)


def _named_session_dirs(sessions: list[str]) -> list[Path]:
    """The named sessions, oldest first; a name that matches no reviewed session exits 1."""
    found = {name: _find_session_dir(name) for name in dict.fromkeys(sessions)}
    dirs = {d: None for d in found.values() if d is not None and (d / "findings.json").exists()}
    if missing := [name for name, d in found.items() if d not in dirs]:
        print_error(f"No review session with findings matches: {', '.join(missing)}")
        raise typer.Exit(1)
    return sorted(dirs, key=lambda d: d.name)


def _arm_session_dirs(files_dir: Path, sessions: list[str] | None, runs: int | None) -> list[Path]:
    """The sessions of one arm: those named, the latest `runs` reviews of the corpus, or the
    latest one."""
    if sessions and runs is not None:
        print_error("Name sessions with --session or take the latest with --runs, not both.")
        raise typer.Exit(1)
    if sessions:
        return _named_session_dirs(sessions)
    reviews = _corpus_session_dirs(files_dir)
    if runs is not None and len(reviews) < runs:
        print_error(
            f"Only {len(reviews)} review(s) of {files_dir} exist, and --runs asks for {runs}; "
            f"run: devops review benchmark {files_dir} --runs {runs}"
        )
        raise typer.Exit(1)
    if not reviews:
        print_error(f"No review of {files_dir} found; run: devops review path {files_dir}")
        raise typer.Exit(1)
    return reviews[-(runs or 1) :]


def _session_findings(path: Path) -> list[SavedFinding]:
    return load_session_payload(path).findings


def _out_of(count: int, whole: int, share: float) -> str:
    return f"{count}/{whole} ({share:.0%})"


def _render_arm_totals(arm: CorpusRunsScore) -> None:
    """How many injections the arm's runs caught: in at least one run, in every run, in none."""
    whole, k = len(arm.tallies), arm.runs
    rows = []
    for label, total, counts in (
        ("Found", arm.found, [t.found_in for t in arm.tallies]),
        ("Still reported after verification", arm.reported, [t.reported_in for t in arm.tallies]),
    ):
        rows.append(
            [
                label,
                _out_of(sum(c > 0 for c in counts), whole, total.pass_at_k),
                _out_of(sum(c == k for c in counts), whole, total.pass_hat_k),
                str(total.in_none),
            ]
        )
    print_table(
        title=f"Injections Caught Across {k} Run(s)",
        columns=[
            ("Outcome", "accent"),
            (f"In at least one run (pass@{k})", "right"),
            (f"In every run (pass^{k})", "right"),
            ("In no run", "right"),
        ],
        rows=rows,
    )


def _render_arm_means(arm: CorpusRunsScore) -> None:
    """The mean of each figure across the runs, beside its range; one run has no range."""
    spread = arm.spread or {}
    print_table(
        title="Mean per Run",
        columns=[("Figure", "accent"), ("Mean", "right"), ("Range across runs", "right")],
        rows=[
            [
                name,
                f"{getattr(arm, name):g}",
                f"{spread[name][0]:g}–{spread[name][1]:g}" if name in spread else "—",
            ]
            for name in RUN_FIGURE_DECIMALS
        ],
    )


def _render_arm_sessions(arm: CorpusRunsScore) -> None:
    print_table(
        title="Runs",
        columns=[
            ("Session", "accent"),
            ("Recall found", "right"),
            ("Recall reported", "right"),
            ("Candidates", "right"),
            ("Invalidated by the verifier", "right"),
            ("Reported", "right"),
            ("Prompt tokens", "right"),
            ("Completion tokens", "right"),
        ],
        rows=[
            [
                row.session_id,
                f"{row.recall_found:.0%}",
                f"{row.recall_reported:.0%}",
                str(row.candidate_findings),
                str(row.invalidated_findings),
                str(row.reported_findings),
                str(row.prompt_tokens),
                str(row.completion_tokens),
            ]
            for row in arm.sessions
        ],
    )


def _render_arm_templates(arm: CorpusRunsScore) -> None:
    by_template: dict[str, list[int]] = {}
    for tally in arm.tallies:
        counts = by_template.setdefault(tally.template, [0, 0, 0])
        counts[0] += 1
        counts[1] += tally.found_in > 0
        counts[2] += tally.found_in == arm.runs
    print_table(
        title="By Template",
        columns=[
            ("Template", "accent"),
            ("Injections", "right"),
            ("Found in any run", "right"),
            ("Found in every run", "right"),
        ],
        rows=[[name, *map(str, counts)] for name, counts in sorted(by_template.items())],
    )


def _render_arm_injections(arm: CorpusRunsScore) -> None:
    """Each injection: in how many runs it was found and reported, and every finding matched."""
    titles: dict[str, dict[str, None]] = {}
    for outcome in (outcome for score in arm.scores for outcome in score.outcomes):
        titles.setdefault(outcome.id, {}).update(dict.fromkeys(outcome.titles))
    print_table(
        title="Injections",
        columns=[
            ("Injection", "accent"),
            ("Template", "accent"),
            ("Found", "right"),
            ("Reported", "right"),
            ("Matched findings (any run)", "muted"),
        ],
        rows=[
            [
                escape_text(f"{t.file}:{t.line}"),
                t.template,
                f"found in {t.found_in}/{arm.runs}",
                f"reported in {t.reported_in}/{arm.runs}",
                escape_text("; ".join(titles.get(t.id, {}))),
            ]
            for t in arm.tallies
        ],
    )


def _render_corpus_runs(arm: CorpusRunsScore) -> None:
    print_section(
        f" Synthetic Defect Recall: {arm.runs} run(s), prompts {arm.prompt_digest or 'unrecorded'} ",
        style="accent",
    )
    _render_arm_totals(arm)
    _render_arm_means(arm)
    _render_arm_sessions(arm)
    _render_arm_templates(arm)
    _render_arm_injections(arm)
    print_info(f"[muted]{arm.caveat}[/muted]", prefix=False)


def _warn_unpinned(setup: dict[str, Any], *, to_stderr: bool) -> None:
    """Say when a gateway group the review used serves several models, so runs mix models."""
    for group, models in unpinned_groups(setup).items():
        print_warning(
            f"not model-pinned: {group} serves {models} models, so its runs mix them; pin one "
            "model with a single-model gateway group to compare prompts.",
            prefix=False,
            to_stderr=to_stderr,
        )


@corpus_app.command("score")
@dry_run_class("request-plan")
def corpus_score(
    corpus_dir: Annotated[Path, typer.Argument(help=HELP.review.corpus_dir)],
    session: Annotated[
        list[str] | None,
        typer.Option("--session", "-s", help=HELP.review.corpus_session),
    ] = None,
    runs: Annotated[
        int | None,
        typer.Option("--runs", "-n", min=1, help=HELP.review.corpus_runs),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Score one arm of reviews of a corpus: which injected defects each run found, and what verification kept."""
    if dry_run or is_dry_run():
        resolved = resolve_format(output_format, json_output=json_output)
        requests = plan_review_corpus_score(corpus_dir=corpus_dir)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in requests]}, resolved)
        else:
            render_request_plan("Plan for scoring review corpus", requests)
        return
    try:
        corpus = DefectCorpus.load(corpus_dir)
    except (OSError, ValueError) as exc:
        print_error(f"No corpus manifest in {corpus_dir}: {exc}")
        raise typer.Exit(1) from exc
    session_dirs = _arm_session_dirs(corpus_dir / CORPUS_FILES_DIR, session, runs)
    profiles = [ReviewProfile.load(d) for d in session_dirs]
    try:
        arm = score_corpus_runs([_scored_session(corpus, d.name) for d in session_dirs], profiles)
    except ValidationError as exc:
        print_error(exc.message)
        raise typer.Exit(1) from exc
    # The setup is read when scoring, so score a review before changing its models or pool.
    setup = review_setup(prompt_digest=arm.prompt_digest, runs=arm.runs)
    saved = record_run(
        Mechanism.CORPUS_SCORE,
        setup=setup,
        subject={"corpus_digest": digest(corpus.model_dump(mode="json", exclude={"created_at"}))},
        results=arm.model_dump(mode="json"),
    )
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(arm.model_dump(mode="json"), resolved)
    else:
        _render_corpus_runs(arm)
    _warn_unpinned(setup, to_stderr=(resolved != CONST_OUTPUT_FORMAT_TABLE))
    announce_run(saved, to_stderr=(resolved != CONST_OUTPUT_FORMAT_TABLE))


# =============================================================================
# Commands: devops review samples list | fetch
# =============================================================================

samples_app = new_typer(help=HELP.review.samples, no_args_is_help=True)
app.add_typer(samples_app, name="samples")


SAMPLE_VALIDATIONS_DIRNAME = "sample-validations"


def _select_samples(
    names: list[str] | None, categories: list[SampleCategory] | None
) -> list[SampleRepository]:
    try:
        return load_sample_catalog().select(names, categories)
    except ValueError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc


@samples_app.command("list")
@dry_run_class("no-external-request")
def samples_list(
    category: Annotated[
        list[SampleCategory] | None,
        typer.Option("--category", "-c", help=HELP.review.samples_category),
    ] = None,
) -> None:
    """List the sample catalog, and whether each sample is fetched at its commit."""
    root = samples_dir()
    samples = load_sample_catalog().select(categories=category)
    print_table(
        title=f"{len(samples)} Sample Repositories ({root})",
        columns=[
            ("Name", "accent"),
            ("Category", ""),
            ("Languages", ""),
            ("Licence", ""),
            ("Commit", "muted"),
            ("Paths", ""),
            ("Fetched", ""),
        ],
        rows=[
            [
                sample.name,
                sample.category.value,
                ", ".join(sample.languages),
                sample.license,
                sample.commit[:12],
                ", ".join(sample.paths),
                "no" if checkout_problems(sample, root / sample.name) else "yes",
            ]
            for sample in samples
        ],
    )


@samples_app.command("fetch")
@dry_run_class("request-plan")
def samples_fetch(
    names: Annotated[
        list[str] | None,
        typer.Argument(help=HELP.review.samples_names, show_default=False),
    ] = None,
    category: Annotated[
        list[SampleCategory] | None,
        typer.Option("--category", "-c", help=HELP.review.samples_category),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Fetch samples at their pinned commits, verifying commit, licence files and paths."""
    samples = _select_samples(names, category)
    root = samples_dir()
    if dry_run or is_dry_run():
        notes = [
            f"Would fetch {sample.repository} at {sample.commit} → {root / sample.name}"
            for sample in samples
        ]
        render_request_plan(
            "Plan for fetching review samples",
            plan_review_samples_fetch(names=names, category=category),
            notes=notes,
        )
        return
    failed = 0
    for sample in samples:
        problems = fetch_sample(sample, root)
        if problems:
            failed += 1
            print_error(f"{sample.name}: {'; '.join(problems)}")
        else:
            print_success(f"{sample.name} at {sample.commit[:12]} → {root / sample.name}")
    if failed:
        raise typer.Exit(1)


def _by_category(samples: list[SampleRepository]) -> dict[str, list[SampleRepository]]:
    groups: dict[str, list[SampleRepository]] = {}
    for sample in samples:
        groups.setdefault(sample.category.value, []).append(sample)
    return groups


def _scored_session(corpus: DefectCorpus, session_id: str) -> CorpusScore:
    session_dir = ReviewSessionStore.root() / session_id
    reported = _session_findings(session_dir / "findings.json")
    candidates_file = session_dir / CONST_REVIEW_CANDIDATES_FILENAME
    candidates = _session_findings(candidates_file) if candidates_file.exists() else reported
    return score_corpus(corpus, candidates, reported, session_id=session_id)


def _review_sample_corpus(
    samples: list[SampleRepository], root: Path, corpus_dir: Path, seed: int
) -> CorpusReview:
    """Inject the category's defects into copies of its samples, review them and score it."""
    files = [
        (file, f"{sample.name}/{file.relative_to(root / sample.name).as_posix()}")
        for sample in samples
        for file in sample_files(sample, root / sample.name)
    ]
    corpus = generate_corpus(
        files, corpus_dir, sources=[str(root / sample.name) for sample in samples], seed=seed
    )
    review = CorpusReview(corpus_dir=str(corpus_dir), injections=len(corpus.injections))
    if not corpus.injections:
        return review
    try:
        with collect_profiles() as profiles:
            path(targets=[corpus_dir / CORPUS_FILES_DIR], no_cache=True)
    except typer.Exit as exc:
        return review.model_copy(update={"error": f"the review exited with {exc.exit_code}"})
    if not profiles:
        return review.model_copy(update={"error": "the review wrote no session"})
    session_id = profiles[-1].session_id
    return review.model_copy(
        update={"session_id": session_id, "score": _scored_session(corpus, session_id)}
    )


def _review_cell(report: CategoryReport) -> str:
    review = report.review
    if review is None:
        return "-"
    if review.score is None:
        return review.error or f"{review.injections} injected"
    score = review.score
    return f"{score.found}/{score.reported}/{score.injections}"


def _render_validation(reports: list[CategoryReport], run_dir: Path) -> None:
    print_table(
        title="devops ai Tooling on the Sample Repositories",
        columns=[
            ("Category", "accent"),
            ("Files", "right"),
            ("Symbols", "right"),
            ("Repomap files", "right"),
            ("Review found/reported/injected", ""),
            ("Problems", "right"),
        ],
        rows=[
            [
                report.category,
                str(len(report.files)),
                str(sum(result.symbols for result in report.files)),
                str(sum(repomap.files_mapped for repomap in report.repomaps)),
                _review_cell(report),
                str(len(report.problems)),
            ]
            for report in reports
        ],
    )
    for report in reports:
        for problem in report.problems:
            print_warning(f"{report.category}: {problem}", prefix=False)
    print_success(f"Reports saved → [bold]{run_dir}[/bold]")


@samples_app.command("validate")
@dry_run_class("request-plan")
def samples_validate(
    names: Annotated[
        list[str] | None,
        typer.Argument(help=HELP.review.samples_validate_names, show_default=False),
    ] = None,
    category: Annotated[
        list[SampleCategory] | None,
        typer.Option("--category", "-c", help=HELP.review.samples_category),
    ] = None,
    review: Annotated[
        bool,
        typer.Option("--review", help=HELP.review.samples_review),
    ] = False,
    seed: Annotated[
        int,
        typer.Option("--seed", help=HELP.review.corpus_seed),
    ] = DEFAULT_REVIEW_CORPUS_SEED,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run devops ai tooling over fetched samples and save a JSON report per category."""
    if dry_run or is_dry_run():
        render_request_plan(
            "Plan for validating review samples",
            plan_review_samples_validate(names=names, category=category, review=review),
        )
        return
    samples = _select_samples(names, category)
    root = samples_dir()
    unfetched = [s.name for s in samples if checkout_problems(s, root / s.name)]
    if unfetched:
        print_error(
            f"Not fetched at their pinned commits: {', '.join(unfetched)}. "
            f"Run: devops review samples fetch {' '.join(unfetched)}"
        )
        raise typer.Exit(1)
    run_dir = (
        ReviewSessionStore.root()
        / SAMPLE_VALIDATIONS_DIRNAME
        / datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    )
    reports: list[CategoryReport] = []
    for category_name, group in _by_category(samples).items():
        report = validate_category(category_name, group, root)
        if review:
            corpus_dir = run_dir / f"{category_name}-corpus"
            report.review = _review_sample_corpus(group, root, corpus_dir, seed)
            report.problems += review_problems(report.review)
        report.write(run_dir)
        reports.append(report)
    _render_validation(reports, run_dir)
    setup = {"review": review, "seed": seed}
    if review:
        setup |= review_setup()
    records = [
        new_run(
            Mechanism.SAMPLE_VALIDATION,
            setup=setup,
            subject={"category": report.category, "samples": report.samples},
            results=report.model_dump(mode="json"),
        )
        for report in reports
    ]
    announce_runs(keep_runs(records))


# =============================================================================
# Commands: devops review templates list | check | sweep
# =============================================================================

templates_app = new_typer(help=HELP.review.templates, no_args_is_help=True)
app.add_typer(templates_app, name="templates")


def _render_templates_table(templates: tuple[DefectTemplate, ...]) -> None:
    rows = []
    for t in templates:
        suffixes = sorted({s for sfx_group, _ in t.finders for s in sfx_group})
        rows.append([t.name, t.severity, ", ".join(suffixes), t.description])
    print_table(
        title="Synthetic Defect Templates",
        columns=[
            ("Template", "accent"),
            ("Severity", "accent"),
            ("Suffixes / Languages", "status.ok"),
            ("Description", "status.info"),
        ],
        rows=rows,
    )


def _render_sweep_summary(report: TemplateSweepReport) -> None:
    status_str = (
        "[status.ok]✓ Pass[/status.ok]" if report.passed else "[status.error]✗ Fail[/status.error]"
    )
    rows = [
        ["Samples Checked", str(report.samples_checked)],
        ["Files Checked", str(report.files_checked)],
        ["Total Sites Found", str(report.total_sites)],
        ["Tested Mutations", str(sum(report.checkers_run.values()))],
        ["Untested Sites (Missing Checkers)", str(sum(report.checkers_not_run.values()))],
        ["Parse Failures", str(len(report.parse_failures))],
        ["Comment Collisions", str(len(report.comment_collisions))],
        ["Overall Verdict", status_str],
    ]
    print_table(
        title="Defect Template Sweep Summary",
        columns=[("Metric", "accent"), ("Value", "status.info")],
        rows=rows,
    )


def _render_sweep_breakdowns(report: TemplateSweepReport) -> None:
    if report.sites_per_template:
        t_rows = [
            [t, str(c)] for t, c in sorted(report.sites_per_template.items(), key=lambda x: -x[1])
        ]
        print_table(
            title="Sites per Template",
            columns=[("Template", "accent"), ("Sites", "right")],
            rows=t_rows,
        )
    if report.sites_per_category:
        c_rows = [
            [c, str(n)] for c, n in sorted(report.sites_per_category.items(), key=lambda x: -x[1])
        ]
        print_table(
            title="Sites per Category",
            columns=[("Category", "accent"), ("Sites", "right")],
            rows=c_rows,
        )
    ch_rows = [
        [ch, str(n), "[status.ok]Run[/status.ok]"] for ch, n in sorted(report.checkers_run.items())
    ] + [
        [ch, str(n), "[status.warn]Not Run (missing tool)[/status.warn]"]
        for ch, n in sorted(report.checkers_not_run.items())
    ]
    if ch_rows:
        print_table(
            title="Checker Execution Status",
            columns=[("Checker", "accent"), ("Mutations", "right"), ("Status", "status.info")],
            rows=ch_rows,
        )


def _render_sweep_failures(report: TemplateSweepReport) -> None:
    if report.parse_failures:
        p_rows = [
            [
                f["template"],
                f["sample"],
                f"{f['file']}:{f['line']}",
                f["checker"],
                f.get("error", "") or "—",
            ]
            for f in report.parse_failures
        ]
        print_table(
            title="[status.error]Syntax Parse Failures[/status.error]",
            columns=[
                ("Template", "accent"),
                ("Sample", "accent"),
                ("Location", "status.warn"),
                ("Checker", "status.info"),
                ("Error", "status.error"),
            ],
            rows=p_rows,
        )
    if report.comment_collisions:
        cc_rows = [
            [c["template"], c["sample"], f"{c['file']}:{c['line']}"]
            for c in report.comment_collisions
        ]
        print_table(
            title="[status.error]Comment Collisions[/status.error]",
            columns=[("Template", "accent"), ("Sample", "accent"), ("Location", "status.warn")],
            rows=cc_rows,
        )


@templates_app.command("list")
@dry_run_class("no-external-request")
def templates_list(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help="Output format: table or json.", case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """List registered synthetic defect templates and their supported languages."""
    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = [
            {
                "name": t.name,
                "severity": t.severity,
                "description": t.description,
                "suffixes": sorted({s for sfx_group, _ in t.finders for s in sfx_group}),
            }
            for t in TEMPLATES
        ]
        emit_serialized(data, resolved)
        return
    _render_templates_table(TEMPLATES)


@templates_app.command("check")
@templates_app.command("sweep")
@dry_run_class("request-plan")
def templates_check(
    template: Annotated[
        list[str] | None,
        typer.Option("--template", "-t", help=HELP.review.templates_names),
    ] = None,
    category: Annotated[
        list[SampleCategory] | None,
        typer.Option("--category", "-c", help=HELP.review.samples_category),
    ] = None,
    sample: Annotated[
        list[str] | None,
        typer.Option("--sample", "-s", help="Specific sample name(s) to check."),
    ] = None,
    save: Annotated[
        bool,
        typer.Option("--save/--no-save", help=HELP.review.templates_save),
    ] = True,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help="Output format: table or json.", case_sensitive=False),
    ] = SerializationFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Sweep synthetic defect templates over sample repositories, validating syntax and comment isolation."""
    if dry_run or is_dry_run():
        resolved = normalize_format(output_format)
        requests = plan_review_templates_check(template=template, sample=sample)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in requests]}, resolved)
        else:
            render_request_plan("Plan for defect template sweep", requests)
        return
    try:
        templates = select_templates(template)
        samples = _select_samples(sample, category)
    except ValueError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc

    root = samples_dir()
    unfetched = [s.name for s in samples if checkout_problems(s, root / s.name)]
    if unfetched:
        print_error(
            f"Not fetched at their pinned commits: {', '.join(unfetched)}. "
            f"Run: devops review samples fetch {' '.join(unfetched)}"
        )
        raise typer.Exit(1)

    report = sweep_templates(samples=samples, templates=templates, root=root)

    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), resolved)
    else:
        _render_sweep_summary(report)
        _render_sweep_breakdowns(report)
        _render_sweep_failures(report)

    if save:
        saved = save_sweep_run(report, templates, samples, root=None)
        announce_run(saved, to_stderr=(resolved != CONST_OUTPUT_FORMAT_TABLE))

    if not report.passed:
        print_error(
            "Defect template sweep failed: one or more mutations failed syntax checks or collided with comments."
        )
        raise typer.Exit(1)

    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        print_success("Defect template well-formedness sweep passed across all evaluated samples.")


# =============================================================================
# Command: devops review export-feedback
# =============================================================================


@app.command("export-feedback")
@dry_run_class("no-external-request")
def export_feedback(
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help=HELP.review.output_feedback),
    ] = None,
    reviews_dir: Annotated[
        Path | None,
        typer.Option("--reviews-dir", help=HELP.review.reviews_dir),
    ] = None,
    status: Annotated[
        str,
        typer.Option(
            "--status",
            "-s",
            help=HELP.review.status_export,
        ),
    ] = CONST_STATUS_INVALIDATED,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Append review verdicts to the JSONL feedback dataset, which `devops ai prompt-eval` reads.

    Each session's findings.json and candidates.json are read, and only the findings whose
    verdict the dataset does not hold yet are appended. An export that finds none leaves the
    dataset as it was. Without --status only INVALIDATED verdicts are exported. The dataset
    changes no prompt and no later review.

    A subject reviewed more than once is exported once: its sessions share their findings by
    fingerprint v2. Each finding has the newest verdict a person gave it in any of those
    sessions, or else the verdict of the session that review history counts. --status selects
    by that verdict. A session that records no subject, and a finding with no fingerprint v2,
    are exported on their own.
    """
    if dry_run:
        set_dry_run(True)
    status_filter = None if status.upper() == "ALL" else status.upper()
    from devops_cli.ai.review.exporter import export_invalidated_feedback

    count, out_path = export_invalidated_feedback(
        reviews_dir=reviews_dir,
        output_file=output,
        status_filter=status_filter,
        workspace_root=Path.cwd(),
        dry_run=is_dry_run(),
    )
    if is_dry_run():
        if count == 0:
            target_dir = reviews_dir or ReviewSessionStore.root()
            print_warning(
                MESSAGES.review.no_findings_to_export.format(
                    status=status, target=target_dir, path=out_path
                ),
                prefix=False,
            )
        else:
            print_info(
                f"Would append {count} {status} finding(s) → {out_path} (dry run).",
                prefix=False,
            )
        return
    if count == 0:
        target_dir = reviews_dir or ReviewSessionStore.root()
        print_warning(
            MESSAGES.review.no_findings_to_export.format(
                status=status, target=target_dir, path=out_path
            ),
            prefix=False,
        )
    else:
        print_success(
            MESSAGES.review.exported_findings.format(count=count, status=status, path=out_path)
        )


# =============================================================================
# Commands: devops review rules test, devops review rules fetch
# =============================================================================

rules_app = new_typer(help=HELP.review.rules, no_args_is_help=True)
app.add_typer(rules_app, name="rules")


@rules_app.command("test")
@dry_run_class("no-external-request")
def rules_test(
    rules_dir: Annotated[
        Path | None,
        typer.Option("--rules-dir", help=HELP.review.rules_dir),
    ] = None,
    check: Annotated[
        bool,
        typer.Option("--check", help=HELP.review.rules_check),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
) -> None:
    """Run `semgrep --test` on the review rule pack and write or check `rules.lock` (#1145)."""
    from devops_cli.review.rules_pack import RULE_PACK_DIR, RULES_LOCK_FILENAME, run_rule_pack_tests

    target_rules_dir = rules_dir or RULE_PACK_DIR
    lock_path = target_rules_dir / RULES_LOCK_FILENAME
    try:
        lock, version = run_rule_pack_tests(target_rules_dir, check_only=check)
    except ValidationError as exc:
        print_error(exc.message)
        raise typer.Exit(1) from exc
    resolved = normalize_format(output_format)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(lock.model_dump(mode="json"), resolved)
        return
    template = MESSAGES.review.rules_test_checked if check else MESSAGES.review.rules_test_passed
    print_success(
        template.format(
            count=len(lock.rules),
            version=version or "unknown",
            path=lock_path,
        )
    )


@rules_app.command("fetch")
@dry_run_class("request-plan")
@trace_span("review.rules.fetch")
def rules_fetch(
    ruleset: Annotated[
        str,
        typer.Option("--ruleset", help=HELP.review.rules_fetch_ruleset),
    ] = DEFAULT_SEMGREP_CONFIG,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Download a Semgrep registry ruleset into the user data root unless the cached one is current (#1144).

    This is the one step that reaches the registry, and a review never runs it. A review,
    `devops scan sast`, `devops scan report` and the agent tool read the cached ruleset offline.
    """
    from devops_cli.security.semgrep_registry import (
        fetch_registry_ruleset,
        registry_cache_paths,
        registry_ruleset_url,
    )

    if dry_run:
        set_dry_run(True)
    if is_dry_run():
        paths = registry_cache_paths(ruleset)
        render_request_plan(
            MESSAGES.review.rules_fetch_dry_run_heading,
            [PlannedRequest(method="GET", target=registry_ruleset_url(ruleset))],
            [MESSAGES.review.rules_fetch_dry_run_writes.format(rules=paths.rules, etag=paths.etag)],
        )
        return
    cached = fetch_registry_ruleset(ruleset)
    template = (
        MESSAGES.review.rules_fetch_current
        if cached is None
        else MESSAGES.review.rules_fetch_cached
    )
    print_success(
        template.format(count=cached, ruleset=ruleset, path=registry_cache_paths(ruleset).rules)
    )


@app.command("fetch-databases", help=HELP.review.fetch_databases_cmd)
@dry_run_class("request-plan")
@trace_span("review.fetch_databases")
def fetch_databases_command(
    path: Annotated[
        Path,
        typer.Argument(help=HELP.review.fetch_databases_path),
    ] = DEFAULT_CURRENT_PATH,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Fetch the osv-scanner and Trivy databases that a review binds read-only (#2131).

    This is the one step that fetches them, outside the sandbox. A review never runs it. A review
    that lacks a database, or finds one old, reports a coverage gap that names this command.
    """
    from devops_cli.security.tool_databases import fetch_databases, plan_database_fetches

    tree = path.resolve()
    if dry_run:
        set_dry_run(True)
    if is_dry_run():
        render_request_plan(
            MESSAGES.review.databases_fetch_dry_run_heading, plan_database_fetches(tree)
        )
        return
    fetched, failed = fetch_databases(tree)
    for database in fetched:
        if database.tool == BIN_OSV_SCANNER and not database.ecosystems:
            print_warning(MESSAGES.review.databases_fetch_osv_no_ecosystem.format(path=tree))
        elif database.tool == BIN_OSV_SCANNER:
            print_success(
                MESSAGES.review.databases_fetch_osv_done.format(
                    ecosystems=", ".join(database.ecosystems), path=database.directory
                )
            )
        else:
            print_success(
                MESSAGES.review.databases_fetch_trivy_done.format(path=database.directory)
            )
    if failed:
        raise ToolExecutionError("\n".join(error.message for error in failed), exit_code=1)
