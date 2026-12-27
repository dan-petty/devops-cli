"""Tests for gateway cross-encoder reranking in SemanticRetriever and `devops ai rag eval` (#4972)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from typer.testing import CliRunner

from devops_cli.ai.benchmark.retrieval_eval import (
    RetrievalRunFile,
    load_eval_set,
    write_run_file,
)
from devops_cli.ai.rag.embeddings import EmbeddingsEngine
from devops_cli.ai.rag.reranker import GatewayReranker
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.config.constants import CONST_RAG_RERANK_MAX_DOC_CHARS
from devops_cli.config.defaults import (
    DEFAULT_RAG_EMBEDDING_TIMEOUT,
    DEFAULT_RAG_RERANK_CANDIDATES,
    DEFAULT_RAG_RERANK_MODEL,
    DEFAULT_RAG_RERANK_TIMEOUT,
)
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.main import app
from devops_cli.telemetry.instruments import RAG_QUERY_DURATION, RAG_RERANK_TOTAL
from tests.support.fakes.git import GitFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessFake

GATEWAY_URL = "https://gateway.example.com"


class _FakeQdrant:
    """In-memory Qdrant stub that records search calls and serves deterministic points."""

    def __init__(self, points: list[dict[str, Any]]) -> None:
        self._points = points
        self.search_calls: list[dict[str, Any]] = []
        self.deleted: list[str] = []
        self.upserted: dict[str, list[dict[str, Any]]] = {}

    def is_alive(self) -> bool:
        return True

    def ensure_collection(self, name: str, vector_size: int, *, text_index: bool = False) -> None:
        self.upserted.setdefault(name, [])

    def upsert_points(self, collection: str, points: list[dict[str, Any]]) -> None:
        self.upserted[collection] = list(points)

    def delete_collection(self, collection: str) -> None:
        self.deleted.append(collection)

    def get_collection_info(self, _collection: str) -> dict[str, Any]:
        return {}

    def scroll_points(self, _collection: str, **_kwargs: Any) -> tuple[list[dict[str, Any]], None]:
        return [], None

    def search_points(
        self,
        collection: str,
        query_vector: list[float],
        *,
        limit: int = 5,
        filter_payload: dict[str, Any] | None = None,
        query_text: str | None = None,
        prefetch_limit: int = 100,
        rrf_k: int = 61,
        with_payload: Any = True,
    ) -> list[dict[str, Any]]:
        self.search_calls.append(
            {
                "collection": collection,
                "limit": limit,
                "query_text": query_text,
                "filter_payload": filter_payload,
            }
        )
        if collection in self.upserted:
            return [
                {"id": p["id"], "score": 1.0 / (idx + 1), "payload": p["payload"]}
                for idx, p in enumerate(self.upserted[collection][:limit])
            ]
        return list(self._points[:limit])


def _make_points(count: int, *, content_prefix: str = "chunk") -> list[dict[str, Any]]:
    return [
        {
            "id": f"pt-{idx}",
            "score": float(count - idx),
            "payload": {
                "chunk_id": f"pt-{idx}",
                "file_path": f"src/mod_{idx}.py",
                "start_line": 1,
                "end_line": 10,
                "content": f"{content_prefix}-{idx}",
                "language": "python",
                "doc_type": "code",
                "category": "code",
                "project_name": "demo",
                "visibility": "public",
            },
        }
        for idx in range(count)
    ]


def _gateway_embedder(
    *, provider: str = "gateway", gateway_enabled: bool = False
) -> EmbeddingsEngine:
    cfg = AIConfig(
        provider=provider,
        gateway_url=GATEWAY_URL,
        gateway_enabled=gateway_enabled,
    )
    return EmbeddingsEngine(ai_config=cfg, api_key="sk-test", valkey_client=None)


def _ollama_embedder() -> EmbeddingsEngine:
    cfg = AIConfig(provider="ollama", ollama_urls=["http://127.0.0.1:11434"])
    return EmbeddingsEngine(ai_config=cfg, valkey_client=None)


def _serve_embed_and_rerank(
    web: WebFake,
    *,
    rerank_handler: Any,
) -> dict[str, list[httpx2.Request]]:
    seen: dict[str, list[httpx2.Request]] = {"embeddings": [], "rerank": [], "ollama": []}

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path.endswith("/embeddings"):
            seen["embeddings"].append(request)
            body = json.loads(request.content.decode("utf-8"))
            inputs = body.get("input", [])
            return httpx2.Response(
                200,
                json={"data": [{"embedding": [0.1, 0.2, 0.3]} for _ in inputs]},
            )
        if request.url.path.endswith("/api/embed"):
            seen["ollama"].append(request)
            body = json.loads(request.content.decode("utf-8"))
            inputs = body.get("input", [])
            return httpx2.Response(
                200,
                json={"embeddings": [[0.1, 0.2, 0.3] for _ in inputs]},
            )
        if request.url.path.endswith("/rerank"):
            seen["rerank"].append(request)
            return rerank_handler(request)
        return None

    web.serve(handler)
    return seen


def test_default_rerank_settings_and_public_signatures() -> None:
    """Default rerank settings match ADR 0073 and SemanticRetriever has the public signatures that its
    callers use."""
    settings = Settings()
    assert settings.ai.rag.rerank_model == DEFAULT_RAG_RERANK_MODEL
    assert settings.ai.rag.rerank_model == "Alibaba-NLP/gte-reranker-modernbert-base"
    assert settings.ai.rag.rerank_candidates == DEFAULT_RAG_RERANK_CANDIDATES == 50
    assert DEFAULT_RAG_RERANK_TIMEOUT == 5.0
    assert DEFAULT_RAG_RERANK_TIMEOUT < DEFAULT_RAG_EMBEDDING_TIMEOUT

    init_sig = inspect.signature(SemanticRetriever.__init__)
    assert list(init_sig.parameters) == [
        "self",
        "qdrant",
        "embedder",
        "collection",
        "default_top_k",
    ]
    assert init_sig.parameters["collection"].kind is inspect.Parameter.KEYWORD_ONLY
    assert init_sig.parameters["default_top_k"].default is None

    search_sig = inspect.signature(SemanticRetriever.search)
    assert list(search_sig.parameters) == [
        "self",
        "query",
        "query_vector",
        "top_k",
        "project",
        "language",
        "category",
        "file_filter",
        "doc_classes",
        "hybrid",
        "include_excluded",
    ]
    assert search_sig.parameters["hybrid"].default is True
    assert search_sig.parameters["include_excluded"].default is False


def test_retriever_without_reranker_sends_no_rerank_request_and_fetches_the_fused_hits(
    web: WebFake,
) -> None:
    """The copy without a reranker gives the fused order with no rerank call, and the retriever
    keeps its reranker (#10244)."""
    seen = _serve_embed_and_rerank(web, rerank_handler=lambda _req: httpx2.Response(500))
    qdrant = _FakeQdrant(_make_points(80))
    retriever = SemanticRetriever(qdrant, _gateway_embedder(), collection="test_coll")

    found = retriever.without_reranker().search("how does auth work", top_k=25)

    assert retriever.reranker is not None

    assert [result.chunk.id for result in found] == [f"pt-{idx}" for idx in range(25)]
    assert (qdrant.search_calls[0]["limit"], seen["rerank"]) == (27, [])


def test_reranker_selection_and_raised_hybrid_fetch_limit(
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gateway embedder builds GatewayReranker and raises Qdrant fetch limit; ollama sends no rerank."""
    seen = _serve_embed_and_rerank(
        web,
        rerank_handler=lambda req: httpx2.Response(
            200,
            json={"results": [{"index": 0, "relevance_score": 0.9}]},
        ),
    )
    monkeypatch.setenv("DEVOPS_CLI_AI_RAG_RERANK_CANDIDATES", "80")

    qdrant_gw = _FakeQdrant(_make_points(80))
    qdrant_ol = _FakeQdrant(_make_points(80))

    gw_retriever = SemanticRetriever(qdrant_gw, _gateway_embedder(), collection="test_coll")
    ol_retriever = SemanticRetriever(qdrant_ol, _ollama_embedder(), collection="test_coll")

    assert isinstance(gw_retriever.reranker, GatewayReranker)
    assert ol_retriever.reranker is None

    gw_retriever.search("how does auth work", top_k=5)
    ol_retriever.search("how does auth work", top_k=5)

    assert qdrant_gw.search_calls[0]["limit"] == 80
    assert qdrant_ol.search_calls[0]["limit"] == 7
    assert len(seen["rerank"]) == 1

    # Also covers provider=litellm and gateway_enabled=True
    assert isinstance(
        SemanticRetriever(
            qdrant_gw, _gateway_embedder(provider="litellm"), collection="c"
        ).reranker,
        GatewayReranker,
    )
    assert isinstance(
        SemanticRetriever(
            qdrant_gw,
            _gateway_embedder(provider="openai", gateway_enabled=True),
            collection="c",
        ).reranker,
        GatewayReranker,
    )


def test_rerank_payload_truncation_order_and_shared_gateway_headers(
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rerank sends top 50 fused docs truncated to 2400 chars, reorders by relevance_score, and reuses gateway headers."""
    captured_timeouts: list[httpx2.Timeout] = []
    real_http_client = __import__(
        "devops_cli.ai.rag.reranker", fromlist=["http_client"]
    ).http_client

    def _spy_http_client(level: Any, **kwargs: Any) -> Any:
        captured_timeouts.append(kwargs["timeout"])
        return real_http_client(level, **kwargs)

    monkeypatch.setattr("devops_cli.ai.rag.reranker.http_client", _spy_http_client)

    points = _make_points(80, content_prefix="fused")
    points[0]["payload"]["content"] = "X" * 3000

    seen = _serve_embed_and_rerank(
        web,
        rerank_handler=lambda req: httpx2.Response(
            200,
            json={
                "results": [
                    {"index": 12, "relevance_score": 0.4},
                    {"index": 3, "relevance_score": 0.95},
                    {"index": 7, "relevance_score": 0.8},
                    {"index": 1, "relevance_score": 0.6},
                    {"index": 0, "relevance_score": 0.5},
                ]
            },
        ),
    )

    qdrant = _FakeQdrant(points)
    retriever = SemanticRetriever(qdrant, _gateway_embedder(), collection="test_coll")
    hits = retriever.search("rerank fused order", top_k=5, hybrid=True)

    assert len(seen["rerank"]) == 1
    req = seen["rerank"][0]
    body = json.loads(req.content.decode("utf-8"))
    assert body["model"] == "Alibaba-NLP/gte-reranker-modernbert-base"
    assert body["query"] == "rerank fused order"
    assert body["top_n"] == 5
    assert len(body["documents"]) == 50
    assert len(body["documents"][0]) == CONST_RAG_RERANK_MAX_DOC_CHARS == 2400
    assert body["documents"][1] == "fused-1"
    assert body["documents"][2] == "fused-2"

    # Reordered by descending relevance_score and capped at k=5
    assert [h.chunk.file_path for h in hits] == [
        "src/mod_3.py",
        "src/mod_7.py",
        "src/mod_1.py",
        "src/mod_0.py",
        "src/mod_12.py",
    ]
    assert [h.score for h in hits] == [0.95, 0.8, 0.6, 0.5, 0.4]

    # Gateway base URL, API key, and caller headers match embedding request
    embed_req = seen["embeddings"][0]
    assert req.url.host == embed_req.url.host
    assert (
        req.headers.get("authorization")
        == embed_req.headers.get("authorization")
        == "Bearer sk-test"
    )
    assert req.headers.get("x-litellm-end-user") == embed_req.headers.get("x-litellm-end-user")
    assert captured_timeouts[0].read == DEFAULT_RAG_RERANK_TIMEOUT == 5.0


def test_rerank_fallback_on_503_timeout_and_telemetry(
    web: WebFake,
    otlp: FakeCollector,
) -> None:
    """503 and timeout return fused order without error and emit rerank stage + ok/fallback counts."""
    mode = {"behavior": "ok"}

    def rerank_handler(_req: httpx2.Request) -> httpx2.Response:
        if mode["behavior"] == "ok":
            return httpx2.Response(
                200,
                json={
                    "results": [
                        {"index": 2, "relevance_score": 0.99},
                        {"index": 0, "relevance_score": 0.5},
                    ]
                },
            )
        if mode["behavior"] == "503":
            return httpx2.Response(503, json={"error": "unavailable"})
        raise httpx2.ReadTimeout("rerank timed out")

    _serve_embed_and_rerank(web, rerank_handler=rerank_handler)

    points = _make_points(5, content_prefix="doc")
    qdrant_gw = _FakeQdrant(points)
    qdrant_plain = _FakeQdrant(points)
    gw_retriever = SemanticRetriever(qdrant_gw, _gateway_embedder(), collection="test_coll")
    plain_retriever = SemanticRetriever(qdrant_plain, _ollama_embedder(), collection="test_coll")

    expected_fused = [h.chunk.file_path for h in plain_retriever.search("q", top_k=2)]

    # 1) ok rerank
    ok_hits = gw_retriever.search("q", top_k=2)
    assert [h.chunk.file_path for h in ok_hits] == ["src/mod_2.py", "src/mod_0.py"]

    # 2) HTTP 503 fallback
    mode["behavior"] = "503"
    hits_503 = gw_retriever.search("q", top_k=2)
    assert [h.chunk.file_path for h in hits_503] == expected_fused

    # 3) Timeout fallback
    mode["behavior"] = "timeout"
    hits_timeout = gw_retriever.search("q", top_k=2)
    assert [h.chunk.file_path for h in hits_timeout] == expected_fused

    rerank_stage_points = [
        attrs for attrs, _ in otlp.points(RAG_QUERY_DURATION.name) if attrs.get("stage") == "rerank"
    ]
    assert any(a.get("outcome") == "ok" for a in rerank_stage_points)
    assert any(a.get("outcome") == "fallback" for a in rerank_stage_points)

    counter_points = otlp.points(RAG_RERANK_TOTAL.name)
    ok_total = sum(v for a, v in counter_points if a.get("outcome") == "ok")
    fallback_total = sum(v for a, v in counter_points if a.get("outcome") == "fallback")
    assert ok_total == 1
    assert fallback_total == 2


def test_cli_and_mcp_consumers_return_reranked_order(
    web: WebFake,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops ai rag query` and MCP `ai_rag_query` return gateway relevance_score order."""
    import asyncio
    import sys

    from devops_cli.ai.mcp.server import mcp

    _serve_embed_and_rerank(
        web,
        rerank_handler=lambda _req: httpx2.Response(
            200,
            json={
                "results": [
                    {"index": 2, "relevance_score": 0.99},
                    {"index": 0, "relevance_score": 0.4},
                ]
            },
        ),
    )
    points = _make_points(4, content_prefix="body")
    qdrant = _FakeQdrant(points)
    embedder = _gateway_embedder()

    monkeypatch.setattr(
        "devops_cli.ai.rag.indexer.resolve_rag_components",
        lambda *_a, **_k: (qdrant, embedder, "test_coll"),
    )

    runner = CliRunner()
    cli_res = runner.invoke(
        app,
        ["ai", "rag", "query", "find reranked hit", "--top-k", "2"],
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert cli_res.output.index("src/mod_2.py") < cli_res.output.index("src/mod_0.py")

    # MCP ai_rag_query tool dispatches through `devops_cli.entry`
    def _dispatch_in_process(call: Any) -> ProcessAnswer:
        argv = list(call.argv)
        entry_idx = argv.index("devops_cli.entry")
        sub_args = argv[entry_idx + 1 :]
        res = runner.invoke(app, sub_args)
        return ProcessAnswer(stdout=res.output, returncode=res.exit_code)

    process_fake.answer(
        (
            sys.executable,
            "-P",
            "-W",
            "ignore",
            "-m",
            "devops_cli.entry",
            "ai",
            "rag",
            "query",
            "find reranked hit",
            "--top-k",
            "2",
        ),
        _dispatch_in_process,
    )
    mcp_raw = asyncio.run(mcp.call_tool("ai_rag_query", {"query": "find reranked hit", "top_k": 2}))
    mcp_text = str(mcp_raw)
    assert mcp_text.index("src/mod_2.py") < mcp_text.index("src/mod_0.py")


def test_rag_eval_command_and_dry_run(
    web: WebFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_fake: GitFake,
) -> None:
    """`devops ai rag eval --arm rerank --compare ...` prints paired nDCG@10 delta, CI, and p-value."""
    _serve_embed_and_rerank(
        web,
        rerank_handler=lambda req: httpx2.Response(
            200,
            json={
                "results": [
                    {"index": idx, "relevance_score": 1.0 - idx * 0.1}
                    for idx in range(len(json.loads(req.content.decode("utf-8"))["documents"]))
                ]
            },
        ),
    )

    eval_path = tmp_path / "evalset.json"
    eval_path.write_text(
        json.dumps(
            {
                "name": "mini-eval",
                "corpus_commit": "abc123",
                "queries": [
                    {
                        "qid": "q1",
                        "kind": "issue_fix",
                        "query": "How does feature A work?",
                        "relevant": {"docs/a.md": 2},
                    },
                    {
                        "qid": "q2",
                        "kind": "issue_fix",
                        "query": "Which file defines feature B?",
                        "relevant": {"docs/b.md": 2},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    baseline_path = tmp_path / "run_main.json"
    write_run_file(
        RetrievalRunFile(
            arm="main",
            results={"q1": ("c-b", "c-a"), "q2": ("c-a", "c-b")},
            chunks={"c-a": "docs/a.md", "c-b": "docs/b.md"},
        ),
        baseline_path,
    )
    out_path = tmp_path / "run_rerank.json"

    qdrant = _FakeQdrant([])
    embedder = _gateway_embedder()
    monkeypatch.setattr(
        "devops_cli.ai.rag.indexer.resolve_rag_components",
        lambda *_a, **_k: (qdrant, embedder, "test_coll"),
    )
    monkeypatch.setattr(
        "devops_cli.ai.benchmark.retrieval_eval_runner.load_pinned_corpus_documents",
        lambda _root, _commit, _paths: [
            ("docs/a.md", "Feature A documentation and behavior details."),
            ("docs/b.md", "Feature B documentation and census details."),
        ],
    )

    git_fake.replay("pinned_corpus")
    runner = CliRunner()
    dry = runner.invoke(
        app,
        [
            "ai",
            "rag",
            "eval",
            "--arm",
            "rerank",
            "--eval-set",
            str(eval_path),
            "--compare",
            str(baseline_path),
            "--dry-run",
        ],
    )
    assert dry.exit_code == 0, dry.output
    assert "/v1/rerank" in dry.output

    result = runner.invoke(
        app,
        [
            "ai",
            "rag",
            "eval",
            "--arm",
            "rerank",
            "--eval-set",
            str(eval_path),
            "--compare",
            str(baseline_path),
            "--repo-root",
            str(tmp_path / "repo"),
            "--output",
            str(out_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Paired Retrieval Comparison: rerank minus main" in result.output
    assert "natural_language" in result.output
    assert "ndcg@10" in result.output
    assert out_path.is_file()
    loaded_eval = load_eval_set(eval_path)
    assert len(loaded_eval.queries) == 2


def test_gateway_reranker_edge_cases_and_corpus_matcher(
    web: WebFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_fake: GitFake,
) -> None:
    """Cover empty pools, missing gateway URL, malformed payloads, and eval corpus matching."""
    from types import SimpleNamespace

    from devops_cli.ai.rag.models import CodeChunk, SearchResult
    from devops_cli.commands.rag import _matches_eval_corpus

    chunk_a = CodeChunk(
        id="c1",
        file_path="src/a.py",
        start_line=1,
        end_line=2,
        content="alpha",
        language="python",
    )
    chunk_b = CodeChunk(
        id="c2",
        file_path="src/b.py",
        start_line=1,
        end_line=2,
        content="beta",
        language="python",
    )
    pool = [SearchResult(chunk=chunk_a, score=0.9), SearchResult(chunk=chunk_b, score=0.5)]

    # Empty pool returns ok with 0 calls
    reranker = GatewayReranker(_gateway_embedder())
    assert reranker.rerank("q", [], top_k=5) == ([], "ok")

    # Missing gateway URL falls back cleanly
    no_url = GatewayReranker(
        SimpleNamespace(ai_config=SimpleNamespace(gateway_url="", api_base_url=""))
    )
    res_no_url, out_no_url = no_url.rerank("q", pool, top_k=2)
    assert out_no_url == "fallback"
    assert [r.chunk.file_path for r in res_no_url] == ["src/a.py", "src/b.py"]

    # Malformed payloads (non-dict, empty results, invalid entries) fall back cleanly
    for bad_body in (
        ["not-a-dict"],
        {"results": []},
        {
            "results": [
                "bad",
                {"index": True, "relevance_score": 1.0},
                {"index": 99, "relevance_score": 1.0},
                {"index": 0, "relevance_score": "nan"},
            ]
        },
    ):
        web.serve(lambda _req, b=bad_body: httpx2.Response(200, json=b))
        fallback_hits, outcome = reranker.rerank("q", pool, top_k=2)
        assert outcome == "fallback"
        assert [r.chunk.file_path for r in fallback_hits] == ["src/a.py", "src/b.py"]

    # Corpus path matcher
    assert _matches_eval_corpus("README.md") is True
    assert _matches_eval_corpus("CHANGELOG.md") is False
    assert _matches_eval_corpus("docs/TESTING.md") is True
    assert _matches_eval_corpus("k8s/README.md") is True
    assert _matches_eval_corpus("src/devops_cli/ai/rag/reranker.py") is True
    assert _matches_eval_corpus("tests/test_other.py") is False

    # Eval command exits 1 when corpus cannot be read
    eval_path = tmp_path / "evalset.json"
    eval_path.write_text(
        json.dumps(
            {
                "name": "empty",
                "corpus_commit": "abc123",
                "queries": [
                    {"qid": "q1", "kind": "issue_fix", "query": "x", "relevant": {"a.md": 1}}
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "devops_cli.ai.benchmark.retrieval_eval_runner.load_pinned_corpus_documents",
        lambda *_a, **_k: [],
    )
    git_fake.replay("pinned_corpus")
    runner = CliRunner()
    empty_res = runner.invoke(
        app,
        ["ai", "rag", "eval", "--eval-set", str(eval_path), "--repo-root", str(tmp_path / "repo")],
    )
    assert empty_res.exit_code == 1
    assert "No corpus documents" in empty_res.output
