"""Tests for Qdrant server version guard, `text_index` gating, and caller opt-in (#9901)."""

from __future__ import annotations

from pathlib import Path

import pytest
from qdrant_client import QdrantClient as NativeQdrantClient
from qdrant_client import models as qmodels

from devops_cli.ai.benchmark.gold_set import GoldSet, GoldSetEntry
from devops_cli.ai.benchmark.gold_set_scorer import (
    GoldSetDocument,
    score_gold_set,
)
from devops_cli.ai.benchmark.retrieval_eval import EvalQuery, RetrievalEvalSet
from devops_cli.ai.benchmark.retrieval_eval_runner import run_retrieval_eval
from devops_cli.ai.page_text import PageText
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.qdrant import QdrantClient, QdrantServerTooOldError
from devops_cli.ai.research.store import ResearchStore
from devops_cli.config.constants import CONST_RAG_PAYLOAD_INDEXES, CONST_RAG_TEXT_INDEX_FIELD
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.qdrant import FakeQdrantClient, serving_qdrant

pytestmark = [
    pytest.mark.usefixtures("keyring_store"),
    pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection"),
    pytest.mark.live("git"),
]


def test_content_index_params_from_constants_use_code_tokenizer_and_bm25() -> None:
    """`CONST_RAG_PAYLOAD_INDEXES` builds a `TextIndexParams` with `code` tokenizer and BM25 scoring."""
    spec = next(
        s for s in CONST_RAG_PAYLOAD_INDEXES if s["field_name"] == CONST_RAG_TEXT_INDEX_FIELD
    )
    assert spec.get("requires_text_index") is True
    params = qmodels.TextIndexParams(**spec["field_schema"])
    assert params.tokenizer == qmodels.TokenizerType.CODE
    assert params.scoring is not None
    assert params.scoring.type == qmodels.TextScoringType.BM25


def test_existing_collection_without_content_index_refuses_server_below_1_20() -> None:
    """An existing collection missing `content` refuses Qdrant < 1.20.0 without creating any index."""
    native = NativeQdrantClient(location=":memory:")
    native.create_collection(
        "devops_rag",
        vectors_config={"dense": qmodels.VectorParams(size=4, distance=qmodels.Distance.COSINE)},
    )
    with serving_qdrant(server_version="1.19.0") as served:
        served.collection_info = native.get_collection("devops_rag").model_dump(mode="json")
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        with pytest.raises(QdrantServerTooOldError, match=r"1\.19\.0"):
            client.ensure_collection("devops_rag", 4, text_index=True)

    assert not [entry for entry in served.bodies if entry[0] == "PUT" and "/index" in entry[1]]


@pytest.mark.parametrize("text_index", [True, False])
def test_new_collection_refuses_server_below_1_20_without_creating(text_index: bool) -> None:
    """A new collection raises `QdrantServerTooOldError` (unwrapped) and sends no PUT (#11074)."""
    with serving_qdrant(server_version="1.19.0") as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        with pytest.raises(QdrantServerTooOldError, match=r"1\.19\.0") as exc_info:
            client.ensure_collection("devops_rag", 4, text_index=text_index)
        assert type(exc_info.value) is QdrantServerTooOldError

    assert not [entry for entry in served.requests if entry[0] == "PUT"]


def test_unparseable_server_version_raises_server_too_old() -> None:
    """An unparseable version string cannot prove support and raises `QdrantServerTooOldError`."""
    with serving_qdrant(server_version="dev-unknown") as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        with pytest.raises(QdrantServerTooOldError, match="dev-unknown"):
            client.ensure_collection("devops_rag", 4, text_index=True)


def test_existing_collection_without_text_index_skips_version_check_and_content_index() -> None:
    """An existing collection works on Qdrant 1.19.0 when the caller omits `text_index`.

    The client does not read `GET /`, does not create the collection and does not index `content`.
    """
    native = NativeQdrantClient(location=":memory:")
    native.create_collection(
        "research",
        vectors_config={"dense": qmodels.VectorParams(size=4, distance=qmodels.Distance.COSINE)},
    )
    with serving_qdrant(server_version="1.19.0") as served:
        served.collection_info = native.get_collection("research").model_dump(mode="json")
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection("research", 4)

    root_gets = [path for method, path, _ in served.requests if method == "GET" and path == "/"]
    indexed_fields = [
        body["field_name"]
        for method, path, body in served.bodies
        if method == "PUT" and "/index" in path
    ]
    creates = [
        path for method, path, _ in served.bodies if method == "PUT" and "/index" not in path
    ]
    assert (root_gets, creates) == ([], [])
    assert indexed_fields
    assert CONST_RAG_TEXT_INDEX_FIELD not in indexed_fields


def test_verified_cache_does_not_skip_later_text_index_request() -> None:
    """A collection verified without `text_index` still checks and builds `content` when later requested."""
    with serving_qdrant(server_version="1.20.0") as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection("devops_rag", 4)
        native = NativeQdrantClient(location=":memory:")
        native.create_collection(
            "devops_rag",
            vectors_config={
                "dense": qmodels.VectorParams(size=4, distance=qmodels.Distance.COSINE)
            },
        )
        served.collection_info = native.get_collection("devops_rag").model_dump(mode="json")
        client.ensure_collection("devops_rag", 4, text_index=True)

    indexed_fields = [
        body["field_name"]
        for method, path, body in served.bodies
        if method == "PUT" and "/index" in path
    ]
    assert CONST_RAG_TEXT_INDEX_FIELD in indexed_fields


def test_callers_pass_expected_text_index_flag(tmp_path: Path) -> None:
    """WorkspaceIndexer and run_retrieval_eval pass `text_index=True`; ResearchStore and score_gold_set do not."""
    embedder = FakeEmbedder(dimension=4)

    # 1. WorkspaceIndexer -> text_index=True
    q_indexer = FakeQdrantClient()
    src = tmp_path / "repo"
    src.mkdir()
    (src / "app.py").write_text("def exact_identifier():\n    return 1\n", encoding="utf-8")
    indexer = WorkspaceIndexer(qdrant=q_indexer, embedder=embedder, collection="devops_rag")
    indexer.index_workspace(src, project="org/demo", visibility="public")
    indexer_calls = [kw for name, _, kw in q_indexer.calls if name == "ensure_collection"]
    assert indexer_calls
    assert all(kw.get("text_index") is True for kw in indexer_calls)

    # 2. run_retrieval_eval -> text_index=True
    q_eval = FakeQdrantClient()
    eval_set = RetrievalEvalSet(
        name="tiny",
        corpus_commit="abc1234",
        queries=(
            EvalQuery(
                qid="q1", kind="exact_identifier", query="exact_identifier", relevant={"a.py": 1}
            ),
        ),
    )
    run_retrieval_eval(
        eval_set,
        corpus_documents=[("a.py", "def exact_identifier():\n    return 1\n")],
        qdrant=q_eval,  # type: ignore[arg-type]
        embedder=embedder,
        arm="test-arm",
    )
    eval_calls = [kw for name, _, kw in q_eval.calls if name == "ensure_collection"]
    assert eval_calls
    assert all(kw.get("text_index") is True for kw in eval_calls)

    # 3. ResearchStore -> text_index=False
    q_research = FakeQdrantClient()
    store = ResearchStore(
        qdrant_client=q_research, embedder=embedder, collection_name="devops_research"
    )
    store.upsert(
        PageText(
            source_url="https://example.com/doc",
            text="Some research text about Qdrant.",
            fetched_at="2026-12-15T00:00:00Z",
            truncated=False,
        ),
        "What is Qdrant?",
    )
    research_calls = [kw for name, _, kw in q_research.calls if name == "ensure_collection"]
    assert research_calls
    assert all(kw.get("text_index") is False for kw in research_calls)

    # 4. score_gold_set -> text_index=False
    q_gold = FakeQdrantClient()
    gold_set = GoldSet(
        entries=[
            GoldSetEntry(
                id="g1",
                question="Qdrant sample",
                expected_source="doc.md",
                expected_answer="Qdrant documentation sample.",
                fact_type="project",
                reference="doc.md",
                stale=False,
                stale_reason="",
            )
        ]
    )
    score_gold_set(
        gold_set,
        [GoldSetDocument(path="doc.md", text="Qdrant documentation sample.")],
        source="kb",
        qdrant=q_gold,  # type: ignore[arg-type]
        embedder=embedder,
    )
    gold_calls = [kw for name, _, kw in q_gold.calls if name == "ensure_collection"]
    assert gold_calls
    assert all(kw.get("text_index") is False for kw in gold_calls)
