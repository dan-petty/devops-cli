"""Semantic code and documentation retriever for RAG context augmentation."""

from __future__ import annotations

import copy
import hashlib
import logging
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from devops_cli.ai.personas import Persona
from devops_cli.ai.rag.embeddings import EmbedderProtocol, EmbeddingsError
from devops_cli.ai.rag.models import CodeChunk, RAGContext, SearchResult
from devops_cli.ai.rag.reranker import GatewayReranker
from devops_cli.ai.rag.scope import task_repository

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient
from devops_cli.config.constants import (
    CONST_EXIT_FAILURE,
    CONST_RAG_MAX_TOP_K,
    CONST_RAG_PREFETCH_LIMIT,
    CONST_RAG_RESULT_PAYLOAD_FIELDS,
    CONST_RAG_RRF_K,
    CONST_RAG_RRF_TIE_MARGIN,
)
from devops_cli.config.defaults import DEFAULT_RAG_MAX_CHARS, DEFAULT_RAG_MAX_CHUNKS_PER_FILE
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import RAG_QUERY_DURATION, RAG_RERANK_TOTAL, emit

logger = logging.getLogger(__name__)


@contextmanager
def _timed_stage(stage: str) -> Iterator[None]:
    """Observe a query stage's time on the RAG histogram, labelled by stage and outcome.

    A stage that raises is observed too, as outcome `error`: an embedding that times out is
    exactly the tail the latency panels exist to show. An interrupt records nothing.
    """
    start = time.perf_counter()
    try:
        yield
    except Exception:
        _observe_stage(stage, start, "error")
        raise
    _observe_stage(stage, start, "ok")


def _observe_stage(stage: str, start: float, outcome: str) -> None:
    elapsed_ms = (time.perf_counter() - start) * 1000
    emit(RAG_QUERY_DURATION, elapsed_ms, {"stage": stage, "outcome": outcome})


def observe_rerank(start: float, outcome: str) -> None:
    """Record one gateway rerank call: the time of its stage and its outcome."""
    _observe_stage("rerank", start, outcome)
    emit(RAG_RERANK_TOTAL, 1, {"outcome": outcome})


def _embed_search_query(embedder: Any, query: str) -> list[float]:
    """Embed the search query, traced; an EmbeddingsError propagates to the caller.

    A query that cannot be embedded has no vector to search with, so the search fails rather
    than returning nothing, which a caller would read as "no relevant context".
    """
    model_name = getattr(embedder, "model", "default")
    with trace_span("ai.rag.embed_query", {"query_length": len(query), "model": model_name}):
        return embedder.embed_query(query)  # type: ignore[no-any-return]


def build_rag_filter_payload(
    *,
    task_repo: str | None,
    project: str | None,
    language: str | None,
    category: str | None,
    file_filter: str | None,
    doc_classes: Sequence[str] | None,
    include_excluded: bool,
) -> dict[str, Any]:
    """Build the filter payload of a search: the access rule, then the narrowing conditions.

    The access rule lets a search see a public point, and a point of the task repository. A point
    with no `visibility`, or with another value, is hidden unless it belongs to the task repository.
    With no task repository only the public branch stays. Each narrowing condition joins the access
    rule by AND, so `project` can never widen what a search sees.
    """
    access: list[dict[str, str]] = [{"visibility": "public"}]
    if task_repo:
        access.append({"project_name": task_repo})
    filter_payload: dict[str, Any] = {"any_of": access}
    if project:
        filter_payload["project_name"] = project
    if file_filter:
        filter_payload["file_path"] = file_filter
    if language:
        filter_payload["language"] = language
    if category:
        filter_payload["category"] = category
    if doc_classes is not None:
        filter_payload["match_any"] = {"doc_class": list(doc_classes)}
    if not include_excluded:
        filter_payload["must_not"] = {"default_excluded": True}
    return filter_payload


def _optional_str(payload: dict[str, Any], key: str) -> str | None:
    """Return a non-empty string field from a Qdrant payload mapping, or None."""
    value = payload.get(key)
    return str(value) if value else None


def _project_search_results(raw_results: list[dict[str, Any]]) -> list[SearchResult]:
    """Project raw Qdrant points into typed search results.

    Storage projection is kept separate from ranking so each stage can be tested and
    changed without disturbing the other.
    """
    results: list[SearchResult] = []
    for point in raw_results:
        payload = point.get("payload", {})
        results.append(
            SearchResult(
                chunk=CodeChunk(
                    id=str(point.get("id", "")),
                    file_path=str(payload.get("file_path", "")),
                    start_line=int(payload.get("start_line", 1)),
                    end_line=int(payload.get("end_line", 1)),
                    content=str(payload.get("content", "")),
                    language=str(payload.get("language", "text")),
                    doc_type=str(payload.get("doc_type", "code")),
                    category=str(payload.get("category", "code")),
                    project_name=str(payload.get("project_name", "default")),
                    commit=_optional_str(payload, "commit"),
                    doc_class=_optional_str(payload, "doc_class"),
                    generated_from=_optional_str(payload, "generated_from"),
                    adr_status=_optional_str(payload, "adr_status"),
                    default_excluded=bool(payload.get("default_excluded", False)),
                    section_path=list(payload.get("section_path", [])),
                    symbol_names=list(payload.get("symbol_names", [])),
                    metadata=dict(payload.get("metadata", {})),
                    content_hash=str(payload.get("content_hash", "")),
                ),
                score=float(point.get("score", 0.0)),
            )
        )
    return results


# The search terms each persona adds to a query, and the category it searches (None: all).
_PERSONA_RAG_TERMS: dict[Persona, tuple[str, str | None]] = {
    Persona.DEVSECOPS: ("security auth secrets token validation permissions", "code"),
    Persona.ARCHITECT: ("architecture design patterns interfaces abstractions", None),
    Persona.PM: ("requirements api specification contract docs", "docs"),
    Persona.AUDITOR: ("compliance logging error handling telemetry reliability", None),
    Persona.QA: ("tests fixtures mocks assertions coverage", "code"),
    Persona.CHALLENGER: ("decision rationale trade-offs alternatives failure modes", None),
}


def _expand_persona_rag_query(query: str, persona: str) -> tuple[str, str | None]:
    """Add the search terms of a `Persona` to the query; any other name keeps the query."""
    if persona not in _PERSONA_RAG_TERMS:
        return query, None
    words, category = _PERSONA_RAG_TERMS[Persona(persona)]
    return f"{query} {words}", category


_SEARCH_VERIFIED_MODELS: dict[tuple[str, str, str], str] = {}


def reset_search_verified_models() -> None:
    """Clear the in-process cache of verified collection embedding models."""
    _SEARCH_VERIFIED_MODELS.clear()


def _fetch_collection_sample_payload(qdrant: Any, collection_name: str) -> dict[str, Any] | None:
    """Fetch the payload of the first point in a collection, or None if unavailable."""
    if not hasattr(qdrant, "scroll_points"):
        return None
    try:
        sample = qdrant.scroll_points(collection_name, limit=1, with_payload=True)
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("Failed scrolling points from %s: %s", collection_name, exc)
        return None
    if isinstance(sample, list) and sample and isinstance(sample[0], dict):
        payload = sample[0].get("payload")
        if isinstance(payload, dict):
            return payload
    return None


def _collection_has_points(qdrant: Any, collection_name: str) -> bool:
    """Determine whether a collection exists and contains any points."""
    if not hasattr(qdrant, "get_collection_info"):
        return False
    try:
        info = qdrant.get_collection_info(collection_name)
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("Failed getting collection info for %s: %s", collection_name, exc)
        return False
    if not isinstance(info, dict):
        return False
    count = (
        info.get("points_count")
        or info.get("vectors_count")
        or info.get("indexed_vectors_count")
        or 0
    )
    return isinstance(count, (int, float)) and count > 0


def _inspect_collection_model(qdrant: Any, collection_name: str) -> str:
    """Inspect and return the embedding model recorded in the collection points, if any."""
    if not _collection_has_points(qdrant, collection_name):
        return ""
    payload = _fetch_collection_sample_payload(qdrant, collection_name)
    if not payload:
        return ""
    model = payload.get("embedding_model")
    return model if isinstance(model, str) else ""


def _raise_model_mismatch(
    collection_name: str,
    coll_model: str,
    configured_model: str,
) -> None:
    """Raise a permanent EmbeddingsError for an embedding model mismatch."""
    raise EmbeddingsError(
        f"Qdrant collection '{collection_name}' embedding model mismatch "
        f"(collection: {coll_model}, configured: {configured_model}). "
        "Fix: run `devops ai rag clear --force`, then `devops ai rag index --force`.",
        exit_code=CONST_EXIT_FAILURE,
        is_transient=False,
        details={
            "collection": collection_name,
            "collection_model": coll_model,
            "configured_model": configured_model,
            "fix": "devops ai rag clear --force && devops ai rag index --force",
        },
    )


def _search_cache_key(qdrant: Any, collection_name: str) -> tuple[str, str, str]:
    """The key of a collection on one server: its label, a digest of the whole URL, its name.

    The label names the server for a reader, but it drops the scheme, the path and a default port,
    so two servers can share it. The digest of the whole URL tells them apart. The key holds
    neither the URL nor its userinfo.
    """
    label = str(getattr(qdrant, "server_label", "unknown"))
    identity = str(getattr(qdrant, "base_url", id(qdrant)))
    return label, hashlib.sha256(identity.encode()).hexdigest(), collection_name


def _models_differ(recorded: str, configured: str) -> bool:
    """Whether both models are non-empty and different."""
    return bool(recorded and configured and recorded != configured)


def _verify_single_collection_for_search(
    qdrant: Any,
    collection_name: str,
    configured_model: str,
) -> None:
    """Check that a collection's points were created with the configured model.

    The process keeps a model that the collection records and skips the read while the cached
    model matches. When the cached model differs from the configured model, the search re-reads
    the collection once and updates the cache entry, so a collection rebuilt with another model
    passes. A collection that does not exist, or that records no model, is not cached and is
    checked again by the next search.
    """
    key = _search_cache_key(qdrant, collection_name)
    cached = _SEARCH_VERIFIED_MODELS.get(key)
    if cached is not None and not _models_differ(cached, configured_model):
        return
    recorded = _inspect_collection_model(qdrant, collection_name)
    if recorded:
        _SEARCH_VERIFIED_MODELS[key] = recorded
    else:
        _SEARCH_VERIFIED_MODELS.pop(key, None)
    if _models_differ(recorded, configured_model):
        _raise_model_mismatch(collection_name, recorded, configured_model)


class SemanticRetriever:
    """Retrieves relevant code and documentation chunks to augment LLM prompts.

    A search reads the one `collection`, and sees the public points and the points of its task
    repository (`ai.rag.scope`), nothing else.
    """

    def __init__(
        self,
        qdrant: QdrantClient,
        embedder: EmbedderProtocol,
        *,
        collection: str,
        default_top_k: int | None = None,
    ) -> None:
        """A default that is not given is `ai.rag.top_k` of the loaded settings (#2447)."""
        if default_top_k is None:
            from devops_cli.config.settings import load_settings

            default_top_k = load_settings().ai.rag.top_k
        self.qdrant = qdrant
        self.embedder = embedder
        self.collection = collection
        self.default_top_k = default_top_k
        self.reranker: GatewayReranker | None = (
            GatewayReranker(embedder) if getattr(embedder, "is_gateway", False) is True else None
        )

    def without_reranker(self) -> SemanticRetriever:
        """A copy of the retriever that gives the fused order with no rerank call, for a caller
        that ranks the hits itself, as the project brain does (#10244)."""
        fused = copy.copy(self)
        fused.reranker = None
        return fused

    def _verify_collection_for_search(self) -> None:
        """Verify once per process that the points of the collection match the query model."""
        raw_model = getattr(self.embedder, "model", getattr(self.embedder, "model_name", None))
        configured_model = raw_model if isinstance(raw_model, str) else ""
        if configured_model:
            _verify_single_collection_for_search(self.qdrant, self.collection, configured_model)

    def embed(self, query: str) -> list[float]:
        """The vector of `query` for the collection, also for a caller that searches with it more
        than one time (`query_vector` of `search`). An `EmbeddingsError` goes to the caller: the
        query cannot be embedded, or the points of the collection come from another model."""
        with _timed_stage("embedding"):
            vector = _embed_search_query(self.embedder, query)
        self._verify_collection_for_search()
        return vector

    def search(
        self,
        query: str,
        *,
        query_vector: list[float] | None = None,
        top_k: int | None = None,
        project: str | None = None,
        language: str | None = None,
        category: str | None = None,
        file_filter: str | None = None,
        doc_classes: Sequence[str] | None = None,
        hybrid: bool = True,
        include_excluded: bool = False,
    ) -> list[SearchResult]:
        """Search the collection with the access rule, faceted filters and hybrid fusion.

        The search sees public points and the points of the repository of the run
        (`task_repository`), read at each call. With no repository it sees public points only.
        `project` narrows the result to one project and never widens it, and `doc_classes` keeps
        the points of those document classes, both decided by Qdrant. With the `query_vector` that
        `embed` gave, the search sends no embedding request.

        `hybrid` asks Qdrant for dense, lexical text, and optional identifier rankings fused by weighted RRF, so exact symbol and
        identifier matches are not lost to embedding smoothing. A hybrid search asks Qdrant for
        `top_k + CONST_RAG_RRF_TIE_MARGIN` hits and breaks equal-score ties stably by
        `(file_path, start_line, id)` before cutting to `top_k` (#9662). Set `hybrid=False` for
        purely semantic retrieval (`limit=top_k`). A score threshold has no meaning for a fused
        score, so there is none.

        The RAG histogram times each stage, embedding the query, searching the collection and
        projecting the points, beside the whole query as `total`, so a slow query's time can be
        attributed (#975).

        Raises:
            EmbeddingsError: The query cannot be embedded.
            QdrantCollectionNotFoundError: The collection does not exist, so no index was built.
            QdrantClientError: Qdrant refused or failed the search. No failure reads as no hit.
        """
        k = max(1, min(top_k if top_k is not None else self.default_top_k, CONST_RAG_MAX_TOP_K))
        active_filter = build_rag_filter_payload(
            task_repo=task_repository(),
            project=project,
            language=language,
            category=category,
            file_filter=file_filter,
            doc_classes=doc_classes,
            include_excluded=include_excluded,
        )

        with (
            _timed_stage("total"),
            trace_span(
                "ai.rag.search",
                {
                    "query_length": len(query),
                    "top_k": k,
                    "project": project or "all",
                },
            ) as search_span,
        ):
            query_vec = self.embed(query) if query_vector is None else query_vector
            search_span.set_attribute("rag.collection", self.collection)
            search_span.set_attribute("rag.hybrid", hybrid)

            base_limit = k + CONST_RAG_RRF_TIE_MARGIN if hybrid else k
            fetch_limit = (
                max(base_limit, self.reranker.max_candidates)
                if self.reranker is not None
                else base_limit
            )
            with _timed_stage("search"):
                raw_results: list[dict[str, Any]] = self.qdrant.search_points(
                    self.collection,
                    query_vec,
                    limit=fetch_limit,
                    filter_payload=active_filter,
                    query_text=query if hybrid else None,
                    prefetch_limit=CONST_RAG_PREFETCH_LIMIT,
                    rrf_k=CONST_RAG_RRF_K,
                    with_payload=CONST_RAG_RESULT_PAYLOAD_FIELDS,
                )

            with _timed_stage("ranking"):
                results = _project_search_results(raw_results)
                if hybrid:
                    results = sorted(
                        results,
                        key=lambda r: (-r.score, r.chunk.file_path, r.chunk.start_line, r.chunk.id),
                    )
                    if self.reranker is None:
                        results = results[:k]

            if self.reranker is not None and results:
                rerank_start = time.perf_counter()
                results, rerank_outcome = self.reranker.rerank(query, results, top_k=k)
                observe_rerank(rerank_start, rerank_outcome)
                search_span.set_attribute("rag.rerank_outcome", rerank_outcome)

            search_span.set_attribute("rag.results_count", len(results))
            if results:
                search_span.set_attribute("rag.top_score", results[0].score)
            return results

    def filter_and_validate_results(
        self,
        results: list[SearchResult],
        *,
        max_chars: int = DEFAULT_RAG_MAX_CHARS,
        max_per_file: int = DEFAULT_RAG_MAX_CHUNKS_PER_FILE,
    ) -> list[SearchResult]:
        """Deduplicate overlapping chunks, enforce file limits, and bound context size."""
        if not results:
            return []

        filtered: list[SearchResult] = []
        file_counts: dict[str, int] = {}
        covered_ranges: dict[str, list[tuple[int, int]]] = {}
        current_chars = 0

        for res in results:
            chunk = res.chunk
            if not chunk.file_path or not chunk.content:
                continue

            # Limit chunks per individual file
            fpath = chunk.file_path
            count = file_counts.get(fpath, 0)
            if count >= max_per_file:
                continue

            # Check line span overlap with existing chunks from the same file
            ranges = covered_ranges.setdefault(fpath, [])
            c_start, c_end = chunk.start_line, chunk.end_line
            overlap = False
            for r_start, r_end in ranges:
                # If overlap exceeds 50% of the smaller chunk, skip redundant duplicate
                overlap_len = max(0, min(c_end, r_end) - max(c_start, r_start) + 1)
                chunk_len = max(1, c_end - c_start + 1)
                if overlap_len / chunk_len > 0.5:
                    overlap = True
                    break

            if overlap:
                continue

            chunk_chars = len(chunk.content)
            if current_chars + chunk_chars > max_chars and filtered:
                # Exceeded total character budget
                break

            ranges.append((c_start, c_end))
            file_counts[fpath] = count + 1
            current_chars += chunk_chars
            filtered.append(res)

        return filtered

    def retrieve_context(
        self,
        query: str,
        *,
        top_k: int | None = None,
        project: str | None = None,
        language: str | None = None,
        category: str | None = None,
        file_filter: str | None = None,
        doc_classes: Sequence[str] | None = None,
        max_chars: int = DEFAULT_RAG_MAX_CHARS,
        include_excluded: bool = False,
    ) -> RAGContext:
        """Search and format results into a validated, structured prompt context block.

        Raises what `search` raises.
        """
        results = self.search(
            query,
            top_k=top_k,
            project=project,
            language=language,
            category=category,
            file_filter=file_filter,
            doc_classes=doc_classes,
            include_excluded=include_excluded,
        )

        valid_results = self.filter_and_validate_results(results, max_chars=max_chars)

        formatted_parts: list[str] = []
        if valid_results:
            formatted_parts.append("<rag_context>")
            for idx, res in enumerate(valid_results, 1):
                chunk = res.chunk
                symbols_info = (
                    f" symbols={','.join(chunk.symbol_names)}" if chunk.symbol_names else ""
                )
                section_info = (
                    f' section="{" > ".join(chunk.section_path)}"' if chunk.section_path else ""
                )
                sec_tags = chunk.metadata.get("security_tags", [])
                sec_info = f' security="{",".join(sec_tags)}"' if sec_tags else ""
                commit_info = f' commit="{chunk.commit}"' if chunk.commit else ""
                doc_class_info = f' doc_class="{chunk.doc_class}"' if chunk.doc_class else ""
                generated_from_info = (
                    f' generated_from="{chunk.generated_from}"' if chunk.generated_from else ""
                )
                adr_status_info = f' adr_status="{chunk.adr_status}"' if chunk.adr_status else ""
                formatted_parts.append(
                    f'<chunk index="{idx}" project="{chunk.project_name}" '
                    f'file="{chunk.file_path}" language="{chunk.language}" '
                    f'lines="{chunk.start_line}-{chunk.end_line}" '
                    f'score="{res.score:.3f}"{commit_info}{doc_class_info}'
                    f"{generated_from_info}{adr_status_info}"
                    f"{symbols_info}{section_info}{sec_info}>\n"
                    f"{chunk.content}\n"
                    f"</chunk>"
                )
            formatted_parts.append("</rag_context>")

        formatted_text = "\n\n".join(formatted_parts)
        return RAGContext(
            query=query,
            results=valid_results,
            formatted_text=formatted_text,
        )

    def retrieve_context_for_persona(
        self,
        query: str,
        persona: str,
        *,
        top_k: int | None = None,
        project: str | None = None,
        language: str | None = None,
    ) -> RAGContext:
        """Retrieve semantic RAG context tailored to a specific review or chat persona."""
        expanded_query, category = _expand_persona_rag_query(query, persona)
        return self.retrieve_context(
            expanded_query,
            top_k=top_k,
            project=project,
            language=language,
            category=category,
        )


def __getattr__(name: str) -> Any:
    if name == "QdrantClient":
        from devops_cli.ai.rag.qdrant import QdrantClient

        globals()["QdrantClient"] = QdrantClient
        return QdrantClient
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
