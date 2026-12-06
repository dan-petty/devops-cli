"""Autonomous Knowledge Base telemetry synchronisation on RAG use.

Emits RAG collection point gauges on first semantic retrieval in a process.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from typing import Any

from devops_cli.exceptions import DevOpsCLIError
from devops_cli.telemetry.instruments import RAG_POINTS, emit

logger = logging.getLogger(__name__)

_KB_SYNCED: bool = False
_KB_LOCK = threading.Lock()


def reset_kb_sync_state() -> None:
    """Reset process-local knowledge base synchronisation state (for testing)."""
    global _KB_SYNCED
    with _KB_LOCK:
        _KB_SYNCED = False


def _fetch_coll_points(qdrant: Any, coll: str) -> int | None:
    """Fetch point count for a vector collection safely."""
    if hasattr(qdrant, "count_points"):
        try:
            val = qdrant.count_points(coll)
            if isinstance(val, int):
                return val
        except (
            DevOpsCLIError,
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            AttributeError,
            TypeError,
        ):
            return None
    if hasattr(qdrant, "get_collection_info"):
        try:
            info = qdrant.get_collection_info(coll)
            if isinstance(info, dict):
                raw = info.get("points_count", 0)
                return int(raw) if isinstance(raw, (int, float)) else None
        except (
            DevOpsCLIError,
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            AttributeError,
            TypeError,
        ):
            return None
    return None


def _emit_rag_points_gauge(qdrant: Any, collections: Sequence[str]) -> None:
    """Emit devops_cli_rag_points gauge for vector collections on RAG use (#974)."""
    for coll in collections:
        if not coll:
            continue
        pts = _fetch_coll_points(qdrant, coll)
        if pts is not None:
            emit(RAG_POINTS, float(pts), {"collection": coll})


def ensure_knowledge_base_ready(
    qdrant: Any,
    embedder: Any,
    docs_collection: str,
    code_collection: str | None = None,
    *,
    force_check: bool = False,
) -> bool:
    """Emit RAG collection point gauges on first RAG use in this process (#974, #4921)."""
    del embedder
    global _KB_SYNCED

    with _KB_LOCK:
        if _KB_SYNCED and not force_check:
            return True

        if hasattr(qdrant, "is_alive"):
            alive = qdrant.is_alive()
            if not isinstance(alive, bool) or not alive:
                return False

        target_colls = [docs_collection]
        if code_collection:
            target_colls.append(code_collection)
        _emit_rag_points_gauge(qdrant, target_colls)

        # Knowledge base files live in and are indexed from the repository tree copy (#3917, #4921).
        _KB_SYNCED = True
        return True


__all__ = [
    "ensure_knowledge_base_ready",
    "reset_kb_sync_state",
]
