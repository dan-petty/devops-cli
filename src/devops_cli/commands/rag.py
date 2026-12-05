"""RAG (Retrieval-Augmented Generation) management commands."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated, Any

import typer

from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.config.defaults import (
    DEFAULT_CURRENT_PATH,
    DEFAULT_RAG_RESEARCH_COLLECTION,
    DEFAULT_TABLE_FORMAT,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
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
    include_kb: Annotated[
        bool,
        typer.Option(
            "--include-kb/--no-include-kb",
            help=HELP.rag.include_kb,
        ),
    ] = True,
    collection: Annotated[
        str | None,
        typer.Option("--collection", "-c", help=HELP.rag.collection),
    ] = None,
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
            include_kb=include_kb,
            collection=collection,
        )
        render_request_plan(f"Plan for AI RAG index on '{target_path}'", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, embedder, code_coll, docs_coll = resolve_rag_components()
    if collection:
        code_coll = collection
        docs_coll = collection

    if not qdrant.is_alive():
        print_error(
            MESSAGES.rag.cannot_connect_qdrant.format(url=qdrant.base_url),
            prefix=False,
        )
        raise typer.Exit(1)

    from devops_cli.ai.rag.indexer import WorkspaceIndexer

    indexer = WorkspaceIndexer(
        qdrant=qdrant,
        embedder=embedder,
        code_collection=code_coll,
        docs_collection=docs_coll,
    )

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
            include_kb=include_kb,
            visibility="public",
            progress_callback=_on_progress,
        )

    removed_count = results.get("removed_files", results.get("pruned_chunks", 0))
    removed_msg = f", pruned {removed_count} stale chunks" if removed_count > 0 else ""
    indexed_files = results.get("indexed_files", results.get("files_indexed", 0))
    chunks_count = results.get("total_chunks", results.get("chunks_indexed", 0))
    print_success(
        f"Indexed {indexed_files} files ({chunks_count} chunks) "
        f"into '{code_coll}' & '{docs_coll}'{removed_msg}"
    )


# =============================================================================
# Command: devops rag index-kb
# =============================================================================


@app.command("index-kb")
@dry_run_class("request-plan")
def index_kb_cmd(
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.options.force),
    ] = False,
    collection: Annotated[
        str | None,
        typer.Option("--collection", "-c", help=HELP.rag.collection),
    ] = None,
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
    """Index the bundled DevOps CLI Knowledge Base into Qdrant for RAG agent retrieval."""
    if explain:
        from devops_cli.ai.explain import render_explanation

        render_explanation("rag")
        return

    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_index_kb
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_index_kb(
            force=force,
            collection=collection,
        )
        render_request_plan("Plan for AI RAG index-kb", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, embedder, code_coll, docs_coll = resolve_rag_components()
    if collection:
        docs_coll = collection

    if not qdrant.is_alive():
        print_error(
            MESSAGES.rag.cannot_connect_qdrant.format(url=qdrant.base_url),
            prefix=False,
        )
        raise typer.Exit(1)

    from devops_cli.ai.rag.indexer import WorkspaceIndexer

    indexer = WorkspaceIndexer(
        qdrant=qdrant,
        embedder=embedder,
        code_collection=code_coll,
        docs_collection=docs_coll,
    )

    print_section(
        f" [accent]RAG Knowledge Base Indexer[/accent]  "
        f"[muted]Qdrant: {qdrant.base_url} | Model: {embedder.model}[/muted] ",
        style="accent",
    )

    with progress_context("Scanning knowledge base...", multi_stage=True) as update_progress:

        def _on_progress(desc: str, current: int, total: int) -> None:
            pct = (current / max(1, total)) * 100
            update_progress(f"{desc} ({current}/{total})", pct)

        results = indexer.index_knowledge_base(
            force=force,
            progress_callback=_on_progress,
        )

    indexed_files = results.get("indexed_files", results.get("files_indexed", 0))
    chunks_count = results.get("total_chunks", results.get("chunks_indexed", 0))
    print_success(
        f"Knowledge Base indexing complete! "
        f"Indexed [accent]{indexed_files}[/accent] KB file(s), "
        f"upserted [accent]{chunks_count}[/accent] chunk(s) "
        f"into [accent]{docs_coll}[/accent]."
    )


# =============================================================================
# Command: devops ai rag query / search
# =============================================================================


@app.command("query")
@app.command("search")
@dry_run_class("request-plan")
def search(
    query: Annotated[str, typer.Argument(help=HELP.rag.query)],
    project: Annotated[
        str | None,
        typer.Option("--project", "-p", help=HELP.rag.project),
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
    min_score: Annotated[
        float | None,
        typer.Option("--min-score", "-s", help=HELP.rag.min_score),
    ] = None,
    collection: Annotated[
        str | None,
        typer.Option("--collection", help=HELP.rag.collection),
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
    min_score = rag_settings.score_threshold if min_score is None else min_score
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_query
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_query(
            query=query,
            project=project,
            language=language,
            category=category,
            top_k=top_k,
            min_score=min_score,
            collection=collection,
            file_filter=file_filter,
        )
        render_request_plan(f"Plan for AI RAG query '{query}'", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, embedder, code_coll, docs_coll = resolve_rag_components()

    if not qdrant.is_alive():
        print_error(f"Cannot connect to Qdrant vector store at {qdrant.base_url}", prefix=False)
        raise typer.Exit(1)

    from devops_cli.ai.rag.kb_sync import ensure_knowledge_base_ready
    from devops_cli.ai.rag.retriever import SemanticRetriever

    retriever = SemanticRetriever(
        qdrant=qdrant,
        embedder=embedder,
        code_collection=code_coll,
        docs_collection=docs_coll,
        default_top_k=top_k,
        default_score_threshold=min_score,
    )

    ensure_knowledge_base_ready(qdrant, embedder, docs_coll, code_coll)
    results = retriever.search(
        query,
        top_k=top_k,
        score_threshold=min_score,
        collection=collection,
        project=project,
        language=language,
        category=category,
        file_filter=file_filter,
    )

    if not results:
        print_warning(f"No matching code/documentation found for query: {query!r}", prefix=False)
        return

    print_section(
        f" [accent]RAG Semantic Search[/accent]: '{query}' "
        f"({len(results)} matches, min_score={min_score}) ",
        style="accent",
    )

    for idx, r in enumerate(results, 1):
        chunk = r.chunk
        proj_tag = f"[{chunk.project_name}] " if chunk.project_name != "default" else ""
        final_score = r.rerank_score if r.rerank_score is not None else r.score
        title = (
            f"[bold][accent]#{idx}[/accent][/bold] {proj_tag}[status.ok]{chunk.file_path}[/status.ok]:"
            f"[status.warn]{chunk.start_line}-{chunk.end_line}[/status.warn] "
            f"([accent]{chunk.language}[/accent], Score: [accent]{final_score:.3f}[/accent], "
            f"Cosine: [accent]{r.vector_score:.3f}[/accent])"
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
    from devops_cli.config.constants import CONST_RAG_KB_PROJECT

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

    model, last_indexed, kb_digest = "—", "—", "—"
    if hasattr(qdrant, "scroll_points") and pts > 0:
        try:
            sample = qdrant.scroll_points(coll_name, limit=1)
            model = _extract_payload_field(sample, "embedding_model") or "—"
            last_indexed = _newest_index_time(qdrant, coll_name)

            kb_sample = qdrant.scroll_points(
                coll_name, filter_payload={"project_name": CONST_RAG_KB_PROJECT}, limit=1
            )
            raw_kb = _extract_payload_field(kb_sample, "kb_digest")
            kb_digest = raw_kb[:16] if raw_kb else "—"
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

    return [coll_name, str(pts), model, str(v_size), kb_digest, last_indexed, str(c_status)]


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
            "KB Digest",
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

    qdrant, embedder, code_coll, docs_coll = resolve_rag_components()
    settings = load_settings()

    is_alive = qdrant.is_alive()
    status_str = (
        "[status.ok]✓ online[/status.ok]" if is_alive else "[status.error]✗ offline[/status.error]"
    )

    rows = [
        ["Qdrant Endpoint", qdrant.base_url],
        ["Qdrant Status", status_str],
        ["Embedding Provider", settings.ai.provider],
        ["Embedding Model", embedder.model],
        ["Code Collection", code_coll],
        ["Docs Collection", docs_coll],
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
        except Exception as exc:
            print_warning(f"Could not fetch collection details: {exc}", prefix=False)


# =============================================================================
# Command: devops rag clear
# =============================================================================


@app.command("clear")
@dry_run_class("request-plan")
def clear_cmd(
    collection: Annotated[
        str | None,
        typer.Option("--collection", "-c", help=HELP.rag.collection),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.options.force),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Clear vector index collections from Qdrant."""
    if dry_run or is_dry_run():
        from devops_cli.ai.ai_plans import plan_ai_rag_clear
        from devops_cli.dry_run import render_request_plan

        plan = plan_ai_rag_clear(
            collection=collection,
            force=force,
        )
        render_request_plan("Plan for AI RAG clear", plan)
        return

    from devops_cli.ai.rag.indexer import resolve_rag_components

    qdrant, _, code_coll, docs_coll = resolve_rag_components()

    if not qdrant.is_alive():
        print_error(f"Cannot connect to Qdrant vector store at {qdrant.base_url}", prefix=False)
        raise typer.Exit(1)

    targets = [collection] if collection else list(dict.fromkeys([code_coll, docs_coll]))

    if not force:
        confirm = typer.confirm(
            f"Are you sure you want to clear collections: {', '.join(targets)}?"
        )
        if not confirm:
            print_info(MESSAGES.rag.operation_cancelled, prefix=False)
            return

    for coll in targets:
        qdrant.delete_collection(coll)
        print_success(f"Cleared collection: {coll}")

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
    if getattr(report, "kb_drift", False):
        print_warning("Knowledge base index digest in Qdrant has drifted from installed KB.")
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
            "[status.ok]indexed[/status.ok]"
            if r.success
            else "[status.error]failed[/status.error]",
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
    collection: Annotated[
        str | None,
        typer.Option("--collection", "-c", help=HELP.rag.collection),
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

        plan = plan_ai_rag_ingest(
            repo=repo,
            collection=collection,
        )
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in plan]}, resolved)
            return
        render_request_plan("Plan for AI RAG ingest on managed repositories", plan)
        return

    from devops_cli.ai.rag.ingest import run_ingest_pass

    results = run_ingest_pass(
        repo_filter=repo,
        code_collection=collection,
    )
    _render_ingest_results(results, output_format=output_format, json_output=json_output)
