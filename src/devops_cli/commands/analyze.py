"""Codebase metadata analysis commands (branch, pr, path)."""

from __future__ import annotations

import fnmatch
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.ai.analyze.cache import (
    _render_analysis_summary,
    analysis_directory,
    save_analysis_metadata,
)
from devops_cli.ai.analyze.scanner import detect_language, sanitize_reference
from devops_cli.ai.client import LLMClient
from devops_cli.config.constants import (
    CONST_GIT_MAIN_BRANCH,
    CONST_GITHUB_COMPARE_FILES_LIMIT,
    CONST_MAX_FILE_SIZE_BYTES,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_MATCH_ALL_PATTERN,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.core.repo import (
    find_repo_root,
    get_repo_origin_name,
    list_repo_files,
)
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP, MESSAGES
from devops_cli.models.ai import AnalysisMetadata, FileAnalysisMeta
from devops_cli.models.git import ChangedFile
from devops_cli.output.console import print_error, print_info, print_warning

app = new_typer(
    help=HELP.analyze.app,
    no_args_is_help=True,
)


def __getattr__(name: str) -> Any:
    if name in {"detect_language", "sanitize_reference", "scan_directory"}:
        import devops_cli.ai.analyze.scanner as sc

        return getattr(sc, name)
    if name == "analyze_single_file":
        from devops_cli.ai.analyze.outlines import analyze_single_file

        return analyze_single_file
    if name in {"load_cached_analysis", "save_analysis_metadata"}:
        import devops_cli.ai.analyze.cache as ca

        return getattr(ca, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# =============================================================================
# File Metadata Extraction & Cache Re-use Helpers
# =============================================================================


def _create_deleted_file_meta(rel_path: str) -> FileAnalysisMeta:
    """Create a FileAnalysisMeta instance representing a deleted repository file."""
    return FileAnalysisMeta(
        path=rel_path,
        size_bytes=0,
        line_count=0,
        char_count=0,
        language=detect_language(rel_path),
        primary_purpose=f"Deleted file {Path(rel_path).name}",
        key_symbols=[],
        dependencies=[],
        change_type="deleted",
        pseudocode=None,
        last_updated=None,
        complexity_score=None,
    )


def _try_reuse_cached_file_meta(
    old_meta: FileAnalysisMeta, file_mtime: datetime
) -> FileAnalysisMeta | None:
    """Attempt to reuse cached analysis metadata if file has not been modified."""
    if not (old_meta.last_analyzed and old_meta.pseudocode):
        return None
    try:
        analyzed_dt = datetime.fromisoformat(old_meta.last_analyzed)
        if file_mtime <= analyzed_dt:
            return old_meta.model_copy(update={"last_analyzed": datetime.now(UTC).isoformat()})
    except Exception:  # noqa: BLE001, S110
        pass
    return None


def _process_single_repo_file_meta(
    p: Path,
    repo: Path,
    enhanced: bool,
    existing_file_metas: dict[str, FileAnalysisMeta],
    ai_client: LLMClient | None,
) -> FileAnalysisMeta | None:
    """Analyze a single file for repository-wide or path analysis."""
    try:
        if not p.resolve().is_relative_to(repo.resolve()):
            return None
        if p.stat().st_size > CONST_MAX_FILE_SIZE_BYTES:
            return None
        rel_str = str(p.relative_to(repo)) if p.is_relative_to(repo) else str(p)
        file_mtime = datetime.fromtimestamp(p.stat().st_mtime, UTC)

        if enhanced and rel_str in existing_file_metas:
            reused = _try_reuse_cached_file_meta(existing_file_metas[rel_str], file_mtime)
            if reused is not None:
                return reused

        content = p.read_text(encoding="utf-8", errors="replace")
        from devops_cli.ai.analyze.outlines import analyze_single_file

        return analyze_single_file(
            rel_str,
            content,
            p.stat().st_size,
            enhanced=enhanced,
            repo_root=repo,
            ai_client=ai_client,
        )
    except Exception:  # noqa: BLE001
        return None


def _handle_deleted_branch_file(
    change: ChangedFile, repo: Path, base_revision: str
) -> FileAnalysisMeta:
    """Create analysis metadata for a deleted file and compute removed symbols."""
    from devops_cli.ai.analyze.symbols import apply_branch_symbol_delta

    deleted = change.model_copy(update={"change_type": "deleted"})
    meta = _create_deleted_file_meta(change.path)
    return apply_branch_symbol_delta(meta, repo, base_revision, deleted, None)


def _is_branch_file_inspectable(file_path: Path, repo: Path) -> bool:
    """Check if branch file is within repo boundary and under size limit."""
    try:
        resolved = file_path.resolve()
        if not resolved.is_relative_to(repo.resolve()):
            return False
        return file_path.stat().st_size <= CONST_MAX_FILE_SIZE_BYTES
    except Exception:  # noqa: BLE001
        return False


def _try_reuse_branch_file_meta(
    file_path: Path,
    change: ChangedFile,
    enhanced: bool,
    existing_file_metas: dict[str, FileAnalysisMeta],
    repo: Path,
    base_revision: str,
) -> FileAnalysisMeta | None:
    """Reuse the cached analysis of an unchanged file, its symbol delta computed again: the
    cached one may be against an older merge base."""
    if not (enhanced and change.path in existing_file_metas):
        return None
    try:
        mtime = datetime.fromtimestamp(file_path.stat().st_mtime, UTC)
        reused = _try_reuse_cached_file_meta(existing_file_metas[change.path], mtime)
        if reused is None:
            return None
        content = file_path.read_text(encoding="utf-8", errors="replace")
        from devops_cli.ai.analyze.symbols import apply_branch_symbol_delta

        return apply_branch_symbol_delta(reused, repo, base_revision, change, content)
    except Exception:  # noqa: BLE001
        return None


def _process_single_branch_file_meta(
    change: ChangedFile,
    enhanced: bool,
    existing_file_metas: dict[str, FileAnalysisMeta],
    repo: Path,
    ai_client: LLMClient | None,
    base_revision: str,
) -> FileAnalysisMeta | None:
    """Analyze a single file for branch diff analysis."""
    file_path = repo / change.path
    if change.change_type == "deleted" or not file_path.exists():
        return _handle_deleted_branch_file(change, repo, base_revision)
    if not _is_branch_file_inspectable(file_path, repo):
        return None

    reused = _try_reuse_branch_file_meta(
        file_path, change, enhanced, existing_file_metas, repo, base_revision
    )
    if reused is not None:
        return reused

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        from devops_cli.ai.analyze.outlines import analyze_single_file

        meta = analyze_single_file(
            change.path,
            content,
            file_path.stat().st_size,
            change_type=change.change_type,
            enhanced=enhanced,
            repo_root=repo,
            ai_client=ai_client,
        )
        from devops_cli.ai.analyze.symbols import apply_branch_symbol_delta

        return apply_branch_symbol_delta(meta, repo, base_revision, change, content)
    except Exception:  # noqa: BLE001
        return None


@dry_run_class("no-external-request")
@app.callback(invoke_without_command=True)
def analyze_main(
    ctx: typer.Context,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-x", help=HELP.analyze.explain),
    ] = False,
) -> None:
    """Analyze repository source code structure, dependencies, and cyclomatic complexity."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("analyze")
        raise typer.Exit(0)


# =============================================================================
# Command: devops analyze path
# =============================================================================


@dry_run_class("request-plan")
@app.command(name="path")
def analyze_path(  # noqa: C901
    target: Annotated[Path, typer.Argument(help=HELP.analyze.target)] = DEFAULT_CURRENT_PATH,
    pattern: Annotated[
        str,
        typer.Option("--pattern", "-g", help=HELP.options.pattern),
    ] = DEFAULT_MATCH_ALL_PATTERN,
    enhanced: Annotated[
        bool,
        typer.Option(
            "--enhanced/--no-enhanced",
            "-e",
            help=HELP.analyze.enhanced,
        ),
    ] = True,
    update_all: Annotated[
        bool,
        typer.Option(
            "--update-all",
            "-u",
            help=HELP.analyze.force,
        ),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-x", help=HELP.analyze.explain),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Analyze all repository files under target path and save metadata to .data/analysis/."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("analyze")
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_analyze_path
        from devops_cli.dry_run.requests import render_request_plan

        planned = plan_ai_analyze_path(target)
        render_request_plan(f"Plan for AI analyze path on '{target}'", planned)
        return
    repo = find_repo_root()
    target_abs = target.resolve() if target.is_absolute() else (repo / target).resolve()

    if not target_abs.exists():
        print_error(MESSAGES.analyze.path_not_exists.format(path=target), prefix=False)
        raise typer.Exit(1)

    if not (target_abs == repo or target_abs.is_relative_to(repo)):
        print_error(
            f"Target path '{target}' is outside the repository root '{repo}'.", prefix=False
        )
        raise typer.Exit(1)

    collected_paths = list_repo_files(target_abs)
    if pattern and pattern != "*":
        collected_paths = [p for p in collected_paths if fnmatch.fnmatch(p.name, pattern)]

    ai_client = None
    if enhanced and not (dry_run or is_dry_run()):
        try:
            from devops_cli.ai.client import get_llm_client
            from devops_cli.config.settings import load_settings

            settings = load_settings()
            ai_client = get_llm_client("metadata", settings=settings)
            print_info(
                f"[muted]Analyzing with AI backend: [accent]{ai_client.backend_info}[/accent]...[/muted]",
                prefix=False,
            )
        except Exception:  # noqa: BLE001
            ai_client = None

    ref_str = str(target.relative_to(repo)) if target_abs != repo else repo.name
    sanitized_ref = sanitize_reference(ref_str, repo)
    existing_file_metas: dict[str, FileAnalysisMeta] = {}
    analysis_dir = analysis_directory(repo)
    out_file_path = analysis_dir / f"path-{sanitized_ref}-metadata.json"

    if enhanced and not update_all and out_file_path.exists():
        try:
            existing_data = json.loads(out_file_path.read_text(encoding="utf-8"))
            existing_payload = AnalysisMetadata.model_validate(existing_data)
            existing_file_metas = {f.path: f for f in existing_payload.files}
        except Exception:  # noqa: BLE001
            existing_file_metas = {}

    file_metas: list[FileAnalysisMeta] = []
    for p in collected_paths:
        meta = _process_single_repo_file_meta(p, repo, enhanced, existing_file_metas, ai_client)
        if meta is not None:
            file_metas.append(meta)

    title = f"{repo.name} path analysis: {ref_str}"
    out_file = save_analysis_metadata(
        "path", ref_str, title, file_metas, repo, enhanced=enhanced, dry_run=dry_run
    )

    if not (dry_run or is_dry_run()):
        payload_data = json.loads(out_file.read_text(encoding="utf-8"))
        _render_analysis_summary(AnalysisMetadata.model_validate(payload_data), out_file)


# =============================================================================
# Command: devops analyze branch
# =============================================================================


@dry_run_class("request-plan")
@app.command(name="branch")
def analyze_branch(
    branch: Annotated[str | None, typer.Argument(help=HELP.analyze.target_branch)] = None,
    base: Annotated[
        str, typer.Option("--base", "-b", help=HELP.options.base_branch)
    ] = CONST_GIT_MAIN_BRANCH,
    enhanced: Annotated[
        bool,
        typer.Option(
            "--enhanced/--no-enhanced",
            "-e",
            help=HELP.analyze.enhanced,
        ),
    ] = True,
    update_all: Annotated[
        bool,
        typer.Option(
            "--update-all",
            "-u",
            help=HELP.analyze.force,
        ),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-x", help=HELP.analyze.explain),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Analyze a git branch diff against base and save metadata to .data/analysis/."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("analyze")
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_analyze_branch
        from devops_cli.dry_run.requests import render_request_plan

        planned = plan_ai_analyze_branch(branch)
        render_request_plan(f"Plan for AI analyze branch '{branch or '<current-branch>'}'", planned)
        return
    from devops_cli.git.operations import list_branches, list_changed_files, resolve_merge_base

    repo = find_repo_root()
    target_branch = branch or list_branches(repo).current
    if not target_branch:
        print_error(MESSAGES.analyze.git_branch_failed, prefix=False)
        raise typer.Exit(1)

    ai_client = None
    if enhanced:
        try:
            from devops_cli.ai.client import get_llm_client
            from devops_cli.config.settings import load_settings

            settings = load_settings()
            ai_client = get_llm_client("metadata", settings=settings)
            print_info(
                f"[muted]Analyzing with AI backend: [accent]{ai_client.backend_info}[/accent]...[/muted]",
                prefix=False,
            )
        except Exception:  # noqa: BLE001
            ai_client = None

    sanitized_ref = sanitize_reference(target_branch, repo)
    sanitized_base = sanitize_reference(base, repo) if base else "default"
    cache_ref = f"{sanitized_ref}-base-{sanitized_base}"
    existing_file_metas: dict[str, FileAnalysisMeta] = {}
    analysis_dir = analysis_directory(repo)
    out_file_path = analysis_dir / f"branch-{cache_ref}-metadata.json"

    if enhanced and not update_all and out_file_path.exists():
        try:
            existing_data = json.loads(out_file_path.read_text(encoding="utf-8"))
            existing_payload = AnalysisMetadata.model_validate(existing_data)
            existing_file_metas = {f.path: f for f in existing_payload.files}
        except Exception:  # noqa: BLE001
            existing_file_metas = {}

    # The merge base is where `git diff base...target` starts; without one, base itself.
    base_revision = resolve_merge_base(repo, base, target_branch) or base
    file_metas: list[FileAnalysisMeta] = []
    for change in list_changed_files(repo, base_revision, target_branch):
        meta = _process_single_branch_file_meta(
            change, enhanced, existing_file_metas, repo, ai_client, base_revision
        )
        if meta is not None:
            file_metas.append(meta)

    title = f"{repo.name} branch analysis: {target_branch} vs {base}"
    out_file = save_analysis_metadata(
        "branch", cache_ref, title, file_metas, repo, enhanced=enhanced
    )

    payload_data = json.loads(out_file.read_text(encoding="utf-8"))
    _render_analysis_summary(AnalysisMetadata.model_validate(payload_data), out_file)


# =============================================================================
# Command: devops analyze pr
# =============================================================================


@dry_run_class("request-plan")
@app.command(name="pr")
def analyze_pr(  # noqa: C901
    pr_number: Annotated[int, typer.Argument(help=HELP.analyze.pr_number)],
    enhanced: Annotated[
        bool,
        typer.Option(
            "--enhanced/--no-enhanced",
            "-e",
            help=HELP.analyze.enhanced,
        ),
    ] = True,
    update_all: Annotated[
        bool,
        typer.Option(
            "--update-all",
            "-u",
            help=HELP.analyze.force,
        ),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option("--explain", "-x", help=HELP.analyze.explain),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Analyze a GitHub Pull Request and save metadata to .data/analysis/."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("analyze")
        return
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_analyze_pr
        from devops_cli.dry_run.requests import render_request_plan

        planned = plan_ai_analyze_pr(pr_number)
        render_request_plan(f"Plan for AI analyze PR #{pr_number}", planned)
        return
    from devops_cli.github.session import get_github_session

    repo = find_repo_root()
    session = get_github_session()

    ai_client = None
    if enhanced:
        try:
            from devops_cli.ai.client import get_llm_client

            settings = load_settings()
            ai_client = get_llm_client("metadata", settings=settings)
            print_info(
                f"[muted]Analyzing with AI backend: [accent]{ai_client.backend_info}[/accent]...[/muted]",
                prefix=False,
            )
        except Exception:  # noqa: BLE001
            ai_client = None

    repo_name = get_repo_origin_name(repo)
    if not repo_name:
        from devops_cli.core.repo import get_repo_origin_name as _get_origin

        repo_name = _get_origin(repo)
    if not repo_name:
        print_error(MESSAGES.analyze.github_origin_failed, prefix=False)
        raise typer.Exit(1)

    pull = session.client.get_pull(repo_name, pr_number)
    # Use the compare of the base branch and head first (preserving squash-merge scope), and fall
    # back to `pulls/{number}/files` when a merged PR's head is already on the base branch (#5397).
    compared, _ = session.client.get_pull_comparison(repo_name, pr_number, pull)
    if compared.truncated:
        print_warning(
            MESSAGES.analyze.pr_compare_at_file_limit.format(
                number=pr_number, limit=CONST_GITHUB_COMPARE_FILES_LIMIT
            ),
            prefix=False,
        )
    pull_files = compared.files
    file_metas: list[FileAnalysisMeta] = []

    for f_file in pull_files:
        path = f_file.filename
        if not path or ".." in path or path.startswith(("/", "\\")):
            continue
        from devops_cli.core.paths import safe_resolve_subpath

        try:
            file_path = safe_resolve_subpath(repo, path)
        except Exception:  # noqa: BLE001, S112
            continue
        status = f_file.status
        if file_path.exists() and status != "removed":
            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
                from devops_cli.ai.analyze.outlines import analyze_single_file

                meta = analyze_single_file(
                    path,
                    content,
                    file_path.stat().st_size,
                    change_type=status,
                    enhanced=enhanced,
                    repo_root=repo,
                    ai_client=ai_client,
                )
                file_metas.append(meta)
                continue
            except Exception:  # noqa: BLE001, S110
                pass

        file_metas.append(
            FileAnalysisMeta(
                path=path,
                size_bytes=f_file.changes,
                line_count=f_file.additions,
                char_count=f_file.changes,
                language=detect_language(path),
                primary_purpose=f"PR file {Path(path).name}",
                key_symbols=[],
                dependencies=[],
                change_type=status,
                pseudocode=None,
                last_updated=None,
                complexity_score=None,
            )
        )

    title = f"{repo.name} PR #{pr_number} analysis: {pull.title}"
    ref_str = str(pr_number)
    out_file = save_analysis_metadata("pr", ref_str, title, file_metas, repo, enhanced=enhanced)

    payload_data = json.loads(out_file.read_text(encoding="utf-8"))
    _render_analysis_summary(AnalysisMetadata.model_validate(payload_data), out_file)
