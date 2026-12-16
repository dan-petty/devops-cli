"""Gateway cross-encoder reranker for fused hybrid RAG candidates (#4972).

Calls the LiteLLM `/v1/rerank` route (Cohere request/response shape) using the same
gateway base URL, API key, HTTP client factory, and end-user caller headers as
`EmbeddingsEngine`. On any HTTP, timeout, or payload error the reranker logs one warning and
gives no order: `rerank` then returns the fused order and reports `fallback`, so a rerank
outage never fails a RAG query. `rank` gives the positions of plain documents, for a caller
whose records are no search results (the project brain, #10244).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any, Literal

import httpx2

from devops_cli.ai.client.network import gateway_caller_headers
from devops_cli.ai.rag.models import SearchResult
from devops_cli.config.constants import CONST_RAG_RERANK_MAX_DOC_CHARS
from devops_cli.config.defaults import (
    DEFAULT_RAG_RERANK_CANDIDATES,
    DEFAULT_RAG_RERANK_MODEL,
    DEFAULT_RAG_RERANK_TIMEOUT,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.http.egress import configured_level
from devops_cli.http.entry import http_client

logger = logging.getLogger(__name__)

RerankOutcome = Literal["ok", "fallback"]


def _rerank_endpoint(base_url: str) -> str:
    cleaned = base_url.rstrip("/")
    return f"{cleaned}/rerank" if cleaned.endswith("/v1") else f"{cleaned}/v1/rerank"


class GatewayReranker:
    """Rerank fused RAG candidates through the AI gateway `/v1/rerank` route (#4972)."""

    def __init__(
        self,
        embedder: Any,
        *,
        model: str | None = None,
        max_candidates: int | None = None,
        timeout: float = DEFAULT_RAG_RERANK_TIMEOUT,
        max_doc_chars: int = CONST_RAG_RERANK_MAX_DOC_CHARS,
    ) -> None:
        self._embedder = embedder
        self._model_override = model
        self._max_candidates_override = max_candidates
        self.timeout = float(timeout)
        self.max_doc_chars = int(max_doc_chars)

    @property
    def model(self) -> str:
        """Configured cross-encoder model name."""
        if self._model_override:
            return self._model_override
        from devops_cli.config.settings import load_settings

        return load_settings().ai.rag.rerank_model or DEFAULT_RAG_RERANK_MODEL

    @property
    def max_candidates(self) -> int:
        """Maximum fused candidates sent to `/v1/rerank`."""
        if self._max_candidates_override is not None:
            return max(1, self._max_candidates_override)
        from devops_cli.config.settings import load_settings

        return max(1, load_settings().ai.rag.rerank_candidates or DEFAULT_RAG_RERANK_CANDIDATES)

    def _base_url(self) -> str:
        gw_base = getattr(self._embedder, "gateway_base_url", None)
        if isinstance(gw_base, str) and gw_base:
            return gw_base.rstrip("/")
        ai_config = getattr(self._embedder, "ai_config", None)
        if ai_config is not None:
            url = getattr(ai_config, "gateway_url", None) or getattr(
                ai_config, "api_base_url", None
            )
            if isinstance(url, str) and url:
                return url.rstrip("/")
        return ""

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json", **gateway_caller_headers()}
        api_key = getattr(self._embedder, "api_key", None)
        if isinstance(api_key, str) and api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def _parse_response(
        self,
        payload: Any,
        size: int,
        top_k: int,
    ) -> list[tuple[int, float]] | None:
        if not isinstance(payload, dict):
            return None
        raw_items = payload.get("results")
        if not isinstance(raw_items, list) or not raw_items:
            return None

        scored: list[tuple[float, int]] = []
        seen: set[int] = set()
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            idx = entry.get("index")
            score = entry.get("relevance_score")
            if isinstance(idx, bool) or not isinstance(idx, int):
                continue
            if idx < 0 or idx >= size or idx in seen:
                continue
            if isinstance(score, bool) or not isinstance(score, int | float):
                continue
            seen.add(idx)
            scored.append((float(score), idx))

        if not scored:
            return None

        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        return [(idx, score) for score, idx in scored[:top_k]]

    def rank(
        self,
        query: str,
        documents: Sequence[str],
        *,
        top_k: int,
    ) -> list[tuple[int, float]] | None:
        """The `(position, relevance_score)` of the best `top_k` of `documents`, best first, by one
        gateway `/v1/rerank` call; None, after one warning, when the route gives no order."""
        base_url = self._base_url()
        if not base_url:
            logger.warning("Gateway rerank skipped: no gateway URL configured; using fused order")
            return None

        texts = [document[: self.max_doc_chars] for document in documents]
        endpoint = _rerank_endpoint(base_url)
        client_timeout = httpx2.Timeout(self.timeout, connect=min(self.timeout, 2.0))
        level = configured_level(getattr(self._embedder, "ai_config", None))

        try:
            with http_client(
                level,
                timeout=client_timeout,
                headers=gateway_caller_headers(),
            ) as client:
                response = client.post(
                    endpoint,
                    headers=self._headers(),
                    json={
                        "model": self.model,
                        "query": query,
                        "documents": texts,
                        "top_n": min(top_k, len(texts)),
                    },
                )
            if response.status_code != 200:
                logger.warning(
                    "Gateway rerank returned HTTP %s; falling back to fused order",
                    response.status_code,
                )
                return None
            parsed = self._parse_response(response.json(), len(texts), top_k)
        except (httpx2.HTTPError, TimeoutError, DevOpsCLIError, ValueError, TypeError) as exc:
            logger.warning("Gateway rerank failed (%s); falling back to fused order", exc)
            return None

        if parsed is None:
            logger.warning("Gateway rerank returned no usable results; falling back to fused order")
        return parsed

    def rerank(
        self,
        query: str,
        candidates: Sequence[SearchResult],
        *,
        top_k: int,
    ) -> tuple[list[SearchResult], RerankOutcome]:
        """Order `candidates` by gateway `/v1/rerank` `relevance_score`, falling back to fused order."""
        pool = list(candidates[: self.max_candidates])
        if not pool:
            return [], "ok"

        ranked = self.rank(query, [item.chunk.content for item in pool], top_k=top_k)
        if ranked is None:
            return list(pool[:top_k]), "fallback"
        return [SearchResult(chunk=pool[idx].chunk, score=score) for idx, score in ranked], "ok"


__all__ = ["GatewayReranker", "RerankOutcome"]
