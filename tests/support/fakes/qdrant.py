"""In-memory Qdrant fake for tests (#1317).

Provides an in-memory vector store matching the QdrantProtocol seam, supporting
upserts, cosine search, payload filtering, and simulated unreachable / refusing modes.
"""

from __future__ import annotations

import copy
import json
import math
import operator
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from devops_cli.ai.rag.qdrant import (
    QdrantClientError,
    QdrantCollectionNotFoundError,
    QdrantProtocol,
    build_payload_filter,
)
from devops_cli.config.constants import CONST_RAG_PREFETCH_LIMIT, CONST_RAG_RRF_K


def _cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


# The `must_range` bounds that a fake filter reads, with the test of each one against a value.
_FAKE_RANGE_BOUNDS: tuple[tuple[str, Callable[[str, str], bool]], ...] = (
    ("gt", operator.gt),
    ("gte", operator.ge),
    ("lt", operator.lt),
    ("lte", operator.le),
)


# The keys of a filter that hold conditions of their own, never a payload field and its value.
_FAKE_FILTER_KEYS: tuple[str, ...] = ("must_not", "must_range", "any_of", "match_any")


def _matches_fake_range(value: Any, bounds: dict[str, str]) -> bool:
    """Whether a stored ISO 8601 UTC string falls inside the `must_range` bounds, in order."""
    if not isinstance(value, str):
        return False
    return all(test(value, bounds[name]) for name, test in _FAKE_RANGE_BOUNDS if name in bounds)


def _matches_fake_must(payload: dict[str, Any], filter_payload: dict[str, Any]) -> bool:
    """Whether each payload field of a filter holds the value that the filter names."""
    return all(payload.get(k) == v for k, v in filter_payload.items() if k not in _FAKE_FILTER_KEYS)


def _matches_fake_must_not(payload: dict[str, Any], must_not: dict[str, Any]) -> bool:
    """Whether no payload field of a `must_not` mapping holds its value."""
    return all(payload.get(nk) != nv for nk, nv in must_not.items())


def _matches_fake_must_range(payload: dict[str, Any], must_range: dict[str, Any]) -> bool:
    """Whether each payload field of a `must_range` mapping falls inside its bounds."""
    return all(_matches_fake_range(payload.get(rk), bounds) for rk, bounds in must_range.items())


def _matches_fake_any_of(payload: dict[str, Any], alternatives: list[dict[str, Any]]) -> bool:
    """Whether the payload holds all the values of at least one mapping of an `any_of` list."""
    return any(all(payload.get(k) == v for k, v in alt.items()) for alt in alternatives)


def _matches_fake_match_any(payload: dict[str, Any], match_any: dict[str, list[Any]]) -> bool:
    """Whether each payload field of a `match_any` mapping holds one of its listed values."""
    return all(payload.get(key) in values for key, values in match_any.items())


def _check_fake_filter_shape(filter_payload: dict[str, Any] | None) -> None:
    """Refuse a filter of the wrong shape, as the real client does before it sends a request.

    It calls the real `build_payload_filter`, which checks every shape of the filter, so the
    fake and the client never differ. A collection with no point, or a point that fails an
    earlier condition, hides no bad shape.
    """
    build_payload_filter(filter_payload)


def _matches_fake_filter(payload: dict[str, Any], filter_payload: dict[str, Any] | None) -> bool:
    """Whether a payload holds each condition of a filter that `_check_fake_filter_shape` passed.

    A keyword of the filter is read only when the filter names it.
    """
    if not filter_payload:
        return True
    return (
        _matches_fake_must(payload, filter_payload)
        and (
            "must_not" not in filter_payload
            or _matches_fake_must_not(payload, filter_payload["must_not"])
        )
        and (
            "must_range" not in filter_payload
            or _matches_fake_must_range(payload, filter_payload["must_range"])
        )
        and (
            "any_of" not in filter_payload
            or _matches_fake_any_of(payload, filter_payload["any_of"])
        )
        and (
            "match_any" not in filter_payload
            or _matches_fake_match_any(payload, filter_payload["match_any"])
        )
    )


def _fuse_rrf(
    candidates: list[tuple[dict[str, Any], float]], bm25_query: str, prefetch_limit: int, rrf_k: int
) -> list[tuple[dict[str, Any], float]]:
    """The points of the dense and of the BM25 ranking, fused by their reciprocal ranks."""
    from devops_cli.ai.lexical import bm25_scores

    dense_ranked = sorted(candidates, key=lambda pair: pair[1], reverse=True)[:prefetch_limit]
    rrf_scores: dict[int, float] = {}
    for pos, (p, _) in enumerate(dense_ranked):
        rrf_scores[id(p)] = rrf_scores.get(id(p), 0.0) + (1.0 / (pos + rrf_k))
    docs = [str((p.get("payload") or {}).get("content", "")) for p, _ in candidates]
    for pos, match in enumerate(bm25_scores(bm25_query, docs)[:prefetch_limit]):
        p = candidates[match.index][0]
        rrf_scores[id(p)] = rrf_scores.get(id(p), 0.0) + (1.0 / (pos + rrf_k))
    point_by_id = {id(p): p for p, _ in candidates}
    return sorted(
        ((point_by_id[idx], score) for idx, score in rrf_scores.items()),
        key=lambda pair: pair[1],
        reverse=True,
    )


def _selected_payload(point: dict[str, Any], with_payload: bool | Sequence[str]) -> dict[str, Any]:
    """The payload of a hit: all of it, none of it, or the listed keys that the point holds."""
    payload: dict[str, Any] = point.get("payload", {})
    if isinstance(with_payload, bool):
        return payload if with_payload else {}
    return {key: payload[key] for key in with_payload if key in payload}


class FakeQdrantClient(QdrantProtocol):
    """In-memory Qdrant store supporting cosine similarity and payload filters."""

    def __init__(self, *, refusing: bool = False, server_version: str = "1.20.0") -> None:
        self.refusing = refusing
        self.server_version = server_version
        # What `WorkspaceIndexer` reads of a client it is given: the key and the address.
        self.api_key: str | None = None
        self.base_url = "http://example.com:6333"
        self.collections: dict[str, list[dict[str, Any]]] = {}
        self.vector_sizes: dict[str, int] = {}
        self.collection_metadata: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        # How many points `set_payload` wrote.
        self.payload_writes = 0
        # Called with the collection name at the start of each search, so a test can hold or
        # fail one collection's search, as a slow or failing server does.
        self.on_search: Callable[[str], None] | None = None
        # The operations that raise `QdrantClientError`, as a server that refuses them does.
        self.failing_operations: set[str] = set()
        # While it holds, a scroll with a `project_name` filter raises `QdrantClientError`, as the
        # read of the visibility of the points of a project does when Qdrant refuses it. The scroll
        # of the check of the model has no such filter and keeps working.
        self.failing_project_reads = False

    def fail_operation(self, *names: str) -> None:
        """Make each later call of the operations `names` raise `QdrantClientError`."""
        self.failing_operations.update(names)

    def recover(self) -> None:
        """Make every operation answer again."""
        self.failing_operations.clear()

    def _record(self, name: str, *args: Any, **kwargs: Any) -> None:
        self.calls.append((name, args, kwargs))
        if name in self.failing_operations:
            raise QdrantClientError(f"Simulated {name} failure")

    def is_alive(self, *, force_check: bool = False) -> bool:
        self._record("is_alive", force_check=force_check)
        return not self.refusing

    def get_server_version(self) -> str:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("get_server_version")
        return self.server_version

    def ensure_collection(
        self,
        name: str,
        vector_size: int,
        distance: str = "Cosine",
        enable_quantization: bool | None = None,
        *,
        text_index: bool = False,
    ) -> bool:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record(
            "ensure_collection",
            name,
            vector_size,
            distance=distance,
            enable_quantization=enable_quantization,
            text_index=text_index,
        )
        if name not in self.collections:
            self.collections[name] = []
        self.vector_sizes[name] = vector_size
        return True

    def create_collection(
        self,
        collection_name: str,
        vector_size: int,
        distance: str = "Cosine",
        enable_quantization: bool | None = None,
    ) -> bool:
        return self.ensure_collection(
            name=collection_name,
            vector_size=vector_size,
            distance=distance,
            enable_quantization=enable_quantization,
        )

    def get_collection_info(self, name: str) -> dict[str, Any]:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("get_collection_info", name)
        if name in self.collections:
            size = self.vector_sizes.get(name, 4)
            return {
                "points_count": len(self.collections[name]),
                "vector_size": size,
                "config": {"params": {"vectors": {"size": size}}},
                "metadata": copy.deepcopy(self.collection_metadata.get(name, {})),
            }
        return {}

    def update_collection_metadata(self, name: str, metadata: dict[str, Any]) -> None:
        """Merge by top-level key, as Qdrant does: a value replaces the stored value whole, and
        None removes the key. A collection that is not there raises, as HTTP 404 does."""
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("update_collection_metadata", name, copy.deepcopy(metadata))
        if name not in self.collections:
            raise QdrantCollectionNotFoundError(name)
        stored = self.collection_metadata.setdefault(name, {})
        for key, value in metadata.items():
            if value is None:
                stored.pop(key, None)
            else:
                stored[key] = copy.deepcopy(value)

    def list_collections(self) -> list[str]:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("list_collections")
        return list(self.collections.keys())

    def delete_collection(self, name: str) -> bool:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("delete_collection", name)
        self.collections.pop(name, None)
        self.vector_sizes.pop(name, None)
        self.collection_metadata.pop(name, None)
        return True

    def upsert_points(
        self,
        name: str,
        points: list[dict[str, Any]],
        batch_size: int = 64,
        *,
        ensure: bool = True,
    ) -> int:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("upsert_points", name, points, batch_size=batch_size)
        if name not in self.collections:
            if not ensure:
                raise QdrantClientError(f"Collection '{name}' does not exist")
            self.collections[name] = []
        # Update existing point if ID matches, else append
        existing_by_id = {p.get("id"): idx for idx, p in enumerate(self.collections[name])}
        for point in points:
            pid = point.get("id")
            if pid in existing_by_id:
                self.collections[name][existing_by_id[pid]] = point
            else:
                existing_by_id[pid] = len(self.collections[name])
                self.collections[name].append(point)
        return len(points)

    def search_points(
        self,
        name: str,
        query_vector: list[float],
        limit: int = 10,
        filter_payload: dict[str, Any] | None = None,
        score_threshold: float | None = None,
        query_text: str | None = None,
        prefetch_limit: int = CONST_RAG_PREFETCH_LIMIT,
        rrf_k: int = CONST_RAG_RRF_K,
        with_payload: bool | Sequence[str] = True,
    ) -> list[dict[str, Any]]:
        """Search as Qdrant does: a collection that is not there raises, as HTTP 404 does."""
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record(
            "search_points",
            name,
            query_vector,
            limit=limit,
            filter_payload=filter_payload,
            score_threshold=score_threshold,
            query_text=query_text,
            prefetch_limit=prefetch_limit,
            rrf_k=rrf_k,
            with_payload=with_payload,
        )
        if self.on_search is not None:
            self.on_search(name)
        if name not in self.collections:
            raise QdrantCollectionNotFoundError(name)
        candidates: list[tuple[dict[str, Any], float]] = []
        for p in self.collections[name]:
            if not _matches_fake_filter(p.get("payload", {}), filter_payload):
                continue
            raw_vec = p.get("vector", [])
            dense_vec = raw_vec.get("dense", []) if isinstance(raw_vec, dict) else raw_vec
            candidates.append((p, _cosine_similarity(query_vector, dense_vec)))

        bm25_query = query_text.strip() if query_text else ""
        if bm25_query and candidates:
            ranked = _fuse_rrf(candidates, bm25_query, prefetch_limit, rrf_k)
        else:
            ranked = [
                (p, sim)
                for p, sim in sorted(candidates, key=lambda pair: pair[1], reverse=True)
                if score_threshold is None or sim >= score_threshold
            ]
        return [
            {"id": p.get("id"), "score": score, "payload": _selected_payload(p, with_payload)}
            for p, score in ranked[:limit]
        ]

    def facet(
        self,
        name: str,
        key: str,
        *,
        filter_payload: dict[str, Any] | None = None,
        limit: int = 1000,
    ) -> dict[str, int]:
        """Count the points of each value of `key`, the largest count first, as Qdrant does.

        An array value counts once for each point, and a collection that is not there has none.
        """
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("facet", name, key, filter_payload=filter_payload, limit=limit)
        counts: dict[str, int] = {}
        for p in self.collections.get(name, []):
            payload = p.get("payload", {})
            if not _matches_fake_filter(payload, filter_payload):
                continue
            value = payload.get(key)
            for item in value if isinstance(value, list) else [value]:
                if item is not None:
                    counts[str(item)] = counts.get(str(item), 0) + 1
        ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
        return dict(ranked[:limit])

    def count_points(self, name: str, filter_payload: dict[str, Any] | None = None) -> int:
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("count_points", name, filter_payload=filter_payload)
        points = self.collections.get(name, [])
        if not filter_payload:
            return len(points)
        return sum(1 for p in points if _matches_fake_filter(p.get("payload", {}), filter_payload))

    def scroll_points(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        limit: int = 1,
        with_payload: bool = True,
        with_vectors: bool = False,
        order_by: str | None = None,
        descending: bool = False,
    ) -> list[dict[str, Any]]:
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record(
            "scroll_points",
            name,
            filter_payload=filter_payload,
            limit=limit,
            with_payload=with_payload,
            with_vectors=with_vectors,
            order_by=order_by,
            descending=descending,
        )
        if self.failing_project_reads and "project_name" in (filter_payload or {}):
            raise QdrantClientError("Simulated project read failure")
        pts = self.collections.get(name, [])
        if filter_payload:
            pts = [p for p in pts if _matches_fake_filter(p.get("payload", {}), filter_payload)]
        if order_by:
            # As local mode does: a point with no value is left out, the others go in value order.
            pts = sorted(
                (p for p in pts if p.get("payload", {}).get(order_by) is not None),
                key=lambda p: p["payload"][order_by],
                reverse=descending,
            )
        batch = pts[:limit]
        formatted: list[dict[str, Any]] = []
        for p in batch:
            item: dict[str, Any] = {"id": p.get("id")}
            if with_payload:
                item["payload"] = p.get("payload", {})
            if with_vectors:
                item["vector"] = p.get("vector", [])
            formatted.append(item)
        return formatted

    def scroll_payloads(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        keys: Sequence[str],
        page_size: int,
    ) -> Iterator[dict[str, Any]]:
        """Yield the named payload keys of each matching point."""
        for p in self._pages("scroll_payloads", name, filter_payload, page_size, keys=list(keys)):
            payload = p.get("payload", {})
            yield {key: payload[key] for key in keys if key in payload}

    def scroll_vectors(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        key: str,
        page_size: int,
    ) -> Iterator[tuple[Any, list[float]]]:
        """Yield the payload `key` and the dense vector of each matching point."""
        for p in self._pages("scroll_vectors", name, filter_payload, page_size, key=key):
            yield p.get("payload", {}).get(key), list(p["vector"]["dense"])

    def _pages(
        self,
        operation: str,
        name: str,
        filter_payload: dict[str, Any] | None,
        page_size: int,
        **selected: Any,
    ) -> Iterator[dict[str, Any]]:
        """Yield each matching point, one recorded call per page, as the native client reads one
        page for each request."""
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        pts = [
            p
            for p in self.collections.get(name, [])
            if _matches_fake_filter(p.get("payload", {}), filter_payload)
        ]
        start = 0
        while True:
            self._record(
                operation,
                name,
                filter_payload=filter_payload,
                **selected,
                page_size=page_size,
                offset=start,
            )
            yield from pts[start : start + page_size]
            start += page_size
            if start >= len(pts):
                return

    def set_payload(
        self,
        name: str,
        payload: dict[str, Any],
        filter_payload: dict[str, Any] | None = None,
        *,
        wait: bool = True,
    ) -> None:
        """Write the payload on each matching point, as Qdrant does, and nothing for no filter.

        A collection that is not there raises, as HTTP 404 does.
        """
        _check_fake_filter_shape(filter_payload)
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("set_payload", name, payload, filter_payload=filter_payload, wait=wait)
        if not filter_payload:
            return
        if name not in self.collections:
            raise QdrantCollectionNotFoundError(name)
        for p in self.collections[name]:
            p_payload = p.setdefault("payload", {})
            if _matches_fake_filter(p_payload, filter_payload):
                p_payload.update(payload)
                self.payload_writes += 1

    def delete_points_by_files(
        self,
        name: str,
        file_paths: list[str],
        project_name: str | None = None,
        batch_size: int = 500,
        wait: bool = True,
        *,
        keep_ids: Sequence[str] = (),
    ) -> bool:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record(
            "delete_points_by_files",
            name,
            file_paths,
            project_name=project_name,
            batch_size=batch_size,
            wait=wait,
            keep_ids=list(keep_ids),
        )
        if name in self.collections:
            path_set = set(file_paths)
            kept = set(keep_ids)
            self.collections[name] = [
                p
                for p in self.collections[name]
                if not (
                    p.get("id") not in kept
                    and p.get("payload", {}).get("file_path") in path_set
                    and (
                        project_name is None
                        or p.get("payload", {}).get("project_name") == project_name
                    )
                )
            ]
        return True

    def delete_points_by_project(
        self,
        name: str,
        project_name: str,
        batch_size: int = 500,
        wait: bool = True,
    ) -> bool:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record(
            "delete_points_by_project", name, project_name, batch_size=batch_size, wait=wait
        )
        if name in self.collections:
            self.collections[name] = [
                p
                for p in self.collections[name]
                if p.get("payload", {}).get("project_name") != project_name
            ]
        return True

    def delete_points_by_expiry(
        self,
        name: str,
        before: str,
        *,
        wait: bool = True,
    ) -> bool:
        if self.refusing:
            raise QdrantClientError("Server is unreachable")
        self._record("delete_points_by_expiry", name, before, wait=wait)
        if name in self.collections:
            self.collections[name] = [
                p
                for p in self.collections[name]
                if not _matches_fake_range(p.get("payload", {}).get("expiry"), {"lt": before})
            ]
        return True


def seed_chunk(
    fake: FakeQdrantClient,
    embedder: Any,
    content: str,
    *,
    collection: str = "devops_rag",
    file_path: str = "src/main.py",
    point_id: str | None = None,
    **payload: Any,
) -> str:
    """Hold one chunk in `collection`, as the indexer stores it, and return its point id.

    The vector is the embedder's vector of `content`, so a search for that text scores 1.0. The
    chunk is public, as the indexer always stores a visibility, unless `visibility=` says another.
    """
    point = point_id or f"{file_path}:{len(fake.collections.get(collection, []))}"
    vector = embedder.embed_texts([content], is_query=False)[0]
    fake.ensure_collection(collection, len(vector))
    fake.upsert_points(
        collection,
        [
            {
                "id": point,
                "vector": vector,
                "payload": {
                    "file_path": file_path,
                    "start_line": 1,
                    "end_line": 10,
                    "content": content,
                    "language": "python",
                    "category": "code",
                    "project_name": "devops-cli",
                    "visibility": "public",
                    "embedding_model": embedder.model,
                    **payload,
                },
            }
        ],
    )
    return point


def seed_scored_chunk(
    fake: FakeQdrantClient,
    query_vector: Sequence[float],
    score: float,
    content: str,
    *,
    collection: str = "devops_rag",
    file_path: str = "src/main.py",
    point_id: str | None = None,
    **payload: Any,
) -> str:
    """Hold one chunk in `collection` that a search with `query_vector` scores exactly `score`.

    The vector of the point is `score` times the unit query vector plus a unit vector at right
    angles to it, so the cosine similarity of the two is `score`. `query_vector` needs two or more
    dimensions and must not be all zero. The chunk is public unless `visibility=` says another.
    """
    norm = math.sqrt(sum(x * x for x in query_vector))
    unit = [x / norm for x in query_vector]
    axis = min(range(len(unit)), key=lambda i: abs(unit[i]))
    other = [1.0 if i == axis else 0.0 for i in range(len(unit))]
    along = sum(a * b for a, b in zip(other, unit, strict=True))
    ortho = [o - along * u for o, u in zip(other, unit, strict=True)]
    ortho_norm = math.sqrt(sum(x * x for x in ortho))
    spread = math.sqrt(max(0.0, 1.0 - score * score))
    vector = [score * u + spread * o / ortho_norm for u, o in zip(unit, ortho, strict=True)]
    point = point_id or f"{file_path}:{len(fake.collections.get(collection, []))}"
    fake.ensure_collection(collection, len(vector))
    fake.upsert_points(
        collection,
        [
            {
                "id": point,
                "vector": vector,
                "payload": {
                    "file_path": file_path,
                    "start_line": 1,
                    "end_line": 10,
                    "content": content,
                    "language": "python",
                    "category": "code",
                    "visibility": "public",
                    **payload,
                },
            }
        ],
    )
    return point


@dataclass
class ServedQdrant:
    """The address of a loopback Qdrant REST server, what it answers, and what it received."""

    url: str
    collections: list[str] = field(default_factory=list)
    points: list[dict[str, Any]] = field(default_factory=list)
    drop_connections: int = 0
    error_statuses: list[int] = field(default_factory=list)
    error_body: str = ""
    payload_statuses: list[str] = field(default_factory=list)
    retry_after: str | None = None
    collection_info: dict[str, Any] | None = None
    facet_hits: list[dict[str, Any]] = field(default_factory=list)
    server_version: str = "1.20.0"
    requests: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)
    bodies: list[tuple[str, str, Any]] = field(default_factory=list)

    def headers_of_requests(self) -> list[dict[str, str]]:
        """The headers of each request, in the order the server received them."""
        return [headers for _, _, headers in self.requests]


def _served_result(served: ServedQdrant, prefix: str, method: str, path: str) -> Any:
    """The `result` of the REST answer for one request, or None for a path the server lacks."""
    if method == "GET" and path == f"{prefix}/collections":
        return {"collections": [{"name": name} for name in served.collections]}
    if not path.startswith(f"{prefix}/collections/"):
        return None
    is_collection = path.removeprefix(prefix).count("/") == 2
    if method == "GET" and served.collection_info is not None and is_collection:
        return served.collection_info
    if method == "POST" and path.endswith("/points/query"):
        return {"points": served.points}
    if method == "POST" and path.endswith("/facet"):
        return {"hits": served.facet_hits}
    if method == "POST" and path.endswith("/points/payload"):
        status = served.payload_statuses.pop(0) if served.payload_statuses else "completed"
        return {"operation_id": 0, "status": status}
    if method == "PUT" and path.endswith(("/index", "/points")):
        return {"operation_id": 0, "status": "completed"}
    if method == "PUT" or (method == "PATCH" and is_collection):
        return True
    if method == "DELETE" and is_collection:
        return True
    return None


def _build_served_response(
    served: ServedQdrant, prefix: str, method: str, path: str
) -> tuple[int, str, bytes]:
    """Compute `(status, content_type, body)` for a `serving_qdrant` request."""
    if served.error_statuses:
        status = served.error_statuses.pop(0)
        page = served.error_body or (
            f"<html><body><h1>{status} {HTTPStatus(status).phrase}</h1></body></html>"
        )
        return status, "text/html", page.encode()
    if method == "GET" and path in {f"{prefix}/", prefix or "/"}:
        info_body = json.dumps(
            {"title": "qdrant - vector search engine", "version": served.server_version}
        ).encode()
        return 200, "application/json", info_body
    result = _served_result(served, prefix, method, path)
    if result is None:
        return 404, "application/json", b"{}"
    body = json.dumps({"result": result, "status": "ok", "time": 0.0}).encode()
    return 200, "application/json", body


@contextmanager
def serving_qdrant(
    *,
    prefix: str = "",
    collections: Sequence[str] = (),
    points: Sequence[dict[str, Any]] = (),
    server_version: str = "1.20.0",
) -> Iterator[ServedQdrant]:
    """A loopback server that speaks the part of the Qdrant REST API that searches and collection setup use.

    It answers `GET <prefix>/collections` with `collections`, `GET <prefix>/collections/<name>`
    with `collection_info` when the test sets it, `POST <prefix>/collections/<name>/
    points/query` with `points`, `POST <prefix>/collections/<name>/facet` with `facet_hits`, and
    `POST <prefix>/collections/<name>/points/payload`, `PUT` of a collection, of its index or of its points, and `PATCH` and `DELETE` of a collection with success. A payload
    write answers the next status of `payload_statuses`, or `completed` when it is empty. Every other
    path answers 404, as a collection that does not exist does. It records each request's method,
    path and headers, and the JSON body of each request that has one. The next `drop_connections` requests are cut without an answer, as a tunnel
    that closes a keep-alive connection cuts them. Each of the next requests after them takes the
    first status of `error_statuses` and gets that status with an HTML body, or with `error_body`
    when the test sets it, as a proxy in front of Qdrant answers when its backend does not. A test of what the real native client sends or
    retries, such as its API key header, the proxy prefix of a cluster address or the retry of a
    dropped connection or of a gateway answer, reads the record. The prefix is the path that a
    Kubernetes API server proxies a Service under.
    """
    served = ServedQdrant(
        url="",
        collections=list(collections),
        points=list(points),
        server_version=server_version,
    )

    class Handler(BaseHTTPRequestHandler):
        def _answer(self) -> None:
            method = self.command
            headers = {k.lower(): v for k, v in self.headers.items()}
            served.requests.append((method, self.path, headers))
            length = int(headers.get("content-length", "0"))
            if length:
                served.bodies.append((method, self.path, json.loads(self.rfile.read(length))))
            if served.drop_connections > 0:
                served.drop_connections -= 1
                self.close_connection = True
                return
            status, content_type, body = _build_served_response(
                served, prefix, method, self.path.split("?")[0]
            )
            self.send_response(status)
            if status >= 400 and served.retry_after is not None:
                self.send_header("Retry-After", served.retry_after)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    for verb in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        setattr(Handler, f"do_{verb}", Handler._answer)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    served.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        yield served
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def qdrant() -> Iterator[Any]:
    """Install an in-memory FakeQdrantClient as the Qdrant seam override, and return it."""
    from devops_cli.ai.rag.qdrant import install_qdrant_client, reset_qdrant_client

    fake = FakeQdrantClient()
    install_qdrant_client(fake)
    try:
        yield fake
    finally:
        reset_qdrant_client()
