"""RAG (Retrieval-Augmented Generation) management commands."""

from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

import dns.exception
import dns.name
import typer

from devops_cli.config.constants import (
    CONST_GIT_DIR_NAME,
    CONST_GIT_REMOTE_ORIGIN,
    CONST_GITHUB_HOSTS,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_SSH_RESOLVE_TIMEOUT_SECONDS,
)
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_RAG_RESEARCH_COLLECTION,
    DEFAULT_TABLE_FORMAT,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError, GitOperationError
from devops_cli.lang import ERRORS, HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_section,
    print_success,
    print_syntax_panel,
    print_table,
    print_warning,
    progress_context,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.security.sanitizer import redact_text

logger = logging.getLogger(__name__)

app = new_typer(
    help=HELP.rag.app,
    no_args_is_help=True,
)


@app.callback(invoke_without_command=True)
@dry_run_class("no-external-request")
def rag_main(
    ctx: typer.Context,
    explain: Annotated[
        bool,
        typer.Option(
            "--explain",
            "-e",
            help=HELP.rag.explain,
        ),
    ] = False,
) -> None:
    """Manage RAG vector embeddings, indexing, and semantic code search (Qdrant)."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        raise typer.Exit(0)


# =============================================================================
# Command: devops rag index
# =============================================================================


def _checkout_root(path: Path) -> Path | None:
    """The nearest folder from `path` upward that holds a `.git` entry, a directory or a file,
    or None when `path` is in no git checkout."""
    start = path if path.is_dir() else path.parent
    return next((p for p in (start, *start.parents) if (p / CONST_GIT_DIR_NAME).exists()), None)


def _origin_url(root: Path) -> str | None:
    """The URL that `origin` of the checkout at `root` fetches from, or None without an origin.

    Raises:
        GitOperationError: Git exits with a status other than 0.
    """
    from devops_cli.git.operations import git_argv

    proc = run_subprocess(git_argv(root, "remote", "-v"), quiet=True, local_read=True)
    if proc.returncode != 0:
        raise GitOperationError(
            proc.stderr.strip() or ERRORS.rag.git_remote_failed.format(status=proc.returncode),
            operation="remote",
        )
    suffix = " (fetch)"
    for line in proc.stdout.splitlines():
        name, _, url = line.partition("\t")
        if name == CONST_GIT_REMOTE_ORIGIN and url.endswith(suffix):
            return url.removesuffix(suffix)
    return None


@dataclass(frozen=True)
class _Origin:
    """The parts of a remote URL that tell its host: `host` has no upper case and no trailing dot,
    `path` follows the host, and `ssh` is true for a remote in SSH form."""

    host: str
    path: str
    ssh: bool


# A host name that is safe to give to `ssh -G` and to a `Match exec` line of the SSH configuration.
_PLAIN_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")


def _bare_host(host: str | None) -> str:
    """`host` in lower case, with no final dot: `GitHub.com.` and `github.com` name one host.

    Raises:
        GitOperationError: `host` is no valid DNS name, such as a name with an empty label.
    """
    if not host:
        return ""
    try:
        name = dns.name.from_text(host)
    except dns.exception.DNSException as exc:
        raise GitOperationError(
            ERRORS.rag.origin_host_not_plain.format(host=host), operation="remote"
        ) from exc
    return name.to_text(omit_final_dot=True).lower()


def _parse_origin(url: str) -> _Origin:
    """Split the remote `url` into host, path and form.

    A remote is a URL (`https://host/owner/name`, `ssh://user@host:port/owner/name`), the scp-style
    `user@host:owner/name`, or a path of the file system. Git reads a remote as scp-style when a
    colon comes before the first slash and no `//` follows it. A remote is in SSH form when it is
    an scp-style remote or its URL scheme holds `ssh`. A path has no host.

    Raises:
        ValueError: `url` is a URL that the standard library cannot parse.
    """
    authority, separator, path = url.partition(":")
    if separator and "/" not in authority and not path.startswith("//"):
        return _Origin(_bare_host(urlsplit("//" + authority).hostname), path, True)
    parts = urlsplit(url)
    return _Origin(_bare_host(parts.hostname), parts.path, "ssh" in parts.scheme.lower())


def _ssh_hostname(host: str) -> str:
    """The host that OpenSSH connects to for `host`, as `ssh -G` prints it. `host` can be an alias
    of the SSH configuration of the user. The command reads the configuration and uses no network.

    Raises:
        GitOperationError: `host` is no plain host name, `ssh -G` exits with a status other
            than 0, or its output has no `hostname` line.
        subprocess.TimeoutExpired: `ssh -G` runs longer than the time limit.
    """
    if not _PLAIN_HOST.fullmatch(host):
        raise GitOperationError(ERRORS.rag.origin_host_not_plain.format(host=host), operation="ssh")
    proc = run_subprocess(
        ["ssh", "-G", "--", host],
        quiet=True,
        local_read=True,
        timeout=CONST_SSH_RESOLVE_TIMEOUT_SECONDS,
    )
    if proc.returncode != 0:
        reason = proc.stderr.strip()[:200] or "no message"
        raise GitOperationError(
            ERRORS.rag.ssh_resolve_failed.format(host=host, status=proc.returncode, reason=reason),
            operation="ssh",
        )
    for line in proc.stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "hostname" and value.strip():
            return _bare_host(value.strip())
    raise GitOperationError(ERRORS.rag.ssh_resolve_no_hostname.format(host=host), operation="ssh")


def _github_repository(url: str) -> str | None:
    """The `owner/name` of the GitHub repository at the remote `url`, or None for another host.

    The host is on GitHub when it is one of `CONST_GITHUB_HOSTS`. A remote in SSH form with
    another host can use an alias of the SSH configuration, so `ssh -G` gives its real host. A web,
    git or path remote with another host has no alias, and its repository is foreign.

    Raises:
        ValueError: `url` is a URL that the standard library cannot parse.
        GitOperationError: `ssh -G` cannot name the host, or `url` is on GitHub and its path is
            no `owner/name`.
        subprocess.TimeoutExpired: `ssh -G` runs longer than the time limit.
    """
    origin = _parse_origin(url)
    host = origin.host
    if origin.ssh and host not in CONST_GITHUB_HOSTS:
        host = _ssh_hostname(host)
    if host not in CONST_GITHUB_HOSTS:
        return None
    segments = [segment for segment in origin.path.split("/") if segment]
    if len(segments) != 2:
        raise GitOperationError(
            ERRORS.rag.origin_path_no_repository.format(path=origin.path), operation="remote"
        )
    return f"{segments[0]}/{segments[1].removesuffix('.git')}"


def _index_visibility(target_path: Path) -> str:
    """The visibility that `rag index` stamps on the points of `target_path`.

    A git checkout with an origin on GitHub takes the visibility that GitHub reports for that
    origin. An SSH origin can name GitHub through an alias, so `ssh -G` resolves its host. A
    checkout that git cannot read, or an SSH host that `ssh -G` cannot resolve, gives `private`,
    so a private repository never reads as public. A path in no checkout, a checkout with no
    origin and an origin on another host keep `public`: they name no GitHub repository to ask.
    """
    root = _checkout_root(target_path)
    if root is None:
        return "public"
    try:
        url = _origin_url(root)
        repository = None if url is None else _github_repository(url)
    except (GitOperationError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print_warning(
            MESSAGES.rag.visibility_unread.format(path=root, reason=redact_text(str(exc))[:256]),
            prefix=False,
            safe=True,
        )
        return "private"
    if repository is None:
        return "public"
    from devops_cli.ai.rag.ingest import read_repo_visibility
    from devops_cli.github.rate_limiter import run_gh

    return read_repo_visibility(repository, run_gh)


def _warn_of_a_bare_private_name(visibility: str, project: str) -> None:
    """Warn when private points carry a project name that is no `owner/name`: a search shows
    private points only to a task whose repository equals the project name, so no task sees
    them."""
    if visibility == "private" and "/" not in project:
        print_warning(
            MESSAGES.rag.private_project_name.format(project=project), prefix=False, safe=True
        )


@app.command("index")
@dry_run_class("request-plan")
def index_cmd(
    path: Annotated[
        Path,
        typer.Argument(
            help=HELP.rag.target,
        ),
    ] = DEFAULT_CURRENT_PATH,
    project: Annotated[
        str | None,
        typer.Option("--project", "-p", help=HELP.rag.project),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.options.force),
    ] = False,
    explain: Annotated[
        bool,
        typer.Option(
            "--explain",
            "-e",
            help=HELP.rag.explain,
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Scan and index workspace code and documentation into Qdrant vector database."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        return
    target_path = path.resolve()
    if not target_path.exists():
        print_error(ERRORS.rag.path_not_found.format(path=target_path), prefix=False)
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_index
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_index(
            path=target_path,
            project=project,
            force=force,
        )
        render_request_plan(f"Plan for AI RAG index on '{target_path}'", plan)
        return

    from devops_cli.ai.rag.indexer import WorkspaceIndexer, resolve_rag_components

    qdrant, embedder, collection = resolve_rag_components()

    if not qdrant.is_alive():
        print_error(
            MESSAGES.rag.cannot_connect_qdrant.format(url=qdrant.base_url),
            prefix=False,
        )
        raise typer.Exit(1)

    indexer = WorkspaceIndexer(qdrant=qdrant, embedder=embedder, collection=collection)
    visibility = _index_visibility(target_path)
    # Without --project, the indexer names the points after the indexed folder.
    _warn_of_a_bare_private_name(visibility, project or target_path.name or "default")

    print_section(
        f" [accent]RAG Workspace Indexer[/accent]  "
        f"[muted]Qdrant: {qdrant.base_url} | Model: {embedder.model}[/muted] ",
        style="accent",
    )

    with progress_context("Scanning files...", multi_stage=True) as update_progress:

        def _on_progress(desc: str, current: int, total: int) -> None:
            pct = (current / max(1, total)) * 100
            update_progress(f"{desc} ({current}/{total})", pct)

        results = indexer.index_workspace(
            target_path,
            project=project,
            force=force,
            visibility=visibility,
            progress_callback=_on_progress,
        )

    removed_count = results["removed_files"]
    removed_msg = f", pruned {removed_count} deleted file(s)" if removed_count else ""
    print_success(
        f"Indexed {results['indexed_files']} files ({results['total_chunks']} chunks) "
        f"into '{collection}'{removed_msg}"
    )


# =============================================================================
# Command: devops ai rag query
# =============================================================================


def _print_query_results(query: str, results: list[Any]) -> None:
    """Print one panel for each search result, with its file, lines, language and score."""
    print_section(
        f" [accent]RAG Semantic Search[/accent]: '{query}' ({len(results)} matches) ",
        style="accent",
    )

    for idx, r in enumerate(results, 1):
        chunk = r.chunk
        proj_tag = f"[{chunk.project_name}] " if chunk.project_name != "default" else ""
        title = (
            f"[bold][accent]#{idx}[/accent][/bold] {proj_tag}[status.ok]{chunk.file_path}[/status.ok]:"
            f"[status.warn]{chunk.start_line}-{chunk.end_line}[/status.warn] "
            f"([accent]{chunk.language}[/accent], Score: [accent]{r.score:.3f}[/accent])"
        )
        if chunk.section_path:
            title += f" [muted]path: {' > '.join(chunk.section_path)}[/muted]"
        elif chunk.symbol_names:
            title += f" [muted]symbols: {', '.join(chunk.symbol_names)}[/muted]"

        print_syntax_panel(
            chunk.content,
            language=chunk.language,
            title=title,
            border_style="accent",
            line_numbers=True,
            start_line=chunk.start_line,
        )


@app.command("query")
@dry_run_class("request-plan")
def query(
    query: Annotated[str, typer.Argument(help=HELP.rag.query)],
    project: Annotated[
        str | None,
        typer.Option("--project", "-p", help=HELP.rag.query_project),
    ] = None,
    language: Annotated[
        str | None,
        typer.Option("--language", "-l", help=HELP.options.language),
    ] = None,
    category: Annotated[
        str | None,
        typer.Option("--category", "-c", help=HELP.rag.category),
    ] = None,
    top_k: Annotated[
        int | None,
        typer.Option("--top-k", "-k", help=HELP.rag.top_k),
    ] = None,
    file_filter: Annotated[
        str | None,
        typer.Option("--file", "-f", help=HELP.rag.file_filter),
    ] = None,
    explain: Annotated[
        bool,
        typer.Option("--explain", help=HELP.rag.explain),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Perform semantic search across indexed workspace code and documentation."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        return
    rag_settings = load_settings().ai.rag
    top_k = rag_settings.top_k if top_k is None else top_k
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_query
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_query(
            query=query,
            project=project,
            language=language,
            category=category,
            top_k=top_k,
            file_filter=file_filter,
        )
        render_request_plan(f"Plan for AI RAG query '{query}'", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components
    from devops_cli.ai.rag.qdrant import QdrantCollectionNotFoundError
    from devops_cli.ai.rag.retriever import SemanticRetriever

    qdrant, embedder, collection = resolve_rag_components()

    if not qdrant.is_alive():
        print_error(ERRORS.rag.cannot_connect_store.format(url=qdrant.base_url), prefix=False)
        raise typer.Exit(1)

    retriever = SemanticRetriever(
        qdrant=qdrant,
        embedder=embedder,
        collection=collection,
        default_top_k=top_k,
    )
    try:
        results = retriever.search(
            query,
            top_k=top_k,
            project=project,
            language=language,
            category=category,
            file_filter=file_filter,
        )
    except QdrantCollectionNotFoundError as exc:
        print_error(MESSAGES.rag.index_unavailable, prefix=False)
        raise typer.Exit(1) from exc

    if not results:
        print_warning(MESSAGES.rag.no_matching_query.format(query=query), prefix=False)
        return

    _print_query_results(query, results)


# =============================================================================
# Command: devops rag status
# =============================================================================


def _extract_payload_field(sample_pts: Any, field: str) -> str | None:
    if isinstance(sample_pts, list) and sample_pts and isinstance(sample_pts[0], dict):
        payload = sample_pts[0].get("payload")
        if isinstance(payload, dict):
            val = payload.get(field)
            return str(val) if isinstance(val, str) else None
    return None


def _newest_index_time(qdrant: Any, coll_name: str) -> str:
    """The `indexed_at` time of the newest point of the collection, or `—` when Qdrant cannot say.

    An index run writes only the chunks that changed, so the first point of an unordered scroll
    can come from any older run (#6774). Qdrant orders the scroll by the datetime index of
    `indexed_at` that each index run creates, and refuses the order before that run.
    """
    try:
        newest = qdrant.scroll_points(coll_name, limit=1, order_by="indexed_at", descending=True)
    except DevOpsCLIError as exc:
        logger.debug("Failed reading the newest point of collection %s: %s", coll_name, exc)
        return "—"
    idx_at = _extract_payload_field(newest, "indexed_at")
    return idx_at[:19].replace("T", " ") if idx_at else "—"


def _render_collection_row(qdrant: Any, coll_name: str) -> list[str]:
    """Extract summary row for a single collection."""
    info = qdrant.get_collection_info(coll_name) if hasattr(qdrant, "get_collection_info") else {}
    pts = (
        info.get("points_count")
        or info.get("vectors_count")
        or info.get("indexed_vectors_count")
        or 0
    )
    params = (
        info.get("config", {}).get("params", {}) if isinstance(info.get("config"), dict) else {}
    )
    vec_params = params.get("vectors", {}) if isinstance(params, dict) else {}
    v_size = info.get("vector_size") or (
        vec_params.get("size", 0) if isinstance(vec_params, dict) else 0
    )
    c_status = info.get("status", "ok")

    model, last_indexed = "—", "—"
    if hasattr(qdrant, "scroll_points") and pts > 0:
        try:
            sample = qdrant.scroll_points(coll_name, limit=1)
            model = _extract_payload_field(sample, "embedding_model") or "—"
            last_indexed = _newest_index_time(qdrant, coll_name)
        except (
            DevOpsCLIError,
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            AttributeError,
            TypeError,
        ) as exc:
            logger.debug("Failed extracting metadata for collection %s: %s", coll_name, exc)

    return [coll_name, str(pts), model, str(v_size), last_indexed, str(c_status)]


def _render_collections_table(qdrant: Any, collections: list[str]) -> None:
    """Build and print summary table of active Qdrant vector collections."""
    rows = [_render_collection_row(qdrant, coll_name) for coll_name in collections]

    print_table(
        title="Active Vector Collections",
        columns=[
            ("Collection", "accent"),
            ("Points", "right"),
            "Embedding Model",
            ("Dimension", "right"),
            "Last Indexed",
            "Status",
        ],
        rows=rows,
    )


def _research_collection_label(qdrant: Any, is_alive: bool) -> str:
    """Name the research collection and its point count (#3906).

    The row names `devops_research` before its first point exists, so an empty collection reads
    as `0 points` and no reader takes a missing row for a missing store.
    """
    if not is_alive:
        return DEFAULT_RAG_RESEARCH_COLLECTION
    count = qdrant.count_points(DEFAULT_RAG_RESEARCH_COLLECTION)
    unit = "point" if count == 1 else "points"
    return f"{DEFAULT_RAG_RESEARCH_COLLECTION} ({count} {unit})"


@app.command("status")
@dry_run_class("request-plan")
def status_cmd(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display status of vector database collections and embedding configurations."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_status
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_status()
        render_request_plan("Plan for AI RAG status", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, embedder, collection = resolve_rag_components()
    settings = load_settings()

    is_alive = qdrant.is_alive()
    status_str = (
        "[status.ok]✓ online[/status.ok]" if is_alive else "[status.error]✗ offline[/status.error]"
    )
    version_str = "—"
    if is_alive:
        try:
            version_str = qdrant.get_server_version() or "—"
        except Exception:  # noqa: BLE001
            version_str = "—"

    rows = [
        ["Qdrant Endpoint", qdrant.base_url],
        ["Qdrant Status", status_str],
        ["Qdrant Version", version_str],
        ["Embedding Provider", settings.ai.provider],
        ["Embedding Model", embedder.model],
        ["Collection", collection],
        ["Research Collection", _research_collection_label(qdrant, is_alive)],
        ["RAG Enabled", str(settings.ai.rag.enabled)],
    ]

    print_table(
        title="RAG Vector Store Status",
        columns=[("Setting", "accent"), "Value"],
        rows=rows,
    )

    if is_alive:
        try:
            collections = qdrant.list_collections()
            if collections:
                _render_collections_table(qdrant, collections)
        except Exception as exc:  # noqa: BLE001
            print_warning(ERRORS.rag.fetch_details_failed.format(exc=exc), prefix=False)


# =============================================================================
# Command: devops rag clear
# =============================================================================


@app.command("clear")
@dry_run_class("request-plan")
def clear_cmd(
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.options.force),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Clear the vector index collection from Qdrant."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_clear
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_clear(force=force)
        render_request_plan("Plan for AI RAG clear", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, _, collection = resolve_rag_components()

    if not qdrant.is_alive():
        print_error(ERRORS.rag.cannot_connect_store.format(url=qdrant.base_url), prefix=False)
        raise typer.Exit(1)

    if not force:
        confirm = typer.confirm(f"Are you sure you want to clear collection: {collection}?")
        if not confirm:
            print_info(MESSAGES.rag.operation_cancelled, prefix=False)
            return

    qdrant.delete_collection(collection)
    print_success(MESSAGES.rag.cleared_collection.format(coll=collection))

    # Remove local cache
    from devops_cli.config.constants import (
        CONST_INDEX_CACHE_FILENAME,
        CONST_INDEX_COUNTS_FILENAME,
    )
    from devops_cli.core.repo import resolve_data_path

    rag_dir = resolve_data_path(load_settings().data.rag_dir)
    cache_file = rag_dir / CONST_INDEX_CACHE_FILENAME
    if cache_file.exists():
        cache_file.unlink()
        print_success(MESSAGES.rag.reset_cache_success)
    counts_file = rag_dir / CONST_INDEX_COUNTS_FILENAME
    if counts_file.exists():
        counts_file.unlink()


# =============================================================================
# Command: devops rag drift
# =============================================================================


def _print_drift_file_lists(report: Any) -> None:
    """Print lists of new, stale, and deleted files."""
    if report.new_files:
        print_info(
            f"[accent]New files ({len(report.new_files)}):[/accent] "
            + ", ".join(report.new_files[:10])
            + ("..." if len(report.new_files) > 10 else ""),
            prefix=False,
        )
    if report.stale_files:
        print_warning(
            f"Stale files ({len(report.stale_files)}): "
            + ", ".join(report.stale_files[:10])
            + ("..." if len(report.stale_files) > 10 else "")
        )
    if report.deleted_files:
        print_info(
            f"[status.error]Deleted files ({len(report.deleted_files)}):[/status.error] "
            + ", ".join(report.deleted_files[:10])
            + ("..." if len(report.deleted_files) > 10 else ""),
            prefix=False,
        )


def _render_drift_report(
    report: Any,
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render RAG drift report in requested format or rich text format."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.to_dict(), resolved)
        return

    status_str = (
        "[status.ok]Clean (0% drift)[/status.ok]"
        if report.drift_score == 0
        else f"[status.warn]{int(report.drift_score * 100)}% drift[/status.warn]"
    )
    print_info(
        f"[bold]RAG Index Drift[/bold]: {status_str} (Project: {report.project}, {report.synced_files}/{report.total_files} synced)\n",
        prefix=False,
    )
    if report.git_commit_drift:
        print_warning(
            f"Git commit HEAD has drifted from indexed commit: {report.last_indexed_commit} -> {report.current_head_commit}"
        )
    _print_drift_file_lists(report)
    if report.reindexed_files > 0:
        print_success(f"Auto-synced {report.reindexed_files} file(s) into Qdrant.")


@app.command("drift")
@dry_run_class("request-plan")
def drift_cmd(
    path: Annotated[
        Path,
        typer.Argument(help=HELP.rag.target),
    ] = DEFAULT_CURRENT_PATH,
    auto_sync: Annotated[
        bool,
        typer.Option("--auto-sync", "--reindex", "-s", help=HELP.rag.auto_sync),
    ] = False,
    fail_on_drift: Annotated[
        bool,
        typer.Option("--fail-on-drift", help=HELP.rag.fail_on_drift),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-r", help=HELP.rag.repo),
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
    """Detect staleness and drift between the working tree and the Qdrant vector index."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_drift
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_drift(
            path=path,
            auto_sync=auto_sync,
            fail_on_drift=fail_on_drift,
        )
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in plan]}, resolved)
            return
        render_request_plan(f"Plan for AI RAG drift on '{path}'", plan)
        return

    from devops_cli.ai.rag.drift import RAGDriftDetector

    detector = RAGDriftDetector(root_dir=path, project=repo)
    report = detector.detect_and_sync(auto_sync=auto_sync)
    _render_drift_report(report, output_format=output_format, json_output=json_output)

    if fail_on_drift and (report.drift_score > 0.0 or report.git_commit_drift):
        raise typer.Exit(code=1)


def _ingest_status(result: Any) -> str:
    """The status cell of one repository: what the pass did with it."""
    if result.stopped:
        left = "no file read" if result.files_left is None else f"files left: {result.files_left}"
        return f"[status.warn]stopped, {left}[/status.warn]"
    if not result.success:
        return "[status.error]failed[/status.error]"
    return "[muted]unchanged[/muted]" if result.skipped else "[status.ok]indexed[/status.ok]"


def _render_ingest_results(
    results: list[Any],
    output_format: str = DEFAULT_TABLE_FORMAT,
    json_output: bool = False,
) -> None:
    """Render RAG repository ingestion results table or serialized data."""
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        data = [
            {
                "repo": r.repo,
                "branch": r.branch,
                "head": r.head,
                "visibility": r.visibility,
                "success": r.success,
                "stopped": r.stopped,
                "files_left": r.files_left,
            }
            for r in results
        ]
        emit_serialized(data, resolved)
        return

    rows = [
        [
            r.repo,
            r.branch or "-",
            r.head[:8] if r.head else "-",
            r.visibility or "public",
            _ingest_status(r),
        ]
        for r in results
    ]
    print_table(
        title="RAG Repository Ingestion",
        columns=[
            ("Repository", "accent"),
            "Branch",
            "Head",
            "Visibility",
            "Status",
        ],
        rows=rows,
    )
    succeeded = sum(1 for r in results if r.success)
    total = len(results)
    print_success(MESSAGES.rag.ingest_complete.format(succeeded=succeeded, total=total))


@app.command("ingest")
@dry_run_class("request-plan")
def ingest_cmd(
    repo: Annotated[
        list[str] | None,
        typer.Option(
            "--repo",
            "-r",
            help=HELP.rag.repo,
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
    explain: Annotated[
        bool,
        typer.Option(
            "--explain",
            "-e",
            help=HELP.rag.explain,
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Index managed git repositories into the RAG vector collection."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_ingest
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_ingest(repo=repo)
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in plan]}, resolved)
            return
        render_request_plan("Plan for AI RAG ingest on managed repositories", plan)
        return

    from devops_cli.ai.rag.ingest import pass_end, run_ingest_pass

    results = run_ingest_pass(repo_filter=repo, stop_at=pass_end())
    _render_ingest_results(results, output_format=output_format, json_output=json_output)


# =============================================================================
# Command: devops rag eval
# =============================================================================


def _matches_eval_corpus(path: str) -> bool:
    """Match the pinned corpus selection recorded in `tests/fixtures/kb_gold_set/evalset.json`."""
    if "/" not in path and path.endswith(".md") and path != "CHANGELOG.md":
        return True
    if path.startswith(("docs/", "openspec/specs/", "src/devops_cli/")) and path.endswith(".md"):
        return True
    if path.startswith(("k8s/", "tf/")) and path.count("/") == 1 and path.endswith(".md"):
        return True
    py_prefixes = (
        "src/devops_cli/config/",
        "src/devops_cli/core/",
        "src/devops_cli/commands/",
        "src/devops_cli/github/",
        "src/devops_cli/roadmap/",
        "src/devops_cli/ai/rag/",
    )
    return path.startswith(py_prefixes) and path.endswith(".py")


def _eval_corpus_paths(checkout: Path, commit: str, eval_set: Any) -> list[str]:
    """Resolve repository-relative corpus paths at `commit`, falling back to eval relevant paths."""
    proc = run_subprocess(
        ["git", "ls-tree", "-r", "--name-only", commit],
        cwd=checkout,
        check=False,
        quiet=True,
    )
    if proc.returncode == 0 and proc.stdout:
        selected = [p for p in proc.stdout.splitlines() if _matches_eval_corpus(p)]
        if selected:
            return selected
    relevant_paths: set[str] = set()
    for item in eval_set.queries:
        relevant_paths.update(item.relevant.keys())
    return sorted(relevant_paths)


@app.command("eval")
@dry_run_class("request-plan")
def eval_cmd(
    arm: Annotated[
        str,
        typer.Option("--arm", help="Name of the retrieval arm recorded in the evaluation run"),
    ] = "rerank",
    eval_set: Annotated[
        Path,
        typer.Option(
            "--eval-set",
            help="Path to the pinned retrieval evaluation set JSON file",
        ),
    ] = Path("tests/fixtures/kb_gold_set/evalset.json"),
    compare: Annotated[
        Path | None,
        typer.Option(
            "--compare",
            help="Baseline RetrievalRunFile JSON to compare this arm against (paired delta, CI, p-value)",
        ),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Optional path to save the RetrievalRunFile JSON produced by this evaluation",
        ),
    ] = None,
    repo_root: Annotated[
        Path | None,
        typer.Option(
            "--repo-root",
            help="Git checkout holding the pinned corpus commit (defaults to the current checkout)",
        ),
    ] = None,
    top_k: Annotated[
        int,
        typer.Option("--top-k", "-k", help="Maximum hits kept per query (at most 10)"),
    ] = 10,
    hybrid: Annotated[
        bool,
        typer.Option(
            "--hybrid/--no-hybrid",
            help="Use Qdrant dense and content full-text hybrid fusion during evaluation",
        ),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run the pinned retrieval eval set through the active RAG retriever and compare against a baseline (#4972)."""
    from devops_cli.ai.benchmark.retrieval_eval import (
        compare_retrieval_runs,
        format_comparison_report,
        format_eval_report,
        load_eval_set,
        load_run_file,
        score_retrieval_run,
    )
    from devops_cli.ai.benchmark.retrieval_eval_runner import (
        load_pinned_corpus_documents,
        run_retrieval_eval,
    )
    from devops_cli.output import write_stdout

    if dry_run or is_dry_run():
        from devops_cli.dry_run import PlannedRequest, render_request_plan

        settings = load_settings()
        qdrant_url = (settings.qdrant.url or "<qdrant-url>").rstrip("/")
        gw_url = (settings.ai.gateway_url or settings.ai.api_base_url or "<gateway-url>").rstrip(
            "/"
        )
        planned = [
            PlannedRequest(method="READ", target=str(eval_set)),
            PlannedRequest(method="POST", target=f"{gw_url}/v1/embeddings"),
            PlannedRequest(method="PUT", target=f"{qdrant_url}/collections/eval_retrieval_<id>"),
            PlannedRequest(
                method="POST",
                target=f"{qdrant_url}/collections/eval_retrieval_<id>/points/query",
            ),
            PlannedRequest(method="POST", target=f"{gw_url}/v1/rerank"),
            PlannedRequest(method="DELETE", target=f"{qdrant_url}/collections/eval_retrieval_<id>"),
        ]
        if compare is not None:
            planned.append(PlannedRequest(method="READ", target=str(compare)))
        render_request_plan(f"Plan for AI RAG eval (arm={arm})", planned)
        return

    loaded_eval = load_eval_set(eval_set)
    checkout = repo_root or _checkout_root(Path.cwd()) or Path.cwd()
    corpus_paths = _eval_corpus_paths(checkout, loaded_eval.corpus_commit, loaded_eval)
    corpus_docs = load_pinned_corpus_documents(
        checkout,
        loaded_eval.corpus_commit,
        corpus_paths,
    )
    if not corpus_docs:
        print_error(
            f"No corpus documents could be read at commit {loaded_eval.corpus_commit} from {checkout}.",
            prefix=False,
        )
        raise typer.Exit(1)

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, embedder, _ = resolve_rag_components()
    run_file = run_retrieval_eval(
        loaded_eval,
        corpus_documents=corpus_docs,
        qdrant=qdrant,
        embedder=embedder,
        arm=arm,
        hybrid=hybrid,
        top_k=top_k,
        output_path=output,
    )

    score_report = score_retrieval_run(loaded_eval, run_file)
    write_stdout(format_eval_report(score_report))
    if compare is not None:
        baseline = load_run_file(compare)
        comparison = compare_retrieval_runs(loaded_eval, baseline, run_file)
        write_stdout("\n" + format_comparison_report(comparison))
