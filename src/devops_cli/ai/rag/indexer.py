"""Incremental polyglot workspace indexer with content hash caching."""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NamedTuple, cast

from pybreaker import STATE_OPEN, CircuitBreaker
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import (
    EmbeddingsEngine,
    EmbeddingsError,
    is_input_refused_error,
    is_transient_embedding_error,
)
from devops_cli.ai.rag.models import CodeChunk, IndexStats

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient
    from devops_cli.config.settings import Settings
from devops_cli.ai.kb import knowledge_base_digest
from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_EXIT_FAILURE,
    CONST_GIT_CLI,
    CONST_INDEX_CACHE_FILENAME,
    CONST_INDEX_COUNTS_FILENAME,
    CONST_RAG_DEFAULT_EXCLUDED_PREFIXES,
    CONST_RAG_INCOMPLETE_FILE_MARKER,
    CONST_RAG_KB_PROJECT,
    CONST_RAG_SKIPPED_LOCKFILES,
    CONST_ROADMAP_ADR_DIRECTORY,
)
from devops_cli.config.defaults import (
    DEFAULT_DRY_RUN_EMBEDDING_DIMENSION,
    DEFAULT_MAX_AST_FILE_SIZE_BYTES,
    DEFAULT_RAG_CACHE_DIR,
    DEFAULT_RAG_COLLECTION,
    DEFAULT_RAG_DOCS_COLLECTION,
)
from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import is_ignored_by_git
from devops_cli.docs.inventory import document_class
from devops_cli.exceptions import ConfigurationError, DevOpsCLIError, ValidationError
from devops_cli.git.operations import git_show_toplevel, paths_with_attributes
from devops_cli.lang.en.errors import ERRORS
from devops_cli.output.file_writer import write_json_file
from devops_cli.telemetry import trace_span

logger = logging.getLogger(__name__)

# The `.gitattributes` attribute that marks a file as the data of a third party, such as the
# tiktoken vocabularies: text with no meaning for a search (#6717). A `linguist-generated` file
# stays in the index: the command reference that a tool writes is a document to search, and
# `_is_lockfile` already leaves out the lock files.
_SKIPPED_ATTRIBUTES: Final = ("linguist-vendored",)

# A batch that fails with a transient error gets one more attempt after a jittered wait. The new
# `embed_texts` call splits the texts at the batch size that the embedder lowered after a timeout.
# The embedder tries each request 3 times with a batch timeout of up to 120 s, so a third attempt
# could hold the run for about 18 min on one batch (#6717).
_BATCH_ATTEMPTS: Final = 2
_BATCH_RETRY_WAIT_SECONDS: Final = 10.0
_BATCH_RETRY_MAX_WAIT_SECONDS: Final = 60.0

# The run stops after this count of batches in a row that fail each attempt with a transient
# error: the endpoint is down or hangs, and each later batch would wait and fail too. A batch that
# gets vectors sets the count back to 0. One failed batch can take about 12 min, so 3 bound an
# outage in a run to about 36 min, not one retry and wait for each batch of the workspace (#6717).
_FAILED_BATCHES_IN_A_ROW: Final = 3

# Each point of a file holds the content hash of the whole file and the count of the chunks of
# that version, so a run with no cache file reads from the store which files are stored whole
# and current (#7467). The chunk `content_hash` is the hash of one chunk only.
_FILE_HASH_KEY: Final = "file_hash"
_FILE_CHUNKS_KEY: Final = "file_chunks"
_STORED_STATE_KEYS: Final = ("file_path", _FILE_HASH_KEY, _FILE_CHUNKS_KEY)

# The points that one scroll request of the stored state reads: the payload of each holds three
# short keys, so a page is some tens of KiB and the read of a project of 20,000 points takes 20
# requests.
_STORED_STATE_PAGE_SIZE: Final = 1000


class _SkippedBatch(NamedTuple):
    """A batch that the run skipped: the files of its chunks, and the last error."""

    files: tuple[str, ...]
    error: str


def _batch_breaker() -> CircuitBreaker:
    """The pybreaker circuit breaker of one run, which counts the batches in a row that fail each
    attempt with a transient error. It opens at `_FAILED_BATCHES_IN_A_ROW`. A batch whose input the
    endpoint refuses is not such a failure: the endpoint answered, so it sets the count back to 0,
    as a batch that gets vectors does. The run stops when the breaker opens, so the breaker never
    lets a call through again."""
    return CircuitBreaker(
        fail_max=_FAILED_BATCHES_IN_A_ROW,
        exclude=[lambda exc: not _is_retryable(exc)],
        throw_new_error_on_trip=False,
        name="rag-index-batches",
    )


@dataclass
class _BatchRun:
    """The batch results of one index run, across both collections: the skipped batches, the
    count of batches that got vectors, the count of batches whose input the endpoint refused, and
    the breaker that counts the failed batches in a row."""

    skipped: list[_SkippedBatch] = field(default_factory=list)
    embedded: int = 0
    refused: int = 0
    breaker: CircuitBreaker = field(default_factory=_batch_breaker)


def is_text_file(p: Path) -> bool:
    """Determine if a file contains textual content by checking for null bytes in initial chunk."""
    try:
        with open(p, "rb") as f:
            chunk = f.read(1024)
            return b"\x00" not in chunk
    except OSError:
        return False


def detect_project_name(file_path: Path, root_dir: Path) -> str:
    """Determine the project or repository name for a given file."""
    current = file_path.parent
    root_resolved = root_dir.resolve()
    while current != current.parent:
        if (
            (current / ".git").exists()
            or (current / "pyproject.toml").exists()
            or (current / "package.json").exists()
            or (current / "Cargo.toml").exists()
            or (current / "go.mod").exists()
        ):
            return current.name
        if current.resolve() == root_resolved:
            break
        current = current.parent
    return root_dir.name or "default"


def _load_gitignore_spec(root: Path) -> Any:
    """Load .gitignore patterns from root as a compiled pathspec matcher."""
    gitignore_file = root / ".gitignore"
    if not gitignore_file.is_file():
        return None
    try:
        import pathspec

        patterns = [
            line.strip()
            for line in gitignore_file.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        if not patterns:
            return None
        try:
            return pathspec.PathSpec.from_lines("gitignore", patterns)
        except Exception:  # noqa: BLE001
            return pathspec.PathSpec.from_lines("gitwildmatch", patterns)
    except Exception:  # noqa: BLE001
        return None


def _is_hidden_file_path(p: Path, root: Path) -> bool:
    """Return True if path is a hidden file or inside a hidden directory."""
    rel_parts = p.relative_to(root).parts if p.is_relative_to(root) else p.parts
    if any(part.startswith(".") for part in rel_parts[:-1]):
        return True
    return p.name.startswith(".") and not p.name.endswith((".yaml", ".yml", ".json", ".toml"))


def _is_lockfile(p: Path) -> bool:
    """Determine if a file is a package manager lockfile or dependency checksum."""
    return p.name.endswith(".lock") or p.name in CONST_RAG_SKIPPED_LOCKFILES


def _is_explicit_skill_file(p: Path, root: Path) -> bool:
    """Return True if path is a `.agents/skills/**/SKILL.md` file under `root` (#4921)."""
    if p.name != "SKILL.md" or not p.is_relative_to(root):
        return False
    parts = p.relative_to(root).parts
    return (
        len(parts) >= 3
        and parts[0] == ".agents"
        and parts[1] == "skills"
        and all(not part.startswith(".") for part in parts[2:-1])
    )


def _is_indexable_file(p: Path, root: Path, *, gitignore_spec: Any = None) -> bool:
    """Determine if a path is an indexable code/doc file under root."""
    if not p.is_file() or p.is_symlink():
        return False
    try:
        resolved = p.resolve()
        if not resolved.is_relative_to(root.resolve()):
            return False
    except OSError:
        return False
    if _is_lockfile(p) or (not _is_explicit_skill_file(p, root) and _is_hidden_file_path(p, root)):
        return False
    if gitignore_spec is not None:
        rel = str(p.relative_to(root)) if p.is_relative_to(root) else p.name
        if gitignore_spec.match_file(rel):
            return False
    if is_ignored_by_git(root, p, is_dir=False):
        return False
    try:
        if p.stat().st_size > DEFAULT_MAX_AST_FILE_SIZE_BYTES:
            return False
    except OSError:
        return False

    return is_text_file(p)


def _without_marked_files(root: Path, files: list[Path]) -> list[Path]:
    """`files` without the ones that the `.gitattributes` of the work tree at `root` mark
    vendored. One git call reads all of them. A root that no work tree holds has no
    attributes, so it keeps all its files."""
    if not files or git_show_toplevel(root) is None:
        return files
    marked = paths_with_attributes(
        root, (p.relative_to(root).as_posix() for p in files), _SKIPPED_ATTRIBUTES
    )
    return [p for p in files if p.relative_to(root).as_posix() not in marked]


def _collect_all_indexing_files(
    collector: Callable[[Path], list[Path]], root_dir: Path, include_kb: bool
) -> list[Path]:
    """Collect workspace files from the tree copy only (#3917, #4921)."""
    del include_kb
    return collector(root_dir)


def _update_incremental_cache(
    cache: dict[str, str] | None,
    file_hashes: dict[str, str] | None,
    batch: list[CodeChunk],
    save_fn: Callable[[dict[str, str]], None],
    pending: Counter[str],
) -> None:
    """Record each file of an embedded batch in the cache, then persist.

    A file is cached under its content hash once its last pending chunk is stored. Until then it
    is cached as incomplete, a value no content hash matches: a resume without `--force` embeds
    it again (its deterministic chunk ids overwrite the stored points), and the purges still
    find its stored points if it is edited or deleted first (#1296).
    """
    if cache is None or file_hashes is None:
        return
    for c in batch:
        ckey = f"{c.project_name}:{c.file_path}"
        pending[ckey] -= 1
        if ckey in file_hashes:
            done = pending[ckey] == 0
            cache[ckey] = file_hashes[ckey] if done else CONST_RAG_INCOMPLETE_FILE_MARKER
    save_fn(cache)


def _mark_batch_incomplete(
    cache: dict[str, str],
    file_hashes: dict[str, str],
    batch: list[CodeChunk],
    save_fn: Callable[[dict[str, str]], None],
) -> None:
    """Cache each file of a skipped batch as incomplete, then persist, so that a run without
    `--force` embeds the file again. Its pending count keeps the skipped chunks, so a later batch
    of the file does not cache it as complete."""
    for c in batch:
        ckey = f"{c.project_name}:{c.file_path}"
        if ckey in file_hashes:
            cache[ckey] = CONST_RAG_INCOMPLETE_FILE_MARKER
    save_fn(cache)


def _batch_failed_error(batch: list[CodeChunk], exc: Exception, model: str) -> EmbeddingsError:
    """The error that ends a run at a batch that failed with a permanent error."""
    first_file = batch[0].file_path
    last_file = batch[-1].file_path
    det = dict(getattr(exc, "details", {}) or {})
    det.setdefault("model", model)
    det["first_file"] = first_file
    det["last_file"] = last_file
    return EmbeddingsError(
        ERRORS.rag.batch_failed.format(first_file=first_file, last_file=last_file, error=str(exc)),
        status=getattr(exc, "status", None),
        exit_code=CONST_EXIT_FAILURE,
        details=det,
    )


def _skipped_batches_error(run: _BatchRun) -> EmbeddingsError:
    """The error that ends a run that skipped batches: the first error and each file. It is
    transient when no skipped batch had a refused input, which fails each run again."""
    files = sorted({name for batch in run.skipped for name in batch.files})
    first_error = run.skipped[0].error
    return EmbeddingsError(
        ERRORS.rag.batches_skipped.format(
            batches=len(run.skipped),
            count=len(files),
            error=first_error,
            files="\n".join(f"  - {name}" for name in files),
        ),
        is_transient=not run.refused,
        exit_code=CONST_EXIT_FAILURE,
        details={"skipped_files": files, "first_error": first_error},
    )


def _endpoint_down_error(run: _BatchRun, exc: Exception) -> EmbeddingsError:
    """The error that stops a run whose endpoint is down: the last error, and each file of the
    batches that the run skipped. The files after them get no request."""
    files = sorted({name for batch in run.skipped for name in batch.files})
    return EmbeddingsError(
        ERRORS.rag.endpoint_down.format(
            failed=run.breaker.fail_counter,
            embedded=run.embedded,
            count=len(files),
            error=str(exc),
            files="\n".join(f"  - {name}" for name in files),
        ),
        is_transient=True,
        status=getattr(exc, "status", None),
        exit_code=CONST_EXIT_FAILURE,
        details={"skipped_files": files, "last_error": str(exc)},
    )


def _is_retryable(exc: BaseException) -> bool:
    """Whether a batch attempt that failed with `exc` gets one more: a transient error, and not a
    reply that refuses the input, which a new attempt gets again."""
    return is_transient_embedding_error(exc) and not is_input_refused_error(exc)


def _get_single_collection_stat(
    qdrant: Any, coll: str, cached_file_count: int
) -> IndexStats | None:
    """Query single Qdrant collection info and construct IndexStats."""
    info = qdrant.get_collection_info(coll)
    if not info:
        return None
    cnt = int(info.get("points_count", 0))
    params = (
        info.get("config", {}).get("params", {}) if isinstance(info.get("config"), dict) else {}
    )
    vec_params = params.get("vectors", {}) if isinstance(params, dict) else {}
    v_size = info.get("vector_size") or (
        vec_params.get("size", 0) if isinstance(vec_params, dict) else 0
    )
    size = int(v_size or 0)
    return IndexStats(
        collection_name=coll,
        total_vectors=cnt,
        vector_size=size,
        indexed_files=cached_file_count,
        last_indexed_at=datetime.now(UTC).isoformat(),
    )


def _collect_deleted_keys_by_project(
    cache: dict[str, str],
    file_hashes: dict[str, str],
    scanned_projects: set[str],
) -> dict[str, list[str]]:
    """Group deleted cache keys by project name."""
    current_keys = set(file_hashes.keys())
    by_proj: dict[str, list[str]] = defaultdict(list)
    for k in cache:
        proj, _, rel_path = k.partition(":")
        if proj in scanned_projects and k not in current_keys and rel_path:
            by_proj[proj].append(rel_path)
    return by_proj


def _purge_deleted_batch(
    qdrant: QdrantClient,
    code_collection: str,
    docs_collection: str,
    proj: str,
    chunk: list[str],
    cache: dict[str, str],
    save_cache_fn: Callable[[dict[str, str]], None],
) -> None:
    """Purge a batch of deleted files and update local cache."""
    qdrant.delete_points_by_files(code_collection, chunk, project_name=proj, wait=True)
    qdrant.delete_points_by_files(docs_collection, chunk, project_name=proj, wait=True)
    for r in chunk:
        cache.pop(f"{proj}:{r}", None)
    save_cache_fn(cache)


def _purge_deleted_vectors(
    qdrant: QdrantClient,
    cache: dict[str, str],
    file_hashes: dict[str, str],
    code_collection: str,
    docs_collection: str,
    save_cache_fn: Callable[[dict[str, str]], None],
    *,
    project: str | None = None,
    projects: set[str] | Sequence[str] | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> int:
    """Purge obsolete points from Qdrant when files are deleted on disk."""
    if projects is not None:
        scanned_projects = set(projects)
    else:
        scanned_projects = {k.partition(":")[0] for k in file_hashes}
        if project:
            scanned_projects.add(project)

    by_proj = _collect_deleted_keys_by_project(cache, file_hashes, scanned_projects)
    total_deleted = sum(len(paths) for paths in by_proj.values())
    if total_deleted == 0:
        return 0

    if progress_callback:
        progress_callback("Purging deleted files", 0, total_deleted)

    processed = 0
    for proj, rel_paths in by_proj.items():
        for i in range(0, len(rel_paths), 100):
            chunk = rel_paths[i : i + 100]
            _purge_deleted_batch(
                qdrant, code_collection, docs_collection, proj, chunk, cache, save_cache_fn
            )
            processed += len(chunk)
            if progress_callback:
                progress_callback("Purging deleted files", processed, total_deleted)

    return total_deleted


def _purge_obsolete_points(
    qdrant: QdrantClient,
    files_to_reindex: list[tuple[Path, str, str]],
    code_collection: str,
    docs_collection: str,
    cache: dict[str, str] | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> None:
    """Purge existing vectors for files that are about to be re-indexed."""
    if not files_to_reindex:
        return

    # If cache has existing entries, only purge files that were previously indexed
    targets = [f for f in files_to_reindex if not cache or f"{f[2]}:{f[1]}" in cache]
    if not targets:
        return

    by_proj: dict[str, list[str]] = defaultdict(list)
    for _, rel_fpath, fproj in targets:
        by_proj[fproj].append(rel_fpath)

    total_files = len(targets)
    processed = 0
    if progress_callback:
        progress_callback("Purging obsolete vectors", 0, total_files)

    for fproj, rel_paths in by_proj.items():
        batch_size = 100
        for i in range(0, len(rel_paths), batch_size):
            chunk = rel_paths[i : i + batch_size]
            qdrant.delete_points_by_files(code_collection, chunk, project_name=fproj, wait=True)
            qdrant.delete_points_by_files(docs_collection, chunk, project_name=fproj, wait=True)
            processed += len(chunk)
            if progress_callback:
                progress_callback("Purging obsolete vectors", processed, total_files)


def _build_chunk_point(
    chunk: CodeChunk,
    vector: list[float],
    *,
    embedding_model: str | None = None,
    kb_digest: str | None = None,
    file_hash: str = "",
    file_chunks: int = 0,
) -> dict[str, Any]:
    """Construct Qdrant point dictionary with vector and chunk metadata payload.

    `file_hash` and `file_chunks` are the content hash of the file of the chunk and the count of
    its chunks in this run, which a later run reads to skip the file (`_read_stored_files`).
    """
    payload: dict[str, Any] = {
        "file_path": chunk.file_path,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "content": chunk.content,
        "language": chunk.language,
        "doc_type": chunk.doc_type,
        "category": chunk.category,
        "project_name": chunk.project_name,
        "section_path": chunk.section_path,
        "symbol_names": chunk.symbol_names,
        "metadata": chunk.metadata,
        "content_hash": chunk.content_hash,
        _FILE_HASH_KEY: file_hash,
        _FILE_CHUNKS_KEY: file_chunks,
        "indexed_at": datetime.now(UTC).isoformat(),
        "embedding_model": embedding_model or "",
        "default_excluded": chunk.default_excluded,
    }
    if not chunk.visibility or not str(chunk.visibility).strip():
        raise ValidationError(
            f"Chunk visibility is required before upsert (file_path={chunk.file_path!r})."
        )
    payload["visibility"] = str(chunk.visibility).strip()
    if chunk.commit:
        payload["commit"] = chunk.commit
    if chunk.doc_class:
        payload["doc_class"] = chunk.doc_class
    if chunk.generated_from:
        payload["generated_from"] = chunk.generated_from
    if chunk.adr_status:
        payload["adr_status"] = chunk.adr_status
    if chunk.project_name == CONST_RAG_KB_PROJECT:
        payload["kb_digest"] = kb_digest or ""
    from qdrant_client.models import Document

    return {
        "id": chunk.id,
        "vector": {
            "dense": vector,
            "bm25": Document(text=chunk.content, model="qdrant/bm25"),
        },
        "payload": payload,
    }


def _stored_file_versions(
    qdrant: QdrantClient, collections: Sequence[str], project: str
) -> tuple[Counter[str], dict[str, set[tuple[str, int]]]]:
    """The count of stored points of each file of `project`, by cache key, and the pairs of file
    hash and chunk count that its points hold. One paged scroll of each collection reads three
    payload keys of each point of the project."""
    counts: Counter[str] = Counter()
    versions: dict[str, set[tuple[str, int]]] = defaultdict(set)
    for coll in collections:
        for payload in qdrant.scroll_payloads(
            coll,
            {"project_name": project},
            keys=_STORED_STATE_KEYS,
            page_size=_STORED_STATE_PAGE_SIZE,
        ):
            path = payload.get("file_path")
            if not isinstance(path, str) or not path:
                continue
            key = f"{project}:{path}"
            file_hash = payload.get(_FILE_HASH_KEY)
            chunks = payload.get(_FILE_CHUNKS_KEY)
            counts[key] += 1
            versions[key].add(
                (
                    file_hash if isinstance(file_hash, str) else "",
                    chunks if isinstance(chunks, int) else 0,
                )
            )
    return counts, versions


def _read_stored_files(
    qdrant: QdrantClient, collections: Sequence[str], project: str
) -> dict[str, str]:
    """The skip state of each file of `project` that the store holds, by cache key.

    A file is stored whole when all its points hold one file hash and the store holds as many
    points as that version had chunks: its value is that hash. Any other file gets the incomplete
    marker, which no content hash matches, so the run embeds it again and its purge finds its
    points: a file whose points hold no file hash, which a release before #7467 wrote, or a file
    whose chunks a skipped batch left out (#1296).
    """
    counts, versions = _stored_file_versions(qdrant, collections, project)
    state: dict[str, str] = {}
    for key, count in counts.items():
        file_hash, chunks = next(iter(versions[key])) if len(versions[key]) == 1 else ("", 0)
        whole = bool(file_hash) and chunks == count
        state[key] = file_hash if whole else CONST_RAG_INCOMPLETE_FILE_MARKER
    return state


class _StoredFiles:
    """The skip state that the store holds for the files of each project of one run. A project is
    read once, at its first file whose content hash the cache does not hold, so a cache file that
    holds every file reads nothing (#7467)."""

    def __init__(self, qdrant: QdrantClient, collections: Sequence[str]) -> None:
        self._qdrant = qdrant
        # The code and docs collections can have one name, as in a run of `devops ai rag ingest`
        # with one collection.
        self._collections = tuple(dict.fromkeys(collections))
        self._projects: dict[str, dict[str, str]] = {}

    def of(self, project: str) -> dict[str, str]:
        """The stored skip state of each file of `project`, read on the first call."""
        if project not in self._projects:
            with trace_span(
                "ai.rag.read_stored_files", attributes={"rag.project": project}
            ) as span:
                state = _read_stored_files(self._qdrant, self._collections, project)
                span.set_attribute("rag.stored_files", len(state))
            self._projects[project] = state
        return self._projects[project]

    def merge_into(self, cache: dict[str, str]) -> bool:
        """Add each stored file of the read projects that `cache` lacks, so the purges of edited
        and deleted files find its points. Return whether the run read any project."""
        for state in self._projects.values():
            for key, value in state.items():
                cache.setdefault(key, value)
        return bool(self._projects)


def _resolve_indexing_target_metadata(
    file_path: Path, root_dir: Path, project: str | None
) -> tuple[str, Path, str]:
    """Determine project name, relative base directory, and relative path for indexing target."""
    f_resolved = file_path.resolve()
    proj_name = project or detect_project_name(file_path, root_dir)
    rel_base = root_dir.resolve()

    try:
        rel_path = f_resolved.relative_to(rel_base).as_posix()
    except ValueError:
        rel_path = file_path.name

    return proj_name, rel_base, rel_path


def _resolve_index_commit(root_dir: Path, commit: str | None) -> str:
    """Return explicit ingest commit or resolve git HEAD for `root_dir`, else empty string."""
    if commit is not None:
        return commit
    if git_show_toplevel(root_dir) is None:
        return ""
    proc = run_subprocess(
        [CONST_GIT_CLI, "-C", str(root_dir), "rev-parse", "HEAD"],
        check=False,
        quiet=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _load_generated_from_map() -> Mapping[str, str]:
    """Load the generated page -> source module mapping from #4889."""
    from devops_cli.docs.generator import generated_from

    return generated_from


def _read_adr_status(rel_posix: str, content: str) -> str | None:
    """Read MADR frontmatter status for an ADR under `docs/adr/`, or None."""
    if not rel_posix.startswith(f"{CONST_ROADMAP_ADR_DIRECTORY}/"):
        return None
    from devops_cli.roadmap.adr import adr_of

    try:
        adr = adr_of(rel_posix, content)
    except ValidationError as exc:
        logger.debug("Skipping invalid ADR front matter for %s: %s", rel_posix, exc)
        return None
    if adr is None or adr.front_matter.status is None:
        return None
    return str(adr.front_matter.status)


def _apply_chunk_provenance(
    chunks: list[CodeChunk],
    rel_path: str,
    content: str,
    *,
    commit: str,
    generated_map: Mapping[str, str],
) -> None:
    """Populate provenance and default-exclusion fields on chunks of one indexed file (#4921)."""
    rel_posix = Path(rel_path).as_posix()
    doc_class = document_class(rel_posix)
    if rel_posix.startswith("docs/"):
        gen_from = generated_map.get(rel_posix.removeprefix("docs/"))
    elif doc_class == CONST_DOCS_CLASS_GENERATED:
        gen_from = generated_map.get(rel_posix)
    else:
        gen_from = None
    adr_status = _read_adr_status(rel_posix, content)
    default_excluded = rel_posix.startswith(CONST_RAG_DEFAULT_EXCLUDED_PREFIXES)
    resolved_commit = commit or None
    for chunk in chunks:
        chunk.commit = resolved_commit
        chunk.doc_class = doc_class
        chunk.generated_from = gen_from
        chunk.adr_status = adr_status
        chunk.default_excluded = default_excluded


def _scan_single_file_for_indexing(
    file_path: Path,
    root_dir: Path,
    project: str | None,
    chunker: SemanticChunker,
    cache: dict[str, str],
    file_hashes: dict[str, str],
    force: bool,
    stored_files: _StoredFiles | None = None,
    *,
    commit: str = "",
    generated_map: Mapping[str, str] | None = None,
) -> tuple[tuple[Path, str, str], list[CodeChunk]] | None:
    """Read and chunk a single file if content has changed or force is True.

    When the cache does not hold the content hash of the file, the skip state that the store
    holds for the file takes its place in the cache, read from `stored_files`.
    """
    proj_name, rel_base, rel_path = _resolve_indexing_target_metadata(file_path, root_dir, project)
    cache_key = f"{proj_name}:{rel_path}"

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        content_hash = SemanticChunker._hash_content(content)
        file_hashes[cache_key] = content_hash
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to read file %s for indexing: %s", file_path, exc)
        return None

    if not force and cache.get(cache_key) != content_hash and stored_files is not None:
        stored = stored_files.of(proj_name).get(cache_key)
        if stored is not None:
            cache[cache_key] = stored
    if not force and cache.get(cache_key) == content_hash:
        return None

    file_chunks = chunker.chunk_file(file_path, relative_to=rel_base, project_name=proj_name)
    _apply_chunk_provenance(
        file_chunks,
        rel_path,
        content,
        commit=commit,
        generated_map=generated_map if generated_map is not None else {},
    )
    return (file_path, rel_path, proj_name), file_chunks


def _partition_chunks(all_chunks: list[CodeChunk]) -> tuple[list[CodeChunk], list[CodeChunk]]:
    """Split chunks into code and documentation sets."""
    code_chunks: list[CodeChunk] = []
    doc_chunks: list[CodeChunk] = []
    for chunk in all_chunks:
        if chunk.category == "docs" or chunk.doc_type == "doc":
            doc_chunks.append(chunk)
        else:
            code_chunks.append(chunk)
    return code_chunks, doc_chunks


def _calc_effective_batch_size(embedder: Any, default_batch: int) -> int:
    """Calculate batch size from embedder config, Ollama nodes, or gateway concurrency."""
    ai_cfg = getattr(embedder, "ai_config", getattr(embedder, "config", None))
    if ai_cfg is None:
        return default_batch
    try:
        prov = str(getattr(ai_cfg, "provider", "")).lower()
        if prov in ("gateway", "litellm") or getattr(ai_cfg, "gateway_enabled", False):
            gw_conc = getattr(ai_cfg, "gateway_concurrency", {})
            concurrency = int(gw_conc.get("embedding", 4) if isinstance(gw_conc, dict) else 4)
            calc_batch = max(1, concurrency) * 32
        else:
            raw_urls = getattr(
                ai_cfg,
                "ollama_urls",
                getattr(ai_cfg, "ollama_server_urls", []),
            )
            urls = raw_urls if isinstance(raw_urls, list) else []
            raw_par = getattr(ai_cfg, "ollama_max_parallel", 2)
            is_numeric = isinstance(raw_par, (int, float, str)) and not isinstance(raw_par, bool)
            max_par = int(raw_par) if is_numeric else 2
            calc_batch = len(urls) * max_par * 32
        return max(int(default_batch), min(256, calc_batch))
    except TypeError, ValueError:
        return int(default_batch)


def resolve_qdrant_client(
    base_url: str | None = None,
    api_key: str | None = None,
    *,
    allow_private_network: bool | None = None,
    settings: Settings | None = None,
) -> QdrantClient:
    """Resolve authenticated QdrantClient using OS Keyring when api_key is not explicitly provided.

    The URL, the key, the private-network choice and the timeout come from `settings`, which
    defaults to the loaded settings, unless the caller gives one of them.
    Indexing's upserts and deletes go through this client, so each waits `qdrant.timeout` per
    attempt, as a RAG search does.
    """
    from devops_cli.ai.rag.qdrant import get_qdrant_client_override

    override = get_qdrant_client_override()
    if override is not None:
        return cast("QdrantClient", override)

    from devops_cli.config.settings import get_qdrant_api_key, load_settings

    settings = settings or load_settings()
    url = base_url or settings.qdrant.url
    if not url:
        raise ConfigurationError(
            "No Qdrant vector store URL configured. Run: devops config set qdrant.url <url>",
            key="qdrant.url",
        )
    resolved_api_key = api_key or get_qdrant_api_key(settings)
    private_net = (
        allow_private_network
        if allow_private_network is not None
        else settings.ai.allow_private_network
    )
    from devops_cli.ai.rag.qdrant import QdrantClient

    return QdrantClient(
        base_url=url,
        api_key=resolved_api_key,
        allow_private_network=private_net,
        timeout=settings.qdrant.timeout,
    )


class RagComponents(NamedTuple):
    """The Qdrant client, the embedder and the two collection names that settings configure."""

    qdrant: QdrantClient
    embedder: EmbeddingsEngine
    code_collection: str
    docs_collection: str


def rag_collection_names(settings: Settings | None = None) -> tuple[str, str]:
    """The code and docs collection names that settings configure, as `(code, docs)`.

    The settings default to the loaded settings. One helper names the two collections, so a check
    that counts a project's points reads the collections that the indexer writes.
    """
    if settings is None:
        from devops_cli.config.settings import load_settings

        settings = load_settings()
    prefix = settings.qdrant.collection_prefix or "devops"
    unified = f"{prefix}_rag"
    return unified, unified


def resolve_rag_components(settings: Settings | None = None) -> RagComponents:
    """Build the configured Qdrant client, embedder and collection names, once for every caller.

    The settings default to the loaded settings. The Qdrant client and the embedder come from
    their seams, so an installed override replaces each. Raises `ConfigurationError` when
    `qdrant.url` is not set and no Qdrant client is installed.
    """
    from devops_cli.ai.rag.embeddings import create_embedder
    from devops_cli.config.settings import get_ai_api_key, load_settings

    settings = settings or load_settings()
    qdrant = resolve_qdrant_client(settings=settings)
    embedder = cast(
        "EmbeddingsEngine", create_embedder(settings.ai, api_key=get_ai_api_key(settings))
    )
    code_collection, docs_collection = rag_collection_names(settings)
    return RagComponents(
        qdrant=qdrant,
        embedder=embedder,
        code_collection=code_collection,
        docs_collection=docs_collection,
    )


def _extract_collection_vector_size(info: dict[str, Any]) -> int | None:
    """Extract vector dimension integer from Qdrant collection info dict."""
    size = info.get("vector_size")
    if isinstance(size, int):
        return size
    cfg = info.get("config")
    if isinstance(cfg, dict):
        params = cfg.get("params")
        if isinstance(params, dict):
            vectors = params.get("vectors")
            if isinstance(vectors, dict):
                if isinstance(vectors.get("size"), int):
                    return int(vectors["size"])
                dense = vectors.get("dense")
                if isinstance(dense, dict) and isinstance(dense.get("size"), int):
                    return int(dense["size"])
    return None


def _extract_embedder_dimension(embedder: Any) -> int | None:
    """Extract or probe vector dimension integer from embedder object."""
    if hasattr(embedder, "dimension"):
        dim_attr = embedder.dimension
        try:
            dim = dim_attr() if callable(dim_attr) else dim_attr
            if isinstance(dim, int):
                return dim
        except (AttributeError, TypeError, ValueError, DevOpsCLIError) as exc:
            logger.debug("Failed probing embedder dimension: %s", exc)
    if hasattr(embedder, "_dimension") and isinstance(embedder._dimension, int):
        return embedder._dimension
    return None


def _check_collection_point_model(
    qdrant: Any,
    collection_name: str,
    configured_model: str,
) -> None:
    """Check that existing points in the collection were embedded by the configured model."""
    if not hasattr(qdrant, "scroll_points"):
        return
    sample = qdrant.scroll_points(collection_name, limit=1, with_payload=True)
    if not isinstance(sample, list) or not sample or not isinstance(sample[0], dict):
        return
    payload = sample[0].get("payload")
    if not isinstance(payload, dict):
        return
    point_model = payload.get("embedding_model") or "unknown"
    if configured_model and point_model != configured_model:
        raise EmbeddingsError(
            f"Qdrant collection '{collection_name}' embedding model mismatch "
            f"(collection: {point_model}, configured: {configured_model}). "
            "Fix: run `devops ai rag clear --force`, then `devops ai rag index --force`.",
            exit_code=CONST_EXIT_FAILURE,
            is_transient=False,
            details={
                "collection": collection_name,
                "collection_model": point_model,
                "configured_model": configured_model,
                "fix": "devops ai rag clear --force && devops ai rag index --force",
            },
        )


def _check_collection_dimension(
    embedder: Any,
    collection_name: str,
    configured_model: str,
    info: dict[str, Any],
) -> None:
    """Check that collection vector dimension matches active embedder dimension."""
    coll_size = _extract_collection_vector_size(info)
    model_dim = _extract_embedder_dimension(embedder)
    if isinstance(coll_size, int) and isinstance(model_dim, int) and coll_size != model_dim:
        raise EmbeddingsError(
            f"Qdrant collection '{collection_name}' vector dimension mismatch "
            f"(collection: {coll_size}, model {configured_model}: {model_dim}). "
            "Fix: run `devops ai rag clear --force`, then `devops ai rag index --force`.",
            exit_code=CONST_EXIT_FAILURE,
            is_transient=False,
            details={
                "collection": collection_name,
                "collection_dimension": coll_size,
                "model_dimension": model_dim,
                "configured_model": configured_model,
                "fix": "devops ai rag clear --force && devops ai rag index --force",
            },
        )


def _verify_collection_compatibility_for_indexing(
    qdrant: Any,
    embedder: Any,
    collection_name: str,
) -> None:
    """Refuse indexing into a collection whose points or size mismatch the active embedding model."""
    if not hasattr(qdrant, "get_collection_info"):
        return
    try:
        info = qdrant.get_collection_info(collection_name)
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("Failed getting collection info for %s: %s", collection_name, exc)
        return
    if not isinstance(info, dict):
        return
    points_count = (
        info.get("points_count")
        or info.get("vectors_count")
        or info.get("indexed_vectors_count")
        or 0
    )
    if not isinstance(points_count, (int, float)) or points_count <= 0:
        return
    raw_model = getattr(embedder, "model", getattr(embedder, "model_name", None))
    configured_model = raw_model if isinstance(raw_model, str) else ""
    if not configured_model:
        return
    _check_collection_point_model(qdrant, collection_name, configured_model)
    _check_collection_dimension(embedder, collection_name, configured_model, info)


class WorkspaceIndexer:
    """Discovers, chunks, embeds, and indexes workspace source code and docs into Qdrant."""

    def __init__(
        self,
        qdrant: QdrantClient | None = None,
        embedder: EmbeddingsEngine | None = None,
        *,
        code_collection: str = DEFAULT_RAG_COLLECTION,
        docs_collection: str = DEFAULT_RAG_DOCS_COLLECTION,
        cache_dir: Path = DEFAULT_RAG_CACHE_DIR,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ) -> None:
        if qdrant is None:
            self.qdrant = resolve_qdrant_client()
        else:
            self.qdrant = qdrant
            if not self.qdrant.api_key:
                from devops_cli.config.settings import get_qdrant_api_key, load_settings

                try:
                    self.qdrant.api_key = get_qdrant_api_key(load_settings())
                except Exception as err:  # noqa: BLE001
                    logger.debug(
                        "Failed to resolve Qdrant API key from keyring: %s", type(err).__name__
                    )

        if embedder is None:
            from devops_cli.config.settings import get_ai_api_key, load_settings

            settings = load_settings()
            self.embedder = EmbeddingsEngine(
                ai_config=settings.ai,
                api_key=get_ai_api_key(settings),
            )
        else:
            self.embedder = embedder

        self.code_collection = code_collection
        self.docs_collection = docs_collection
        self.cache_dir = cache_dir
        self.cache_file = cache_dir / CONST_INDEX_CACHE_FILENAME
        self.counts_file = cache_dir / CONST_INDEX_COUNTS_FILENAME
        self.chunker = SemanticChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def _load_cache(self) -> dict[str, str]:
        if self.cache_file.exists():
            try:
                return json.loads(self.cache_file.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
            except Exception as exc:  # noqa: BLE001
                logger.debug("Failed to read index cache file: %s", exc)
        return {}

    def _save_cache(self, cache: dict[str, str]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        write_json_file(self.cache_file, cache, indent=2, atomic=True)

    def _load_counts(self) -> dict[str, dict[str, int]]:
        if self.counts_file.exists():
            try:
                data = json.loads(self.counts_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception as exc:  # noqa: BLE001
                logger.debug("Failed to read index counts file: %s", exc)
        return {}

    def _save_counts(self, counts: dict[str, dict[str, int]]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        write_json_file(self.counts_file, counts, indent=2, atomic=True)

    def _check_project_points_intact(self, project: str) -> tuple[bool, str | None]:
        counts = self._load_counts()
        if project in counts:
            proj_counts = counts[project]
            for coll in (self.code_collection, self.docs_collection):
                prev_count = proj_counts.get(coll, 0)
                if prev_count > 0:
                    current = self.qdrant.count_points(coll, {"project_name": project})
                    if current == 0:
                        return False, coll
            return True, None

        cache = self._load_cache()
        if any(k.partition(":")[0] == project for k in cache):
            code_count = self.qdrant.count_points(self.code_collection, {"project_name": project})
            docs_count = self.qdrant.count_points(self.docs_collection, {"project_name": project})
            if code_count == 0 and docs_count == 0:
                return False, f"{self.code_collection}, {self.docs_collection}"

        return True, None

    def points_intact(self, project: str) -> bool:
        """Check whether the points for a project remain intact in Qdrant collections."""
        intact, _ = self._check_project_points_intact(project)
        return intact

    def read_project_state(self, project: str) -> dict[str, Any]:
        """Read stored ingest state (`head`, `branch`, `visibility`) for `project` from Qdrant."""
        for coll in dict.fromkeys((self.code_collection, self.docs_collection)):
            try:
                points = self.qdrant.scroll_points(
                    coll,
                    {"project_name": project},
                    limit=1,
                    with_payload=True,
                    with_vectors=False,
                )
            except DevOpsCLIError as exc:
                logger.debug("Failed reading project state for %s in %s: %s", project, coll, exc)
                return {}
            if points:
                payload = points[0].get("payload") or {}
                return {
                    key: payload[key] for key in ("head", "branch", "visibility") if key in payload
                }
        return {}

    def write_project_state(
        self,
        project: str,
        *,
        head: str,
        branch: str,
        visibility: str,
    ) -> None:
        """Write `head`, `branch`, and `visibility` onto every stored point of `project`."""
        payload = {"head": head, "branch": branch, "visibility": visibility}
        for coll in dict.fromkeys((self.code_collection, self.docs_collection)):
            try:
                self.qdrant.set_payload(
                    coll,
                    payload,
                    filter_payload={"project_name": project},
                    wait=True,
                )
            except DevOpsCLIError as exc:
                logger.warning("Failed writing project state for %s in %s: %s", project, coll, exc)

    def _collect_collection_projects(self, collection: str, names: set[str]) -> None:
        for payload in self.qdrant.scroll_payloads(
            collection,
            keys=["project_name"],
            page_size=_STORED_STATE_PAGE_SIZE,
        ):
            proj = payload.get("project_name")
            if isinstance(proj, str) and proj:
                names.add(proj)

    def list_project_names(self) -> set[str]:
        """Return distinct `project_name` values held in the code or docs collections."""
        names: set[str] = set()
        for coll in dict.fromkeys((self.code_collection, self.docs_collection)):
            try:
                self._collect_collection_projects(coll, names)
            except DevOpsCLIError as exc:
                logger.warning("Failed listing project names from %s: %s", coll, exc)
        return names

    @staticmethod
    def collect_files(root_dir: Path) -> list[Path]:
        """Collect all indexable files under root_dir, respecting .gitignore rules and the
        vendored marks of .gitattributes."""
        import os

        root = root_dir.resolve()
        if root.is_file():
            kept = [root] if _is_indexable_file(root, root.parent) else []
            return _without_marked_files(root.parent, kept)

        gitignore_spec = _load_gitignore_spec(root)
        indexable_files: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dp = Path(dirpath)
            dirnames[:] = [
                d
                for d in dirnames
                if (not d.startswith(".") or (dp == root and d == ".agents"))
                and not is_ignored_by_git(root, dp / d)
            ]
            for fname in filenames:
                p = dp / fname
                if _is_indexable_file(p, root, gitignore_spec=gitignore_spec):
                    indexable_files.append(p)

        return _without_marked_files(root, sorted(indexable_files))

    def index_knowledge_base(
        self,
        *,
        force: bool = False,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> dict[str, Any]:
        """Retain CLI/API compatibility; KB files live in and index from the repository tree (#4921)."""
        del force, progress_callback
        return {
            "indexed_files": 0,
            "total_chunks": 0,
            "code_chunks": 0,
            "doc_chunks": 0,
            "removed_files": 0,
            "skipped_files": 0,
            "collections": [self.docs_collection],
        }

    def _ensure_collections(self) -> None:
        """Ensure collections exist and have payload schema indexes."""
        for coll_name in {self.code_collection, self.docs_collection}:
            _verify_collection_compatibility_for_indexing(self.qdrant, self.embedder, coll_name)

        model_dim = (
            _extract_embedder_dimension(self.embedder) or DEFAULT_DRY_RUN_EMBEDDING_DIMENSION
        )
        if hasattr(self.qdrant, "ensure_collection"):
            self.qdrant.ensure_collection(self.code_collection, vector_size=model_dim)
            if self.docs_collection != self.code_collection:
                self.qdrant.ensure_collection(self.docs_collection, vector_size=model_dim)

    def _resolve_scanned_projects(
        self,
        files: Sequence[Path],
        root_dir: Path,
        project: str | None,
    ) -> set[str]:
        """Determine unique project names across collected files."""
        if project:
            return {project}
        scanned = {_resolve_indexing_target_metadata(f, root_dir, None)[0] for f in files}
        if not scanned:
            return {detect_project_name(root_dir, root_dir)}
        return scanned

    def _prepare_force_projects(self, scanned_projects: set[str], *, force: bool) -> set[str]:
        """Detect and purge projects requiring full re-indexing."""
        force_projects: set[str] = set()
        if force:
            force_projects.update(scanned_projects)
        else:
            for proj in sorted(scanned_projects):
                intact, lost_coll = self._check_project_points_intact(proj)
                if not intact:
                    logger.info(
                        "Project '%s' lost points in collection '%s'; refilling index",
                        proj,
                        lost_coll,
                    )
                    force_projects.add(proj)

        for proj in sorted(force_projects):
            self.qdrant.delete_points_by_project(self.code_collection, proj, wait=True)
            self.qdrant.delete_points_by_project(self.docs_collection, proj, wait=True)

        return force_projects

    def _save_project_counts(self, scanned_projects: set[str]) -> None:
        """Record point counts per project and collection to counts file."""
        counts = self._load_counts()
        for p in sorted(scanned_projects):
            counts[p] = {
                self.code_collection: self.qdrant.count_points(
                    self.code_collection, {"project_name": p}
                ),
                self.docs_collection: self.qdrant.count_points(
                    self.docs_collection, {"project_name": p}
                ),
            }
        self._save_counts(counts)

    def _scan_workspace_files(
        self,
        files: Sequence[Path],
        root_dir: Path,
        project: str | None,
        cache: dict[str, str],
        force_projects: set[str],
        *,
        force: bool,
        stored_files: _StoredFiles,
        commit: str = "",
        generated_map: Mapping[str, str] | None = None,
        progress_callback: Callable[[str, int, int], None] | None,
    ) -> tuple[dict[str, str], list[CodeChunk], list[tuple[Path, str, str]]]:
        """Scan and chunk all indexable workspace files."""
        file_hashes: dict[str, str] = {}
        all_chunks: list[CodeChunk] = []
        files_to_reindex: list[tuple[Path, str, str]] = []

        for idx, file_path in enumerate(files, 1):
            if progress_callback:
                progress_callback("Scanning files", idx, len(files))

            proj_name, _, _ = _resolve_indexing_target_metadata(file_path, root_dir, project)
            file_forced = force or (proj_name in force_projects)
            scanned = _scan_single_file_for_indexing(
                file_path,
                root_dir,
                project,
                self.chunker,
                cache,
                file_hashes,
                file_forced,
                stored_files,
                commit=commit,
                generated_map=generated_map,
            )
            if scanned is not None:
                file_info, file_chunks = scanned
                files_to_reindex.append(file_info)
                all_chunks.extend(file_chunks)

        return file_hashes, all_chunks, files_to_reindex

    def _upsert_partitioned_chunks(
        self,
        all_chunks: list[CodeChunk],
        cache: dict[str, str],
        file_hashes: dict[str, str],
        progress_callback: Callable[[str, int, int], None] | None,
        run: _BatchRun,
    ) -> tuple[list[CodeChunk], list[CodeChunk]]:
        """Partition chunks into code and docs, then upsert to Qdrant; `run` records the result of
        each batch."""
        code_chunks, doc_chunks = _partition_chunks(all_chunks)
        chunk_counts = Counter(f"{c.project_name}:{c.file_path}" for c in all_chunks)
        pending = chunk_counts.copy()
        if code_chunks:
            self._upsert_chunks(
                self.code_collection,
                code_chunks,
                cache,
                file_hashes,
                pending=pending,
                chunk_counts=chunk_counts,
                run=run,
                progress_callback=progress_callback,
                progress_title="Embedding code",
            )
        if doc_chunks:
            self._upsert_chunks(
                self.docs_collection,
                doc_chunks,
                cache,
                file_hashes,
                pending=pending,
                chunk_counts=chunk_counts,
                run=run,
                progress_callback=progress_callback,
                progress_title="Embedding docs",
            )
        return code_chunks, doc_chunks

    def index_workspace(
        self,
        root_dir: Path,
        *,
        project: str | None = None,
        force: bool = False,
        include_kb: bool = False,
        visibility: str | None = None,
        commit: str | None = None,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> dict[str, Any]:
        """Incrementally index workspace files into Qdrant."""
        self._ensure_collections()

        with trace_span(
            "ai.rag.index_workspace",
            attributes={
                "rag.root_dir": str(root_dir),
                "rag.project": project or "auto",
                "rag.force": force,
                "rag.include_kb": include_kb,
            },
        ) as root_span:
            files = _collect_all_indexing_files(self.collect_files, root_dir, include_kb)
            resolved_commit = _resolve_index_commit(root_dir, commit)
            generated_map = _load_generated_from_map()
            scanned_projects = self._resolve_scanned_projects(files, root_dir, project)
            force_projects = self._prepare_force_projects(scanned_projects, force=force)

            cache = self._load_cache()
            if force_projects:
                cache = {
                    k: v for k, v in cache.items() if k.partition(":")[0] not in force_projects
                }

            stored_files = _StoredFiles(self.qdrant, (self.code_collection, self.docs_collection))
            file_hashes, all_chunks, files_to_reindex = self._scan_workspace_files(
                files,
                root_dir,
                project,
                cache,
                force_projects,
                force=force,
                stored_files=stored_files,
                commit=resolved_commit,
                generated_map=generated_map,
                progress_callback=progress_callback,
            )
            read_store = stored_files.merge_into(cache)
            for c in all_chunks:
                if not c.visibility:
                    if c.project_name == CONST_RAG_KB_PROJECT:
                        c.visibility = "public"
                    elif visibility:
                        c.visibility = visibility

            # Purge files deleted from disk since last index (scoped to scanned projects not forced)
            removed_files_count = 0
            projects_to_purge = scanned_projects - force_projects
            if projects_to_purge:
                removed_files_count = _purge_deleted_vectors(
                    self.qdrant,
                    cache,
                    file_hashes,
                    self.code_collection,
                    self.docs_collection,
                    self._save_cache,
                    projects=projects_to_purge,
                    progress_callback=progress_callback,
                )

            if not all_chunks:
                if read_store:
                    self._save_cache(cache)
                self._save_project_counts(scanned_projects)
                root_span.set_attribute("rag.indexed_files", 0)
                root_span.set_attribute("rag.total_chunks", 0)
                return {
                    "indexed_files": 0,
                    "files_indexed": 0,
                    "total_chunks": 0,
                    "chunks_indexed": 0,
                    "code_chunks": 0,
                    "doc_chunks": 0,
                    "removed_files": removed_files_count,
                    "pruned_chunks": removed_files_count,
                    "skipped_files": len(files),
                    "collections": [self.code_collection, self.docs_collection],
                }

            # Purge obsolete vectors for files that are being re-indexed (scoped to project)
            _purge_obsolete_points(
                self.qdrant,
                files_to_reindex,
                self.code_collection,
                self.docs_collection,
                cache=cache,
                progress_callback=progress_callback,
            )

            run = _BatchRun()
            code_chunks, doc_chunks = self._upsert_partitioned_chunks(
                all_chunks, cache, file_hashes, progress_callback, run
            )
            self._save_cache(cache)
            self._save_project_counts(scanned_projects)

            root_span.set_attribute("rag.indexed_files", len(files_to_reindex))
            root_span.set_attribute("rag.total_chunks", len(all_chunks))
            root_span.set_attribute("rag.code_chunks", len(code_chunks))
            root_span.set_attribute("rag.doc_chunks", len(doc_chunks))
            root_span.set_attribute("rag.skipped_batches", len(run.skipped))
            if run.skipped:
                raise _skipped_batches_error(run)

            return {
                "indexed_files": len(files_to_reindex),
                "files_indexed": len(files_to_reindex),
                "total_chunks": len(all_chunks),
                "chunks_indexed": len(all_chunks),
                "code_chunks": len(code_chunks),
                "doc_chunks": len(doc_chunks),
                "removed_files": removed_files_count,
                "pruned_chunks": removed_files_count,
                "skipped_files": len(files) - len(files_to_reindex),
                "collections": [self.code_collection, self.docs_collection],
            }

    def _upsert_chunks(
        self,
        collection_name: str,
        chunks: list[CodeChunk],
        cache: dict[str, str],
        file_hashes: dict[str, str],
        *,
        pending: Counter[str],
        chunk_counts: Counter[str],
        run: _BatchRun,
        progress_callback: Callable[[str, int, int], None] | None = None,
        progress_title: str = "Embedding",
    ) -> None:
        """Embed and upsert a list of chunks in batches.

        `pending` counts each file's chunks not yet stored, and `chunk_counts` all its chunks of
        this run, across both collections. `run` records the result of each batch, and the loop
        goes on after a skipped batch.
        """
        if not chunks:
            return

        total = len(chunks)
        if progress_callback:
            progress_callback(progress_title, 0, total)
        base_batch = getattr(self.embedder, "batch_size", 32)
        effective_batch_size = _calc_effective_batch_size(self.embedder, base_batch)

        has_kb = any(c.project_name == CONST_RAG_KB_PROJECT for c in chunks)
        kb_digest = knowledge_base_digest() if has_kb else ""
        embedding_model = getattr(self.embedder, "model", "")

        for i in range(0, total, effective_batch_size):
            batch = chunks[i : i + effective_batch_size]
            with trace_span(
                "ai.rag.upsert_chunk_batch",
                attributes={
                    "rag.collection_name": collection_name,
                    "rag.batch_chunks_count": len(batch),
                    "rag.batch_index": i // effective_batch_size,
                    "rag.total_chunks": total,
                },
            ):
                embeddings = self._embed_or_skip(batch, cache, file_hashes, run)
                if embeddings is not None:
                    points = [
                        _build_chunk_point(
                            chunk,
                            vec,
                            embedding_model=embedding_model,
                            kb_digest=kb_digest,
                            file_hash=file_hashes.get(
                                f"{chunk.project_name}:{chunk.file_path}", ""
                            ),
                            file_chunks=chunk_counts[f"{chunk.project_name}:{chunk.file_path}"],
                        )
                        for chunk, vec in zip(batch, embeddings, strict=False)
                    ]
                    self.qdrant.upsert_points(collection_name, points)

                    # Persist incremental progress to cache
                    _update_incremental_cache(cache, file_hashes, batch, self._save_cache, pending)

            if progress_callback:
                progress_callback(progress_title, min(i + len(batch), total), total)

    def _embed_or_skip(
        self,
        batch: list[CodeChunk],
        cache: dict[str, str],
        file_hashes: dict[str, str],
        run: _BatchRun,
    ) -> list[list[float]] | None:
        """The vectors of `batch`, or None for a batch that the run skips.

        A transient error, such as a timeout, a 429 or a 5xx reply, gets one more attempt. A reply
        that refuses the input of the batch (HTTP 400, 413 or 422) gets none. A skipped batch goes
        into `run.skipped`, and its files are cached as incomplete. Any other error, such as a
        refused key or an unserved model, raises at once: no later batch can succeed. The LiteLLM
        proxy also answers an unknown model with HTTP 400, so a second refused batch before the
        first embedded batch raises too: two refused inputs and no accepted one point to the model.
        `run.breaker` counts the batches in a row that fail each attempt with a transient error.
        When it opens, or when such a batch comes before the first embedded batch, the endpoint is
        down, and the run stops after it records the batch.
        """
        first_file, last_file = batch[0].file_path, batch[-1].file_path

        def warn(state: RetryCallState) -> None:
            error = state.outcome.exception() if state.outcome else None
            logger.warning(
                "Failed to embed batch from '%s' to '%s' (attempt %d of %d): %s. "
                "Trying again in %.0fs",
                first_file,
                last_file,
                state.attempt_number,
                _BATCH_ATTEMPTS,
                error,
                state.upcoming_sleep,
            )

        retrying = Retrying(
            stop=stop_after_attempt(_BATCH_ATTEMPTS),
            wait=wait_exponential_jitter(
                initial=_BATCH_RETRY_WAIT_SECONDS, max=_BATCH_RETRY_MAX_WAIT_SECONDS
            ),
            retry=retry_if_exception(_is_retryable),
            before_sleep=warn,
            sleep=clock.sleep,
            reraise=True,
        )
        try:
            with run.breaker.calling():
                vectors = retrying(self.embedder.embed_texts, [c.content for c in batch])
        except Exception as exc:
            stop = self._skip_batch(batch, exc, cache, file_hashes, run)
            if stop is not None:
                raise stop from exc
            return None
        run.embedded += 1
        return vectors

    def _skip_batch(
        self,
        batch: list[CodeChunk],
        exc: Exception,
        cache: dict[str, str],
        file_hashes: dict[str, str],
        run: _BatchRun,
    ) -> EmbeddingsError | None:
        """Record `batch`, which failed with `exc`, as skipped, and return None. When no later
        batch can succeed, return the error that ends the run and record nothing. When the endpoint
        is down, record the batch, then return the error that stops the run."""
        first_file, last_file = batch[0].file_path, batch[-1].file_path
        refused = is_input_refused_error(exc)
        if refused:
            ends_run = run.refused > 0 and run.embedded == 0
        else:
            ends_run = not is_transient_embedding_error(exc)
        if ends_run:
            return _batch_failed_error(batch, exc, getattr(self.embedder, "model", ""))
        if refused:
            run.refused += 1
        logger.warning(
            "Skipped the batch from '%s' to '%s' %s: %s",
            first_file,
            last_file,
            "at once: the endpoint refused its input"
            if refused
            else f"after {_BATCH_ATTEMPTS} attempts",
            exc,
        )
        run.skipped.append(
            _SkippedBatch(tuple(dict.fromkeys(c.file_path for c in batch)), str(exc))
        )
        _mark_batch_incomplete(cache, file_hashes, batch, self._save_cache)
        if not refused and (run.breaker.current_state == STATE_OPEN or run.embedded == 0):
            return _endpoint_down_error(run, exc)
        return None

    def get_stats(self) -> list[IndexStats]:
        """Fetch index stats from Qdrant and local cache."""
        stats: list[IndexStats] = []
        cache = self._load_cache()

        for coll in (self.code_collection, self.docs_collection):
            stat = _get_single_collection_stat(self.qdrant, coll, len(cache))
            if stat:
                stats.append(stat)
        return stats


def __getattr__(name: str) -> Any:
    if name == "QdrantClient":
        from devops_cli.ai.rag.qdrant import QdrantClient

        globals()["QdrantClient"] = QdrantClient
        return QdrantClient
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
