"""Safe, non-blocking RAG investigation step for grounding AI tasks and generation workflows."""

from __future__ import annotations

import functools
import logging
import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pybreaker import (
    STATE_CLOSED,
    STATE_OPEN,
    CircuitBreaker,
    CircuitBreakerError,
    CircuitBreakerListener,
    CircuitBreakerState,
    CircuitMemoryStorage,
)

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import resolve_rag_components
from devops_cli.ai.rag.models import RAGContext
from devops_cli.ai.rag.qdrant import QdrantCollectionNotFoundError, qdrant_server_label
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.ai.rag.scope import task_repository
from devops_cli.config import settings as settings_mod
from devops_cli.config.constants import (
    CONST_RAG_CIRCUIT_BREAKER_FAILURES,
    CONST_RAG_CIRCUIT_BREAKER_PAUSE_SECONDS,
)
from devops_cli.config.defaults import (
    DEFAULT_RAG_INVESTIGATION_MAX_CHARS,
    DEFAULT_RAG_INVESTIGATION_MAX_QUERY_CHARS,
)
from devops_cli.config.settings import Settings
from devops_cli.lang import MESSAGES
from devops_cli.security.sanitizer import redact_text
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import RAG_INVESTIGATIONS_TOTAL, RAG_STOPS_TOTAL, emit

logger = logging.getLogger(__name__)

_INVESTIGATION_CACHE: dict[str, tuple[float, RAGContext | None]] = {}
_RETRIEVER_CACHE: tuple[float, SemanticRetriever] | None = None
_CACHE_TTL_SECONDS = 60.0

# Set by the first permanent error (unserved/unknown model).
_RAG_STOPPED = threading.Event()
_STOP_LOCK = threading.Lock()
_RETRIEVER_LOCK = threading.Lock()
# Set by the first lookup the embedding model answers.
_RAG_SERVED = threading.Event()
# Set by the first lookup that fails for a reason other than a missing index.
_FAILURE_REPORTED = threading.Event()
# Set by the first lookup that finds the index missing. A separate event keeps the warning of a
# missing index from using up the warning of another failure, and the other way round.
_MISSING_INDEX_REPORTED = threading.Event()
# The most characters of an error text in a log line. A missing index is the one exception.
_LOG_ERROR_CHARS = 256
# The time at which the lookups may try a missing index again; None while no lookup found it missing.
_INDEX_RETRY_AT: datetime | None = None


def _is_permanent_embeddings_error(exc: BaseException) -> bool:
    """Whether `exc` turns RAG off for the run, so that it does not count toward a pause."""
    return isinstance(exc, EmbeddingsError) and not exc.is_transient


def _does_not_count_toward_pause(exc: BaseException) -> bool:
    """Whether `exc` does not count toward a pause. A permanent embeddings error turns RAG off for
    the run, and a missing index is remembered for one pause (`_remember_missing_index`)."""
    return _is_permanent_embeddings_error(exc) or isinstance(exc, QdrantCollectionNotFoundError)


class _PauseWarning(CircuitBreakerListener):
    """Warns when the breaker opens, with the failure that opened it.

    pybreaker opens the breaker while it handles the failure, so `sys.exception()` is that failure.
    """

    def state_change(
        self,
        cb: CircuitBreaker,
        old_state: CircuitBreakerState | None,
        new_state: CircuitBreakerState,
    ) -> None:
        if new_state.name != STATE_OPEN:
            return
        failure = sys.exception()
        logger.warning(
            MESSAGES.rag.paused.format(
                seconds=int(cb.reset_timeout),
                failures=cb.fail_max,
                error=getattr(failure, "message", str(failure)),
            )
        )


# The pause of RAG lookups: pybreaker's circuit breaker counts the transient failures in a row.
# The lookups keep the storage, so they can check a pause without a call that changes the state.
_LOOKUP_STATE = CircuitMemoryStorage(STATE_CLOSED)
_LOOKUP_BREAKER = CircuitBreaker(
    fail_max=CONST_RAG_CIRCUIT_BREAKER_FAILURES,
    reset_timeout=CONST_RAG_CIRCUIT_BREAKER_PAUSE_SECONDS,
    exclude=[_does_not_count_toward_pause],
    listeners=[_PauseWarning()],
    state_storage=_LOOKUP_STATE,
)


class _ProbeCoordinator:
    """Coordinates a single probe lookup while concurrent lookups wait for its outcome."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._event: threading.Event | None = None
        self._succeeded: bool = False

    def clear(self) -> None:
        with self._lock:
            if self._event is not None:
                self._event.set()
            self._event = None
            self._succeeded = False

    def coordinate(self, search_fn: Callable[[], RAGContext | None]) -> RAGContext | None:
        with self._lock:
            if self._event is not None:
                event = self._event
                is_prober = False
            else:
                self._event = threading.Event()
                self._succeeded = False
                event = self._event
                is_prober = True

        if not is_prober:
            event.wait()
            return search_fn() if self._succeeded else None

        success = False
        try:
            ctx = search_fn()
            success = (
                _RAG_SERVED.is_set()
                and _LOOKUP_BREAKER.current_state == STATE_CLOSED
                and _LOOKUP_BREAKER.fail_counter == 0
            )
            return ctx
        finally:
            with self._lock:
                self._succeeded = success
                self._event = None
                event.set()


_PROBE_COORDINATOR = _ProbeCoordinator()


def _lookups_paused() -> bool:
    """Whether lookups send no request: the breaker is open and its cooldown runs, or a lookup
    found the index missing less than one pause ago.

    pybreaker moves an open breaker to half-open only at the first call after the cooldown, so the
    check reads the time at which the breaker opened.
    """
    now = datetime.now(UTC)
    if _INDEX_RETRY_AT is not None and now < _INDEX_RETRY_AT:
        return True
    opened_at = _LOOKUP_STATE.opened_at
    return (
        _LOOKUP_STATE.state == STATE_OPEN
        and opened_at is not None
        and now < opened_at + timedelta(seconds=_LOOKUP_BREAKER.reset_timeout)
    )


def _remember_missing_index() -> None:
    """Send no request for one pause: a missing index does not come back by trying again, and a
    lookup that tries sends an embedding request before the store answers."""
    global _INDEX_RETRY_AT
    _INDEX_RETRY_AT = datetime.now(UTC) + timedelta(seconds=_LOOKUP_BREAKER.reset_timeout)


def _probe_required() -> bool:
    """Whether one lookup probes while the others wait: before the first lookup that the
    embedding model answers, and while the breaker is not closed."""
    return not _RAG_SERVED.is_set() or _LOOKUP_BREAKER.current_state != STATE_CLOSED


def clear_investigation_cache() -> None:
    """Clear in-memory RAG investigation and retriever caches, and lift a run-wide RAG stop."""
    global _RETRIEVER_CACHE, _INDEX_RETRY_AT
    _RETRIEVER_CACHE = None
    _INDEX_RETRY_AT = None
    _INVESTIGATION_CACHE.clear()
    _RAG_STOPPED.clear()
    _RAG_SERVED.clear()
    _FAILURE_REPORTED.clear()
    _MISSING_INDEX_REPORTED.clear()
    _LOOKUP_BREAKER.close()
    _PROBE_COORDINATOR.clear()


def _stop_rag_for_run(model: str, exc: EmbeddingsError) -> None:
    """Turn RAG off for the rest of the process, warning once with the cause and the fix."""
    with _STOP_LOCK:
        if _RAG_STOPPED.is_set():
            return
        _RAG_STOPPED.set()
    emit(RAG_STOPS_TOTAL, 1.0)
    logger.warning(MESSAGES.rag.stopped_for_run.format(model=model, error=exc.message))


def _log_error_text(exc: Exception) -> str:
    """The masked text of `exc` for a log line, cut to `_LOG_ERROR_CHARS`. The text of a missing
    index is fixed, holds no secret and ends with the fix, so it stays whole."""
    text = redact_text(str(exc))
    return text if isinstance(exc, QdrantCollectionNotFoundError) else text[:_LOG_ERROR_CHARS]


def _report_lookup_failure(exc: Exception) -> None:
    """Warn of the first missing index and of the first other failed lookup of the run, each with
    its masked cause. Log later ones of the same kind at debug level."""
    reported = (
        _MISSING_INDEX_REPORTED
        if isinstance(exc, QdrantCollectionNotFoundError)
        else _FAILURE_REPORTED
    )
    with _STOP_LOCK:
        first = not reported.is_set()
        reported.set()
    if first:
        logger.warning(MESSAGES.rag.lookup_failed.format(error=_log_error_text(exc)))
    else:
        logger.debug("RAG investigation skipped due to error: %s", _log_error_text(exc))


def _cached_retriever_if_valid(now: float) -> SemanticRetriever | None:
    """Return cached retriever if within TTL and healthy, else None."""
    if _RETRIEVER_CACHE is not None:
        last_t, retriever = _RETRIEVER_CACHE
        if now - last_t < _CACHE_TTL_SECONDS and retriever.qdrant.is_alive():
            return retriever
    return None


def _get_or_create_retriever(st: Settings) -> SemanticRetriever | None:
    """Get or create the cached retriever of the one RAG collection.

    The retriever holds the collection and the settings default only. Each lookup gives its own
    `top_k` and reads the scope of its run, so a lookup never takes a value of the lookup that built
    the retriever.
    """
    global _RETRIEVER_CACHE
    now = time.monotonic()
    valid = _cached_retriever_if_valid(now)
    if valid is not None:
        return valid

    with _RETRIEVER_LOCK:
        valid = _cached_retriever_if_valid(now)
        if valid is not None:
            return valid

        qdrant_url = st.qdrant.url
        if not qdrant_url:
            logger.debug("Qdrant vector store not configured, skipping RAG investigation")
            return None
        components = resolve_rag_components(st)
        if not components.qdrant.is_alive():
            logger.debug(
                "Qdrant vector store unreachable at %s, skipping RAG investigation",
                qdrant_server_label(qdrant_url),
            )
            return None

        retriever = SemanticRetriever(
            qdrant=components.qdrant,
            embedder=components.embedder,
            collection=components.collection,
            default_top_k=st.ai.rag.top_k,
        )
        _RETRIEVER_CACHE = (now, retriever)
        return retriever


def _retrieve(
    st: Settings,
    search_query: str,
    *,
    persona: str | None,
    top_k: int | None,
    project: str | None,
    language: str | None,
    category: str | None,
    file_filter: str | None,
    max_chars: int,
) -> RAGContext | None:
    """Retrieve context for the query; None when the store is unreachable, stopped or paused."""
    if _RAG_STOPPED.is_set() or _lookups_paused():
        return None

    retriever = _get_or_create_retriever(st)
    if retriever is None:
        return None
    search = functools.partial(
        _search,
        retriever,
        search_query,
        persona=persona,
        top_k=top_k,
        project=project,
        language=language,
        category=category,
        file_filter=file_filter,
        max_chars=max_chars,
    )
    if not _probe_required():
        return search()
    return _PROBE_COORDINATOR.coordinate(search)


def _search(
    retriever: SemanticRetriever,
    search_query: str,
    *,
    persona: str | None,
    top_k: int | None,
    project: str | None,
    language: str | None,
    category: str | None,
    file_filter: str | None,
    max_chars: int,
) -> RAGContext | None:
    """Search for the query's context; None when RAG is off, paused, or fails."""
    if _RAG_STOPPED.is_set():
        return None
    try:
        # The breaker runs the block outside its lock, so lookups of a closed breaker run at once.
        with _LOOKUP_BREAKER.calling():
            if persona:
                ctx = retriever.retrieve_context_for_persona(
                    search_query,
                    persona=persona,
                    top_k=top_k,
                    project=project,
                    language=language,
                )
            else:
                ctx = retriever.retrieve_context(
                    search_query,
                    top_k=top_k,
                    project=project,
                    language=language,
                    category=category,
                    file_filter=file_filter,
                    max_chars=max_chars,
                )
    except CircuitBreakerError:
        return None
    except QdrantCollectionNotFoundError as exc:
        _remember_missing_index()
        _report_lookup_failure(exc)
        return None
    except EmbeddingsError as exc:
        if not exc.is_transient:
            _stop_rag_for_run(retriever.embedder.model, exc)
        return None
    _RAG_SERVED.set()
    return ctx


def _investigation_attributes(
    clean_query: str, persona: str | None, project: str | None
) -> dict[str, Any]:
    """Span attributes describing one investigation's query."""
    return {
        "query_length": len(clean_query),
        "search_query_length": min(len(clean_query), DEFAULT_RAG_INVESTIGATION_MAX_QUERY_CHARS),
        "query_truncated": len(clean_query) > DEFAULT_RAG_INVESTIGATION_MAX_QUERY_CHARS,
        "persona": persona or "none",
        "project": project or "all",
    }


def _recorded_results(
    ctx: RAGContext, r_span: Any, clean_query: str, start_time: float
) -> RAGContext | None:
    """Count a finished retrieval as found or empty; the context when it found any, else None."""
    duration_ms = (time.perf_counter() - start_time) * 1000.0
    if not ctx.has_results:
        emit(RAG_INVESTIGATIONS_TOTAL, 1.0, {"outcome": "empty"})
        return None
    r_span.set_attribute("rag.results_count", len(ctx.results))
    r_span.set_attribute("rag.total_chars", ctx.total_chars)
    emit(RAG_INVESTIGATIONS_TOTAL, 1.0, {"outcome": "found"})
    logger.debug(
        "RAG investigation retrieved %d chunks in %.1fms for query: %.50s",
        len(ctx.results),
        duration_ms,
        clean_query,
    )
    return ctx


def investigate_rag_context(
    query: str,
    *,
    persona: str | None = None,
    settings: Settings | None = None,
    top_k: int | None = None,
    project: str | None = None,
    language: str | None = None,
    category: str | None = None,
    file_filter: str | None = None,
    max_chars: int = DEFAULT_RAG_INVESTIGATION_MAX_CHARS,
) -> RAGContext | None:
    """Execute a safe, non-blocking RAG investigation step to retrieve relevant context.

    A permanent error from an unknown or unserved embedding model turns RAG off for the rest of
    the process and logs one warning naming the model, the error and the fix. Transient errors
    (timeouts, connection resets, rate limits, 5xx) skip that lookup. After three consecutive
    transient failures, a circuit breaker pauses RAG lookups for 60 seconds; afterwards, a single
    lookup probes to resume lookups once healthy, and a probe that fails pauses them for 60 seconds
    more. Lookups that arrive concurrently while no lookup has succeeded wait for the probe's
    outcome, running concurrently on success and skipping on failure. A store with no RAG
    collection counts toward no pause: the lookups send no request for 60 seconds, then one
    lookup tries again. The process warns once with the fix, and later reports go to debug.

    Returns:
        RAGContext if the vector store is available and matching chunks are retrieved;
        None if RAG is disabled, stopped, paused, unreachable, or yields zero relevant results.
    """
    clean_query = query.strip()
    if not clean_query or _RAG_STOPPED.is_set() or _lookups_paused():
        return None

    st = settings or settings_mod.load_settings()
    if not st.ai.rag.enabled:
        return None

    # The task repository decides which private chunks a lookup reads, so a result of one scope is
    # never the cached result of another.
    cache_key = (
        f"{clean_query}|{persona}|{top_k}|{project}|"
        f"{language}|{category}|{file_filter}|{max_chars}|{task_repository()}"
    )
    now = time.monotonic()
    cached = _INVESTIGATION_CACHE.get(cache_key)
    if cached is not None and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]

    start_time = time.perf_counter()
    with trace_span(
        "ai.rag.investigation", _investigation_attributes(clean_query, persona, project)
    ) as r_span:
        try:
            ctx = _retrieve(
                st,
                clean_query[:DEFAULT_RAG_INVESTIGATION_MAX_QUERY_CHARS],
                persona=persona,
                top_k=top_k,
                project=project,
                language=language,
                category=category,
                file_filter=file_filter,
                max_chars=max_chars,
            )
        except Exception as exc:  # noqa: BLE001
            _report_lookup_failure(exc)
            ctx = None
        found = None if ctx is None else _recorded_results(ctx, r_span, clean_query, start_time)
    if ctx is not None:
        _INVESTIGATION_CACHE[cache_key] = (now, found)
    return found


def format_rag_investigation_for_prompt(
    ctx: RAGContext | None,
    heading: str = "Grounding Architecture & Code Context",
) -> str:
    """Format RAG investigation results into an XML-demarcated prompt block."""
    if not ctx or not ctx.has_results:
        return ""

    return f"\n\n### {heading}\n{ctx.formatted_text}\n"
