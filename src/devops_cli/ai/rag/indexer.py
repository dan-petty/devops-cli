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
from devops_cli.ai.rag.models import CodeChunk

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient
    from devops_cli.config.settings import Settings
from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_EXIT_FAILURE,
    CONST_EXIT_TEMPFAIL,
    CONST_GIT_CLI,
    CONST_INDEX_CACHE_FILENAME,
    CONST_INDEX_COUNTS_FILENAME,
    CONST_RAG_DEFAULT_EXCLUDED_PREFIXES,
    CONST_RAG_FACET_LIMIT,
    CONST_RAG_INCOMPLETE_FILE_MARKER,
    CONST_RAG_SKIPPED_LOCKFILES,
    CONST_ROADMAP_ADR_DIRECTORY,
)
from devops_cli.config.defaults import (
    DEFAULT_DRY_RUN_EMBEDDING_DIMENSION,
    DEFAULT_MAX_AST_FILE_SIZE_BYTES,
    DEFAULT_RAG_CACHE_DIR,
)
from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import is_ignored_by_git
from devops_cli.docs.inventory import document_class, section_class
from devops_cli.exceptions import ConfigurationError, DevOpsCLIError, ValidationError
from devops_cli.git.operations import git_show_toplevel, paths_with_attributes
from devops_cli.lang.en.errors import ERRORS
from devops_cli.output.file_writer import write_json_file
from devops_cli.telemetry import trace_span

logger = logging.getLogger(__name__)

# The `.gitattributes` attribute that marks a file as the data of a third party or a built and
# minified bundle, such as the tiktoken vocabularies or the built UI bundle: text with no meaning
# for a search (#6717). A `linguist-generated` file stays in the index: the command reference that
# a tool writes is a document to search, and `_is_lockfile` already leaves out the lock files.
_SKIPPED_ATTRIBUTES: Final = ("linguist-vendored",)

# A batch that fails with a transient error gets one more attempt after a jittered wait. The new
# `embed_texts` call splits the texts at the batch size that the embedder lowered after a timeout.
# The batch transport retries only network errors within a 30 s budget, and gateway status replies
# fail after one request, so this retry is the one backoff layer for Ollama and status errors. The
# exception is an engine that waits for the gateway embedding request limit, as the scheduled
# `rag-ingest` pass, intake and refine ask (#11229, #11560): its transport sends a batch again after
# a 429, up to five requests within 300 s in each of the two attempts here. Manual `devops ai rag
# index` keeps the default of no wait.
_BATCH_ATTEMPTS: Final = 2
_BATCH_RETRY_WAIT_SECONDS: Final = 10.0
_BATCH_RETRY_MAX_WAIT_SECONDS: Final = 60.0

# Each group of this many `ai.rag.upsert_chunk_batch` batches writes its spans in a trace of its own.
# One command span holds all repositories of a pass, so no group stays in the active trace. A
# group writes about 600 spans, approximately 0.6 MB as JSON, below the Tempo limit of 1,000,000
# bytes for one trace (#11815).
_TRACE_BATCH_GROUP_SIZE: Final = 200

# The run stops after this count of batches in a row that fail each attempt with a transient
# error: the endpoint is down or hangs, and each later batch would wait and fail too. A batch that
# gets vectors sets the count back to 0. One failed batch can take about 12 min, so 3 bound an
# outage in a run to about 36 min, not one retry and wait for each batch of the workspace (#6717).
_FAILED_BATCHES_IN_A_ROW: Final = 3

# Each point of a file holds the content hash of the whole file, the count of the chunks of that
# version and the version of the chunker that made them, so a run with no cache file reads from the
# store which files are stored whole and current (#7467, #11649). The chunk `content_hash` is the
# hash of one chunk only.
_FILE_HASH_KEY: Final = "file_hash"
_FILE_CHUNKS_KEY: Final = "file_chunks"
_CHUNKER_VERSION_KEY: Final = "chunker_version"
_STORED_STATE_KEYS: Final = ("file_path", _FILE_HASH_KEY, _FILE_CHUNKS_KEY, _CHUNKER_VERSION_KEY)

# Each point holds the key of its vector: the digest of the text that the request sent, the model
# and the service that answered. A run takes a vector from the store only by this key. The payload
# of an older point names the model and not the service, so it does not prove its vector (#11693).
_VECTOR_KEY: Final = "vector_key"

# The points that one scroll request of the stored state reads. The payload of each point holds
# four short keys, so a page is about 2 MiB, and a project of 150,000 points takes 15 requests.
_STORED_STATE_PAGE_SIZE: Final = 10_000


# The title of the progress of the embedding stage, which a command prints with the counts.
_EMBED_PROGRESS_TITLE: Final = "Embedding"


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
    """The batch results of one index run: the skipped batches, the count of batches that got
    vectors, the count of chunks that took a stored vector, the count of batches whose input the
    endpoint refused, and the breaker that counts the failed batches in a row."""

    skipped: list[_SkippedBatch] = field(default_factory=list)
    embedded: int = 0
    reused: int = 0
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


def _file_state(content_hash: str, chunker_version: int) -> str:
    """The skip state of a file whose chunks are all stored: its content hash and the version of
    the chunker that made them, as the cache holds it."""
    return f"{content_hash}:{chunker_version}"


def is_current_state(state: str | None, content_hash: str) -> bool:
    """Whether a skip state says that the store holds the chunks of `content_hash`.

    A state with no version is of a release before #11649, so it counts as version 0. A later
    version than the one of this chunker is current: an older release that shares the collection
    must not replace the chunks that a newer one makes again at its next run.
    """
    stored_hash, _, version = (state or "").partition(":")
    return (
        stored_hash == content_hash
        and int(version if version.isdecimal() else 0) >= SemanticChunker.version
    )


def _file_key(chunk: CodeChunk) -> str:
    """The cache key of the file of `chunk`."""
    return f"{chunk.project_name}:{chunk.file_path}"


def _update_incremental_cache(
    cache: dict[str, str] | None,
    file_hashes: dict[str, str] | None,
    batch: list[CodeChunk],
    save_fn: Callable[[dict[str, str]], None],
    pending: Counter[str],
) -> None:
    """Record each file of an embedded batch in the cache, then persist.

    A file is cached under its content hash and the version of the chunker once its last pending
    chunk is stored. Until then it is cached as incomplete, a value no content hash matches: a
    resume without `--force` embeds it again (its deterministic chunk ids overwrite the stored
    points), and the deletes still find its stored points if it is edited or deleted first (#1296).
    """
    if cache is None or file_hashes is None:
        return
    for c in batch:
        ckey = f"{c.project_name}:{c.file_path}"
        pending[ckey] -= 1
        if ckey in file_hashes:
            done = pending[ckey] == 0
            cache[ckey] = (
                _file_state(file_hashes[ckey], SemanticChunker.version)
                if done
                else CONST_RAG_INCOMPLETE_FILE_MARKER
            )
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
    transient, and it exits 75 so that a job retries, when no skipped batch had a refused input,
    which fails each run again."""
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
        exit_code=CONST_EXIT_FAILURE if run.refused else CONST_EXIT_TEMPFAIL,
        details={"skipped_files": files, "first_error": first_error},
    )


def _endpoint_down_error(run: _BatchRun, exc: Exception) -> EmbeddingsError:
    """The error that stops a run whose endpoint is down: the last error, and each file of the
    batches that the run skipped. The files after them get no request. It exits 75, because a
    job that waits and runs again gets past an endpoint that comes back."""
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
        exit_code=CONST_EXIT_TEMPFAIL,
        details={"skipped_files": files, "last_error": str(exc)},
    )


def _is_retryable(exc: BaseException) -> bool:
    """Whether a batch attempt that failed with `exc` gets one more: a transient error, and not a
    reply that refuses the input, which a new attempt gets again."""
    return is_transient_embedding_error(exc) and not is_input_refused_error(exc)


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
    collection: str,
    proj: str,
    chunk: list[str],
    cache: dict[str, str],
    save_cache_fn: Callable[[dict[str, str]], None],
) -> None:
    """Purge a batch of deleted files and update local cache."""
    qdrant.delete_points_by_files(collection, chunk, project_name=proj, wait=True)
    for r in chunk:
        cache.pop(f"{proj}:{r}", None)
    save_cache_fn(cache)


def _purge_deleted_vectors(
    qdrant: QdrantClient,
    cache: dict[str, str],
    file_hashes: dict[str, str],
    collection: str,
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
            _purge_deleted_batch(qdrant, collection, proj, chunk, cache, save_cache_fn)
            processed += len(chunk)
            if progress_callback:
                progress_callback("Purging deleted files", processed, total_deleted)

    return total_deleted


def _delete_replaced_points(
    qdrant: QdrantClient,
    collection: str,
    batch: list[CodeChunk],
    pending: Counter[str],
    new_ids: Mapping[str, list[str]],
) -> None:
    """Delete the old points of each file whose last pending chunks `batch` stored.

    `new_ids` holds the chunk ids of each file that had points before the run. The delete keeps
    them: an old and a new chunk of the same lines have one id, and the new one replaced the old
    one. So a search finds the file at each moment: through its old points until all its new ones
    are stored, and then through the new ones (#11649).
    """
    by_project: dict[str, list[str]] = defaultdict(list)
    for key, count in Counter(_file_key(c) for c in batch).items():
        if key in new_ids and pending[key] == count:
            by_project[key.partition(":")[0]].append(key)
    for project, keys in by_project.items():
        qdrant.delete_points_by_files(
            collection,
            [key.partition(":")[2] for key in keys],
            project_name=project,
            keep_ids=[point_id for key in keys for point_id in new_ids[key]],
            wait=True,
        )


def _stored_vectors(
    qdrant: QdrantClient,
    collection: str,
    batch: Sequence[CodeChunk],
    keys: Sequence[str],
    new_ids: Mapping[str, list[str]],
) -> list[list[float] | None]:
    """The vector that the store holds for each chunk of `batch`, or None.

    `keys` holds the vector key of each chunk, and `new_ids` names the files that had points before
    the run. A point gives its vector when it is of the same project and of a file of the batch,
    and holds the key. The filter needs no index of the key: the one of `file_path` finds the
    points of the few files of a batch, and Qdrant reads the key from their payload (#11693).
    """
    wanted: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for chunk, key in zip(batch, keys, strict=True):
        if _file_key(chunk) in new_ids:
            wanted[chunk.project_name].append((chunk.file_path, key))
    found: dict[tuple[str, str], list[float]] = {}
    for project, pairs in wanted.items():
        paths, wanted_keys = zip(*pairs, strict=True)
        for key, vector in qdrant.scroll_vectors(
            collection,
            {
                "project_name": project,
                "match_any": {
                    "file_path": sorted(set(paths)),
                    _VECTOR_KEY: sorted(set(wanted_keys)),
                },
            },
            key=_VECTOR_KEY,
            page_size=len(batch),
        ):
            found[project, key] = vector
    return [found.get((chunk.project_name, key)) for chunk, key in zip(batch, keys, strict=True)]


def _build_chunk_point(
    chunk: CodeChunk,
    vector: list[float],
    *,
    vector_key: str,
    embedding_model: str | None = None,
    file_hash: str = "",
    file_chunks: int = 0,
) -> dict[str, Any]:
    """Construct Qdrant point dictionary with vector and chunk metadata payload.

    `file_hash` and `file_chunks` are the content hash of the file of the chunk and the count of
    its chunks in this run, which a later run reads to skip the file (`_read_stored_files`), with
    the version of the chunker. `vector_key` is the key that a later run finds the vector by.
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
        _CHUNKER_VERSION_KEY: SemanticChunker.version,
        "indexed_at": datetime.now(UTC).isoformat(),
        "embedding_model": embedding_model or "",
        _VECTOR_KEY: vector_key,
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
    return {
        "id": chunk.id,
        "vector": {"dense": vector},
        "payload": payload,
    }


def _stored_file_versions(
    qdrant: QdrantClient, collection: str, project: str
) -> tuple[Counter[str], dict[str, set[tuple[str, int, int]]]]:
    """The count of stored points of each file of `project`, by cache key, and the file hashes,
    chunk counts and chunker versions that its points hold. One paged scroll reads four payload
    keys of each point of the project."""
    counts: Counter[str] = Counter()
    versions: dict[str, set[tuple[str, int, int]]] = defaultdict(set)
    for payload in qdrant.scroll_payloads(
        collection,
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
        chunker = payload.get(_CHUNKER_VERSION_KEY)
        counts[key] += 1
        versions[key].add(
            (
                file_hash if isinstance(file_hash, str) else "",
                chunks if isinstance(chunks, int) else 0,
                chunker if isinstance(chunker, int) else 0,
            )
        )
    return counts, versions


def _read_stored_files(qdrant: QdrantClient, collection: str, project: str) -> dict[str, str]:
    """The skip state of each file of `project` that the store holds, by cache key.

    A file is stored whole when all its points hold one file hash and one chunker version, and the
    store holds as many points as that version had chunks: its value is that hash with that
    version. Any other file gets the incomplete marker, which no content hash matches, so the run
    embeds it again and deletes its old points: a file whose points hold no file hash, which a
    release before #7467 wrote, a file whose chunks a skipped batch left out (#1296), or a file
    whose old points a run did not delete before it stopped.
    """
    counts, versions = _stored_file_versions(qdrant, collection, project)
    state: dict[str, str] = {}
    for key, count in counts.items():
        file_hash, chunks, version = (
            next(iter(versions[key])) if len(versions[key]) == 1 else ("", 0, 0)
        )
        whole = bool(file_hash) and chunks == count
        state[key] = _file_state(file_hash, version) if whole else CONST_RAG_INCOMPLETE_FILE_MARKER
    return state


class _StoredFiles:
    """The skip state that the store holds for the files of each project of one run. A project is
    read once, at its first file whose state in the cache is not current, so a cache file that
    holds every file reads nothing (#7467)."""

    def __init__(self, qdrant: QdrantClient, collection: str) -> None:
        self._qdrant = qdrant
        self._collection = collection
        self._projects: dict[str, dict[str, str]] = {}

    def of(self, project: str) -> dict[str, str]:
        """The stored skip state of each file of `project`, read on the first call."""
        if project not in self._projects:
            with trace_span(
                "ai.rag.read_stored_files", attributes={"rag.project": project}
            ) as span:
                state = _read_stored_files(self._qdrant, self._collection, project)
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
        chunk.doc_class = section_class(rel_posix, chunk.section_path)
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
    """Read and chunk a single file if its content or the chunker has changed or force is True.

    When the cache does not hold a current state of the file, the skip state that the store holds
    for the file takes its place in the cache, read from `stored_files`.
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

    if (
        not force
        and stored_files is not None
        and not is_current_state(cache.get(cache_key), content_hash)
    ):
        stored = stored_files.of(proj_name).get(cache_key)
        if stored is not None:
            cache[cache_key] = stored
    if not force and is_current_state(cache.get(cache_key), content_hash):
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
    """The Qdrant client, the embedder and the collection name that settings configure."""

    qdrant: QdrantClient
    embedder: EmbeddingsEngine
    collection: str


def rag_collection_name(settings: Settings | None = None) -> str:
    """The name of the one RAG collection that settings configure: `<prefix>_rag`.

    The settings default to the loaded settings. One helper names the collection, so a check that
    counts a project's points reads the collection that the indexer writes.
    """
    if settings is None:
        from devops_cli.config.settings import load_settings

        settings = load_settings()
    prefix = settings.qdrant.collection_prefix or "devops"
    return f"{prefix}_rag"


def resolve_rag_components(
    settings: Settings | None = None, *, wait_for_rate_limit: bool = False
) -> RagComponents:
    """Build the configured Qdrant client, embedder and collection name, once for every caller.

    The settings default to the loaded settings. The Qdrant client and the embedder come from
    their seams, so an installed override replaces each. `wait_for_rate_limit` asks the engine to
    wait on the gateway embedding request limit: the scheduled ingest asks for it, and manual
    `devops ai rag index` keeps the default. Raises `ConfigurationError` when `qdrant.url` is not
    set and no Qdrant client is installed.
    """
    from devops_cli.ai.rag.embeddings import create_embedder
    from devops_cli.config.settings import get_ai_api_key, load_settings

    settings = settings or load_settings()
    qdrant = resolve_qdrant_client(settings=settings)
    embedder = cast(
        "EmbeddingsEngine",
        create_embedder(
            settings.ai,
            api_key=get_ai_api_key(settings),
            wait_for_rate_limit=wait_for_rate_limit,
        ),
    )
    return RagComponents(qdrant=qdrant, embedder=embedder, collection=rag_collection_name(settings))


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
        collection: str,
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

        self.collection = collection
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

    def points_intact(self, project: str) -> bool:
        """Check whether the points for a project remain intact in the Qdrant collection.

        A project is not intact when a run recorded its points, in the counts file, in the cache
        or as the recorded head of an ingest pass, and the collection holds none of them now. A
        pass in a new data folder has only the recorded head.
        """
        counts = self._load_counts()
        if project in counts:
            recorded = counts[project].get(self.collection, 0) > 0
        else:
            recorded = "head" in self.read_project_state(project) or any(
                k.partition(":")[0] == project for k in self._load_cache()
            )
        return (
            not recorded or self.qdrant.count_points(self.collection, {"project_name": project}) > 0
        )

    def read_project_state(self, project: str) -> dict[str, Any]:
        """Read the recorded ingest state of `project`: `head`, `branch`, and the versions of the
        chunker and of the class rule, `chunker_version` and `doc_class_version`.

        The metadata of the collection holds one object for each project. A collection that Qdrant
        does not hold, and a project with no record, give `{}`.

        Raises:
            QdrantClientError: The read failed. A read that fails says nothing about the stored
                state, so a caller must not take it for an empty state.
        """
        info = self.qdrant.get_collection_info(self.collection)
        return dict(info.get("metadata", {}).get(project, {}))

    def write_project_state(self, project: str, state: Mapping[str, str | int]) -> None:
        """Replace the recorded state of `project`. An empty `state` removes the record.

        A failed write raises `QdrantClientError`.
        """
        self.qdrant.update_collection_metadata(self.collection, {project: dict(state) or None})

    def read_points_visibility(self, project: str) -> str | None:
        """The `visibility` of the first point of `project`, or None when it has no point.

        A project that only `devops ai rag index` indexes has no recorded state, so this reads the
        payload that the search filter reads. A failed read raises `QdrantClientError`.
        """
        points = self.qdrant.scroll_points(self.collection, {"project_name": project}, limit=1)
        return points[0]["payload"].get("visibility") if points else None

    def list_project_names(self) -> set[str]:
        """Return the distinct `project_name` values held in the collection.

        One facet request reads them from the payload index, so the cost does not grow with the
        count of points. A request that returns as many names as its limit may hold more, and the
        listing logs a warning.
        """
        try:
            counts = self.qdrant.facet(self.collection, "project_name", limit=CONST_RAG_FACET_LIMIT)
        except DevOpsCLIError as exc:
            logger.warning("Failed listing project names from %s: %s", self.collection, exc)
            return set()
        if len(counts) >= CONST_RAG_FACET_LIMIT:
            logger.warning(
                "The listing of project names in %s reached its limit of %d names and may hold more",
                self.collection,
                CONST_RAG_FACET_LIMIT,
            )
        return {name for name in counts if name}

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

    def _ensure_collection(self) -> None:
        """Ensure the collection exists and has its payload schema indexes."""
        _verify_collection_compatibility_for_indexing(self.qdrant, self.embedder, self.collection)

        model_dim = (
            _extract_embedder_dimension(self.embedder) or DEFAULT_DRY_RUN_EMBEDDING_DIMENSION
        )
        if hasattr(self.qdrant, "ensure_collection"):
            self.qdrant.ensure_collection(self.collection, vector_size=model_dim, text_index=True)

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
                if not self.points_intact(proj):
                    logger.info(
                        "Project '%s' lost points in collection '%s'; refilling index",
                        proj,
                        self.collection,
                    )
                    force_projects.add(proj)

        for proj in sorted(force_projects):
            self.qdrant.delete_points_by_project(self.collection, proj, wait=True)

        return force_projects

    def _save_project_counts(self, scanned_projects: set[str]) -> None:
        """Record the point count of each project in the collection to the counts file."""
        counts = self._load_counts()
        for p in sorted(scanned_projects):
            counts[p] = {
                self.collection: self.qdrant.count_points(self.collection, {"project_name": p})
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
                if not file_chunks:
                    # No new chunk replaces its points, so the purge of the deleted files does.
                    del file_hashes[f"{file_info[2]}:{file_info[1]}"]

        return file_hashes, all_chunks, files_to_reindex

    def index_workspace(
        self,
        root_dir: Path,
        *,
        project: str | None = None,
        force: bool = False,
        visibility: str | None = None,
        commit: str | None = None,
        progress_callback: Callable[[str, int, int], None] | None = None,
        stop_at: datetime | None = None,
    ) -> dict[str, Any]:
        """Incrementally index workspace files into Qdrant.

        The run embeds no new batch from `stop_at` on. `files_left` of the result is then the count
        of files that it did not store whole. A later run embeds these files, and takes the vectors
        that this run stored.
        """
        self._ensure_collection()

        with trace_span(
            "ai.rag.index_workspace",
            attributes={
                "rag.root_dir": str(root_dir),
                "rag.project": project or "auto",
                "rag.force": force,
            },
        ) as root_span:
            files = self.collect_files(root_dir)
            resolved_commit = _resolve_index_commit(root_dir, commit)
            generated_map = _load_generated_from_map()
            scanned_projects = self._resolve_scanned_projects(files, root_dir, project)
            force_projects = self._prepare_force_projects(scanned_projects, force=force)
            # A run that stops midway must leave no recorded head: a pass at that head would skip
            # the files that this run did not store.
            self.qdrant.update_collection_metadata(self.collection, dict.fromkeys(scanned_projects))

            cache = self._load_cache()
            if force_projects:
                cache = {
                    k: v for k, v in cache.items() if k.partition(":")[0] not in force_projects
                }

            stored_files = _StoredFiles(self.qdrant, self.collection)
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
                if not c.visibility and visibility:
                    c.visibility = visibility

            # Purge files deleted from disk since last index (scoped to scanned projects not forced)
            removed_files_count = 0
            projects_to_purge = scanned_projects - force_projects
            if projects_to_purge:
                removed_files_count = _purge_deleted_vectors(
                    self.qdrant,
                    cache,
                    file_hashes,
                    self.collection,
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
                    "total_chunks": 0,
                    "removed_files": removed_files_count,
                    "skipped_files": len(files),
                    "files_left": 0,
                }

            run = _BatchRun()
            chunk_counts = Counter(_file_key(c) for c in all_chunks)
            # The cache holds each file that has points, also the ones that only the store knew.
            new_ids: dict[str, list[str]] = defaultdict(list)
            for c in all_chunks:
                if _file_key(c) in cache:
                    new_ids[_file_key(c)].append(c.id)
            pending = chunk_counts.copy()
            self._upsert_chunks(
                all_chunks,
                cache,
                file_hashes,
                pending=pending,
                chunk_counts=chunk_counts,
                new_ids=new_ids,
                run=run,
                progress_callback=progress_callback,
                stop_at=stop_at,
            )
            self._save_cache(cache)
            self._save_project_counts(scanned_projects)

            root_span.set_attribute("rag.indexed_files", len(files_to_reindex))
            root_span.set_attribute("rag.total_chunks", len(all_chunks))
            root_span.set_attribute("rag.reused_vectors", run.reused)
            root_span.set_attribute("rag.skipped_batches", len(run.skipped))
            if run.skipped:
                raise _skipped_batches_error(run)

            return {
                "indexed_files": len(files_to_reindex),
                "total_chunks": len(all_chunks),
                "removed_files": removed_files_count,
                "skipped_files": len(files) - len(files_to_reindex),
                "files_left": sum(count > 0 for count in pending.values()),
            }

    def _upsert_chunks(
        self,
        chunks: list[CodeChunk],
        cache: dict[str, str],
        file_hashes: dict[str, str],
        *,
        pending: Counter[str],
        chunk_counts: Counter[str],
        new_ids: Mapping[str, list[str]],
        run: _BatchRun,
        progress_callback: Callable[[str, int, int], None] | None = None,
        stop_at: datetime | None = None,
    ) -> None:
        """Embed and upsert a list of chunks in batches, and start no batch from `stop_at` on.

        A chunk whose vector the store holds takes it, and only the other chunks of a batch are
        embedded. `pending` counts each file's chunks not yet stored, and `chunk_counts` all its
        chunks of this run. `new_ids` holds the chunk ids of each file whose old points the new
        ones replace. `run` records the result of each batch. The loop goes on after a batch that
        the run could not embed, and stores the chunks of it that took a stored vector.
        """
        total = len(chunks)
        if progress_callback:
            progress_callback(_EMBED_PROGRESS_TITLE, 0, total)
        base_batch = getattr(self.embedder, "batch_size", 32)
        effective_batch_size = _calc_effective_batch_size(self.embedder, base_batch)

        embedding_model = getattr(self.embedder, "model", "")
        group_chunks = _TRACE_BATCH_GROUP_SIZE * effective_batch_size

        for group_index, group_start in enumerate(range(0, total, group_chunks)):
            group_end = min(group_start + group_chunks, total)
            with trace_span(
                "ai.rag.upsert_chunk_batch_group",
                attributes={
                    "rag.collection_name": self.collection,
                    "rag.group_index": group_index,
                    "rag.total_chunks": total,
                },
                new_trace=True,
            ):
                for i in range(group_start, group_end, effective_batch_size):
                    if stop_at is not None and datetime.now(UTC) >= stop_at:
                        return
                    batch = chunks[i : i + effective_batch_size]
                    self._upsert_batch(
                        batch,
                        batch_index=i // effective_batch_size,
                        total=total,
                        embedding_model=embedding_model,
                        cache=cache,
                        file_hashes=file_hashes,
                        pending=pending,
                        chunk_counts=chunk_counts,
                        new_ids=new_ids,
                        run=run,
                    )
                    if progress_callback:
                        progress_callback(_EMBED_PROGRESS_TITLE, min(i + len(batch), total), total)

    def _upsert_batch(
        self,
        batch: list[CodeChunk],
        *,
        batch_index: int,
        total: int,
        embedding_model: str,
        cache: dict[str, str],
        file_hashes: dict[str, str],
        pending: Counter[str],
        chunk_counts: Counter[str],
        new_ids: Mapping[str, list[str]],
        run: _BatchRun,
    ) -> None:
        """Embed and upsert one batch of `_upsert_chunks`."""
        with trace_span(
            "ai.rag.upsert_chunk_batch",
            attributes={
                "rag.collection_name": self.collection,
                "rag.batch_chunks_count": len(batch),
                "rag.batch_index": batch_index,
                "rag.total_chunks": total,
            },
        ):
            keys = [self.embedder.vector_key(chunk.content) for chunk in batch]
            vectors = self._batch_vectors(batch, keys, new_ids, cache, file_hashes, run)
            stored: list[CodeChunk] = []
            points: list[dict[str, Any]] = []
            for chunk, key, vector in zip(batch, keys, vectors, strict=True):
                if vector is None:
                    continue
                stored.append(chunk)
                points.append(
                    _build_chunk_point(
                        chunk,
                        vector,
                        vector_key=key,
                        embedding_model=embedding_model,
                        file_hash=file_hashes.get(_file_key(chunk), ""),
                        file_chunks=chunk_counts[_file_key(chunk)],
                    )
                )
            if stored:
                self.qdrant.upsert_points(self.collection, points)
                _delete_replaced_points(self.qdrant, self.collection, stored, pending, new_ids)

                # Persist incremental progress to cache
                _update_incremental_cache(cache, file_hashes, stored, self._save_cache, pending)

    def _batch_vectors(
        self,
        batch: list[CodeChunk],
        keys: Sequence[str],
        new_ids: Mapping[str, list[str]],
        cache: dict[str, str],
        file_hashes: dict[str, str],
        run: _BatchRun,
    ) -> list[list[float] | None]:
        """The vector of each chunk of `batch`: the one that the store holds, or else a new one.

        One call embeds the chunks that the store holds no vector of. When the run skips that
        call, each of these chunks gets None.
        """
        vectors = _stored_vectors(self.qdrant, self.collection, batch, keys, new_ids)
        missing = [n for n, vector in enumerate(vectors) if vector is None]
        run.reused += len(batch) - len(missing)
        if missing:
            embedded = self._embed_or_skip([batch[n] for n in missing], cache, file_hashes, run)
            if embedded is not None:
                for n, vector in zip(missing, embedded, strict=True):
                    vectors[n] = vector
        return vectors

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


def __getattr__(name: str) -> Any:
    if name == "QdrantClient":
        from devops_cli.ai.rag.qdrant import QdrantClient

        globals()["QdrantClient"] = QdrantClient
        return QdrantClient
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
