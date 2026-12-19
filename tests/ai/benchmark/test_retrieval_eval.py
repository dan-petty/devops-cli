"""Tests for the end-to-end retrieval eval set, scorer, paired comparison, and runner (#5496)."""

from __future__ import annotations

import json
import socket
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from devops_cli.ai.benchmark.retrieval_eval import (
    EVAL_BOOTSTRAP_RESAMPLES,
    EVAL_PERMUTATION_RESAMPLES,
    EVAL_RNG_SEED,
    EvalQuery,
    RetrievalEvalSet,
    RetrievalRunFile,
    compare_retrieval_runs,
    format_eval_report,
    load_eval_set,
    load_run_file,
    score_retrieval_run,
)
from devops_cli.ai.benchmark.retrieval_eval_runner import run_retrieval_eval
from devops_cli.ai.rag.embedding_disk_cache import EmbeddingDiskCache
from devops_cli.ai.rag.embeddings import EmbeddingsEngine
from devops_cli.ai.rag.models import SearchResult
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.exceptions import ValidationError
from tests.support.fakes.http import WebFake
from tests.support.fakes.qdrant import FakeQdrantClient
from tests.support.paths import FIXTURES, REPO_ROOT

pytestmark = pytest.mark.live("git")

GOLD_SET_DIR = FIXTURES / "kb_gold_set"


def test_eval_set_file_pin_and_kind_counts() -> None:
    """`evalset.json` is pinned to `92087179`, keeps 24/18/20 study kinds, and holds >=15
    `code_behaviour` questions with integer grades (#5496)."""
    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")

    assert eval_set.corpus_commit == "92087179"
    kinds: dict[str, int] = {}
    for q in eval_set.queries:
        assert q.kind
        assert q.relevant
        assert all(isinstance(g, int) and not isinstance(g, bool) for g in q.relevant.values())
        kinds[q.kind] = kinds.get(q.kind, 0) + 1

    assert kinds["issue_fix"] == 24
    assert kinds["census_question"] == 18
    assert kinds["exact_identifier"] == 20
    assert kinds["code_behaviour"] >= 15


def test_eval_set_loader_rejects_missing_kind_and_non_integer_grade(tmp_path: Path) -> None:
    """Loader raises `ValidationError` naming the query and bad field when `kind` is missing or a
    relevant grade is not an integer (#5496)."""
    missing_kind = tmp_path / "missing_kind.json"
    missing_kind.write_text(
        json.dumps(
            {
                "name": "bad",
                "corpus_commit": "92087179",
                "queries": [{"qid": "q-no-kind", "query": "test", "relevant": {"a.py": 1}}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError) as exc_kind:
        load_eval_set(missing_kind)
    assert "q-no-kind" in str(exc_kind.value)
    assert "kind" in str(exc_kind.value)

    bad_grade = tmp_path / "bad_grade.json"
    bad_grade.write_text(
        json.dumps(
            {
                "name": "bad",
                "corpus_commit": "92087179",
                "queries": [
                    {
                        "qid": "q-bad-grade",
                        "kind": "issue_fix",
                        "query": "test",
                        "relevant": {"a.py": "high"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError) as exc_grade:
        load_eval_set(bad_grade)
    assert "q-bad-grade" in str(exc_grade.value)
    assert "relevant" in str(exc_grade.value)


def test_study_run_fixtures_schema_and_offline_scoring(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checked-in `b0.json`, `b0prod.json`, and `b2.json` satisfy the run schema and score
    0.386, 0.393, and 0.567 nDCG@10 within 0.001 with sockets blocked (#5496)."""

    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("network disabled in offline CI scoring test")

    monkeypatch.setattr(socket, "socket", _no_network)

    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")
    b0 = load_run_file(GOLD_SET_DIR / "b0.json")
    b0prod = load_run_file(GOLD_SET_DIR / "b0prod.json")
    b2 = load_run_file(GOLD_SET_DIR / "b2.json")

    assert all(len(hits) <= 100 for hits in b0.results.values())
    assert all(len(hits) <= 30 for hits in b0prod.results.values())
    assert all(len(hits) <= 100 for hits in b2.results.values())
    for run in (b0, b0prod, b2):
        for hits in run.results.values():
            for cid in hits:
                assert cid in run.chunks

    r_b0 = score_retrieval_run(eval_set, b0)
    r_b0prod = score_retrieval_run(eval_set, b0prod)
    r_b2 = score_retrieval_run(eval_set, b2)

    assert abs(r_b0.groups["all"].ndcg_at_10 - 0.386) <= 0.001
    assert abs(r_b0prod.groups["all"].ndcg_at_10 - 0.393) <= 0.001
    assert abs(r_b2.groups["all"].ndcg_at_10 - 0.567) <= 0.001

    for group_name in (
        "all",
        "natural_language",
        "issue_fix",
        "census_question",
        "exact_identifier",
    ):
        assert group_name in r_b0.groups
        group = r_b0.groups[group_name]
        assert 0.0 <= group.recall_at_5 <= 1.0
        assert 0.0 <= group.recall_at_10 <= 1.0
        assert 0.0 <= group.mrr_at_10 <= 1.0
        assert 0.0 <= group.ndcg_at_10 <= 1.0


def test_file_level_scoring_counts_each_file_once_at_best_rank() -> None:
    """Two chunks from the same file collapse to rank 1, promoting the next distinct file to
    rank 2 (#5496)."""
    eval_set = RetrievalEvalSet(
        name="synthetic",
        corpus_commit="92087179",
        queries=(
            EvalQuery(
                qid="q1",
                kind="code_behaviour",
                query="how does B work?",
                relevant={"b.py": 1},
            ),
        ),
    )
    run = RetrievalRunFile(
        arm="test",
        results={"q1": ("c1", "c2", "c3")},
        chunks={"c1": "a.py", "c2": "a.py", "c3": "b.py"},
    )

    report = score_retrieval_run(eval_set, run)

    # b.py must be at rank 2 (MRR = 0.5), not rank 3 (MRR = 0.333...)
    assert report.per_query["q1"].mrr_at_10 == pytest.approx(0.5)
    assert "code_behaviour" in report.groups
    rendered = format_eval_report(report)
    assert "code_behaviour" in rendered


def test_paired_comparison_b2_vs_b0_and_scipy_settings() -> None:
    """B2 vs B0 gives +0.181 within 0.001 with lower CI > 0, and calls SciPy bootstrap and
    permutation_test with exact pinned arguments (#5496)."""
    import scipy.stats

    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")
    b0 = load_run_file(GOLD_SET_DIR / "b0.json")
    b2 = load_run_file(GOLD_SET_DIR / "b2.json")

    real_bootstrap = scipy.stats.bootstrap
    real_perm = scipy.stats.permutation_test
    boot_calls: list[dict[str, Any]] = []
    perm_calls: list[dict[str, Any]] = []

    def _spy_bootstrap(*args: Any, **kwargs: Any) -> Any:
        boot_calls.append(kwargs)
        return real_bootstrap(*args, **kwargs)

    def _spy_perm(*args: Any, **kwargs: Any) -> Any:
        perm_calls.append(kwargs)
        return real_perm(*args, **kwargs)

    with (
        patch("scipy.stats.bootstrap", side_effect=_spy_bootstrap),
        patch("scipy.stats.permutation_test", side_effect=_spy_perm),
    ):
        comparison = compare_retrieval_runs(eval_set, b0, b2)

    overall = comparison.groups["all"]["ndcg@10"]
    assert abs(overall.mean_diff - 0.181) <= 0.001
    assert overall.ci95_low > 0.0
    assert overall.p_value < 0.05

    assert boot_calls
    assert all(
        call.get("n_resamples") == EVAL_BOOTSTRAP_RESAMPLES
        and call.get("paired") is True
        and call.get("rng") == EVAL_RNG_SEED
        for call in boot_calls
    )
    assert perm_calls
    assert all(
        call.get("permutation_type") == "samples"
        and call.get("n_resamples") == EVAL_PERMUTATION_RESAMPLES
        and call.get("rng") == EVAL_RNG_SEED
        for call in perm_calls
    )


def test_format_eval_report_separates_code_behaviour_from_other_kinds() -> None:
    """Rendered report puts `code_behaviour` in its own section apart from the study kinds (#5496)."""
    eval_set = RetrievalEvalSet(
        name="mixed",
        corpus_commit="92087179",
        queries=(
            EvalQuery(qid="f1", kind="issue_fix", query="fix", relevant={"a.py": 1}),
            EvalQuery(qid="b1", kind="code_behaviour", query="behav", relevant={"b.py": 2}),
        ),
    )
    run = RetrievalRunFile(
        arm="mixed-arm",
        results={"f1": ("c1",), "b1": ("c2",)},
        chunks={"c1": "a.py", "c2": "b.py"},
    )
    rendered = format_eval_report(score_retrieval_run(eval_set, run))
    assert "### code_behaviour" in rendered
    assert "### issue_fix" in rendered


def test_no_hand_written_ndcg_or_mrr_functions_in_src() -> None:
    """The retrieval eval modules define no hand-written nDCG or MRR function; `pytrec_eval`
    computes them (#5496)."""
    proc = subprocess.run(
        [
            "git",
            "grep",
            "-nE",
            r"def .*(ndcg|mrr)",
            "src/devops_cli/ai/benchmark/retrieval_eval.py",
            "src/devops_cli/ai/benchmark/retrieval_eval_runner.py",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.stdout.strip() == "", proc.stdout


def test_eval_runner_uses_temp_collection_production_seams_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """Runner indexes into a temporary Qdrant collection, deletes it in `finally`, calls
    `EmbeddingsEngine`, `SemanticRetriever.search`, and the rerank seam, writes <=100 hits with
    file paths, and makes zero embedding calls on a second cached run (#5496)."""
    import httpx2

    web.serve(
        lambda req: (
            httpx2.Response(
                200,
                json={
                    "results": [
                        {"index": idx, "relevance_score": 1.0 / (idx + 1)}
                        for idx in range(len(json.loads(req.content.decode("utf-8"))["documents"]))
                    ]
                },
            )
            if req.url.path.endswith("/rerank")
            else None
        )
    )
    eval_set = RetrievalEvalSet(
        name="mini",
        corpus_commit="92087179",
        queries=(
            EvalQuery(
                qid="q1", kind="code_behaviour", query="how alpha works", relevant={"a.py": 2}
            ),
            EvalQuery(qid="q2", kind="issue_fix", query="beta issue", relevant={"b.py": 1}),
        ),
    )
    corpus = [
        ("a.py", "def alpha_handler():\n    return 'alpha behaviour'\n"),
        ("b.py", "def beta_fix():\n    return 'beta issue fix'\n"),
    ]
    qdrant = FakeQdrantClient()
    cache = EmbeddingDiskCache(tmp_path / "embed_cache.sqlite3")

    embed_requests: list[list[str]] = []

    def _fake_batch(self: EmbeddingsEngine, texts: list[str], **_kwargs: Any) -> list[list[float]]:
        embed_requests.append(list(texts))
        return [[1.0, 0.0, 0.0, 0.0] if "alpha" in t else [0.0, 1.0, 0.0, 0.0] for t in texts]

    from devops_cli.config.settings import AIConfig

    monkeypatch.setattr(EmbeddingsEngine, "_dispatch_embed", _fake_batch)
    ai_config = AIConfig(provider="gateway", gateway_url="http://example.com:4000/v1")
    embedder = EmbeddingsEngine(
        ai_config,
        api_key="sk-test",
        valkey_client=None,
        disk_cache=cache,
    )

    search_calls = 0
    orig_search = SemanticRetriever.search

    def _spy_search(self: SemanticRetriever, *args: Any, **kwargs: Any) -> list[SearchResult]:
        nonlocal search_calls
        search_calls += 1
        return orig_search(self, *args, **kwargs)

    monkeypatch.setattr(SemanticRetriever, "search", _spy_search)

    rerank_calls = 0

    def _spy_rerank(query: str, results: list[SearchResult]) -> list[SearchResult]:
        nonlocal rerank_calls
        rerank_calls += 1
        return list(results)

    out_path = tmp_path / "run_out.json"
    run1 = run_retrieval_eval(
        eval_set,
        corpus_documents=corpus,
        qdrant=qdrant,
        embedder=embedder,
        reranker=_spy_rerank,
        arm="test-arm",
        output_path=out_path,
    )

    assert out_path.is_file()
    loaded = load_run_file(out_path)
    assert loaded == run1
    assert set(run1.results) == {"q1", "q2"}
    assert all(len(hits) <= 100 for hits in run1.results.values())
    assert all(cid in run1.chunks for hits in run1.results.values() for cid in hits)
    assert qdrant.collections == {}
    assert search_calls == 2
    assert rerank_calls == 2
    assert len(embed_requests) > 0

    # Second run reuses the disk cache and makes zero new embedding requests
    embed_requests.clear()
    run_retrieval_eval(
        eval_set,
        corpus_documents=corpus,
        qdrant=qdrant,
        embedder=embedder,
        reranker=_spy_rerank,
        arm="test-arm-2",
    )
    assert embed_requests == []
    assert qdrant.collections == {}


def test_format_comparison_report_and_loader_validation_errors(tmp_path: Path) -> None:
    """`format_comparison_report` renders all groups, and loaders reject malformed eval sets
    and run files with `ValidationError` (#5496)."""
    from devops_cli.ai.benchmark.retrieval_eval import format_comparison_report

    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")
    b0 = load_run_file(GOLD_SET_DIR / "b0.json")
    b2 = load_run_file(GOLD_SET_DIR / "b2.json")

    md = format_comparison_report(compare_retrieval_runs(eval_set, b0, b2))
    assert "| all |" in md
    assert "| natural_language |" in md
    assert "+0.181" in md

    # Degenerate zero-diff comparison (same run vs itself) produces 0.0 CI without NaN
    same = compare_retrieval_runs(eval_set, b0, b0)
    assert same.groups["all"]["ndcg@10"].mean_diff == 0.0
    assert same.groups["all"]["ndcg@10"].ci95_low == 0.0

    # No shared queries raises ValidationError
    disjoint_run = RetrievalRunFile(arm="disjoint", results={"behav-01": ()}, chunks={})
    with pytest.raises(ValidationError, match="no query ids"):
        compare_retrieval_runs(eval_set, b0, disjoint_run)
    empty_run = RetrievalRunFile(arm="empty", results={}, chunks={})
    assert score_retrieval_run(eval_set, empty_run).groups["all"].n == len(eval_set.queries)

    # Bad JSON / non-object JSON
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="cannot be loaded"):
        load_eval_set(bad_json)

    list_json = tmp_path / "list.json"
    list_json.write_text("[]", encoding="utf-8")
    with pytest.raises(ValidationError, match="object"):
        load_run_file(list_json)

    # Malformed eval set payloads
    for name, payload in [
        (
            "no_commit",
            {"queries": [{"qid": "q1", "kind": "k", "query": "t", "relevant": {"a": 1}}]},
        ),
        ("no_queries", {"corpus_commit": "92087179", "queries": []}),
        ("bad_item", {"corpus_commit": "92087179", "queries": ["not-a-dict"]}),
        (
            "no_qid",
            {
                "corpus_commit": "92087179",
                "queries": [{"kind": "k", "query": "t", "relevant": {"a": 1}}],
            },
        ),
        (
            "no_query",
            {
                "corpus_commit": "92087179",
                "queries": [{"qid": "q1", "kind": "k", "relevant": {"a": 1}}],
            },
        ),
        (
            "no_rel",
            {
                "corpus_commit": "92087179",
                "queries": [{"qid": "q1", "kind": "k", "query": "t", "relevant": {}}],
            },
        ),
        (
            "bool_grade",
            {
                "corpus_commit": "92087179",
                "queries": [{"qid": "q1", "kind": "k", "query": "t", "relevant": {"a": True}}],
            },
        ),
        (
            "blank_path",
            {
                "corpus_commit": "92087179",
                "queries": [{"qid": "q1", "kind": "k", "query": "t", "relevant": {"": 1}}],
            },
        ),
    ]:
        p = tmp_path / f"ev_{name}.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ValidationError) as exc_info:
            load_eval_set(p)
        assert exc_info.value.message

    # Malformed run file payloads
    for name, payload in [
        ("no_arm", {"results": {}, "chunks": {}}),
        ("no_results", {"arm": "a", "chunks": {}}),
        ("no_chunks", {"arm": "a", "results": {}}),
        ("bad_chunk_val", {"arm": "a", "results": {}, "chunks": {"c1": ""}}),
        ("bad_hits_type", {"arm": "a", "results": {"q1": "c1"}, "chunks": {"c1": "a.py"}}),
        ("over_100", {"arm": "a", "results": {"q1": ["c1"] * 101}, "chunks": {"c1": "a.py"}}),
        ("bad_hit_elem", {"arm": "a", "results": {"q1": [123]}, "chunks": {"c1": "a.py"}}),
        ("missing_chunk", {"arm": "a", "results": {"q1": ["c2"]}, "chunks": {"c1": "a.py"}}),
    ]:
        p = tmp_path / f"run_{name}.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ValidationError) as exc_info:
            load_run_file(p)
        assert exc_info.value.message


def test_load_pinned_corpus_documents_and_default_reranker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """`load_pinned_corpus_documents` reads files at commit `92087179` and skips missing paths;
    `run_retrieval_eval` works with default identity reranker and empty corpus (#5496)."""
    import httpx2

    from devops_cli.ai.benchmark.retrieval_eval_runner import load_pinned_corpus_documents
    from devops_cli.config.settings import AIConfig

    web.serve(
        lambda req: (
            httpx2.Response(
                200,
                json={
                    "results": [
                        {"index": idx, "relevance_score": 1.0 / (idx + 1)}
                        for idx in range(len(json.loads(req.content.decode("utf-8"))["documents"]))
                    ]
                },
            )
            if req.url.path.endswith("/rerank")
            else None
        )
    )

    docs = load_pinned_corpus_documents(REPO_ROOT, "92087179", ["README.md", "does_not_exist.xyz"])
    assert len(docs) == 1
    assert docs[0][0] == "README.md"
    assert docs[0][1]

    monkeypatch.setattr(
        EmbeddingsEngine,
        "_dispatch_embed",
        lambda self, texts, **_kw: [[1.0, 0.0, 0.0, 0.0] for _ in texts],
    )
    embedder = EmbeddingsEngine(
        AIConfig(provider="gateway", gateway_url="http://example.com:4000/v1"),
        api_key="sk-test",
        valkey_client=None,
    )
    qdrant = FakeQdrantClient()
    eval_set = RetrievalEvalSet(
        name="tiny",
        corpus_commit="92087179",
        queries=(
            EvalQuery(qid="q1", kind="code_behaviour", query="readme", relevant={"a.txt": 1}),
        ),
    )
    run = run_retrieval_eval(
        eval_set,
        corpus_documents=[("a.txt", "   \n")],
        qdrant=qdrant,
        embedder=embedder,
        arm="default-rerank",
    )
    assert run.results["q1"]
    assert qdrant.collections == {}


def test_run_retrieval_eval_upserts_dense_only_points_with_content_payload() -> None:
    """`run_retrieval_eval` writes dense-only vectors with chunk text in `payload.content` (#9901)."""
    from tests.support.fakes.embeddings import FakeEmbedder

    embedder = FakeEmbedder(dimension=4)
    qdrant = FakeQdrantClient()
    eval_set = RetrievalEvalSet(
        name="tiny",
        corpus_commit="92087179",
        queries=(
            EvalQuery(
                qid="q1",
                kind="exact_identifier",
                query="exact_identifier",
                relevant={"a.py": 1},
            ),
        ),
    )
    run_retrieval_eval(
        eval_set,
        corpus_documents=[("a.py", "def exact_identifier():\n    return 42\n")],
        qdrant=qdrant,  # type: ignore[arg-type]
        embedder=embedder,
        arm="content-text-index",
    )
    upsert_calls = [args for name, args, _ in qdrant.calls if name == "upsert_points"]
    assert len(upsert_calls) == 1
    points = upsert_calls[0][1]
    assert points
    for point in points:
        assert "bm25" not in point["vector"]
        assert "dense" in point["vector"]
        assert "exact_identifier" in point["payload"]["content"]


def test_checked_in_main_and_pre_rrf_live_runs_score_offline() -> None:
    """Checked-in live runs (`run_main.json` vs `run_pre_rrf.json`) score offline without
    network access and reproduce the PR summary metrics within 0.001 (#5496)."""
    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")
    run_pre = load_run_file(GOLD_SET_DIR / "run_pre_rrf.json")
    run_main = load_run_file(GOLD_SET_DIR / "run_main.json")

    rep_pre = score_retrieval_run(eval_set, run_pre)
    rep_main = score_retrieval_run(eval_set, run_main)
    comp = compare_retrieval_runs(eval_set, run_pre, run_main)

    assert rep_pre.groups["all"].ndcg_at_10 == pytest.approx(0.6003, abs=0.001)
    assert rep_main.groups["all"].ndcg_at_10 == pytest.approx(0.6534, abs=0.001)
    assert comp.groups["all"]["ndcg@10"].mean_diff == pytest.approx(0.0531, abs=0.001)
    assert comp.groups["code_behaviour"]["ndcg@10"].mean_diff == pytest.approx(0.4818, abs=0.001)
    assert comp.groups["exact_identifier"]["ndcg@10"].mean_diff == pytest.approx(-0.0818, abs=0.001)


def test_chunker_change_exact_identifier_ndcg10_comparison_offline() -> None:
    """Offline paired comparison of `run_chunker_before.json` (`3a13aba21^`) vs `run_main.json`
    confirms `exact_identifier` nDCG@10 rose (+0.1855, 95% CI [+0.0835, +0.2946], p=0.0028) and
    did not fall after #4967 (#5954)."""
    eval_set = load_eval_set(GOLD_SET_DIR / "evalset.json")
    study_62 = RetrievalEvalSet(
        name=f"{eval_set.name}-study-62",
        corpus_commit=eval_set.corpus_commit,
        queries=tuple(q for q in eval_set.queries if q.kind != "code_behaviour"),
    )
    run_before = load_run_file(GOLD_SET_DIR / "run_chunker_before.json")
    run_after = load_run_file(GOLD_SET_DIR / "run_main.json")

    rep_before = score_retrieval_run(study_62, run_before)
    rep_after = score_retrieval_run(study_62, run_after)
    comp = compare_retrieval_runs(study_62, run_before, run_after)

    exact_before = rep_before.groups["exact_identifier"].ndcg_at_10
    exact_after = rep_after.groups["exact_identifier"].ndcg_at_10
    exact_diff = comp.groups["exact_identifier"]["ndcg@10"]
    half_width = (exact_diff.ci95_high - exact_diff.ci95_low) / 2.0

    assert exact_before == pytest.approx(0.5953, abs=0.001)
    assert exact_after == pytest.approx(0.7807, abs=0.001)
    assert exact_diff.mean_diff == pytest.approx(0.1855, abs=0.001)
    # A fall is a negative mean delta whose 95% interval does not include 0;
    # a delta smaller than the interval half-width is not a result (#5954).
    assert abs(exact_diff.mean_diff) > half_width
    assert exact_diff.ci95_low > 0.0
    assert exact_diff.p_value < 0.01
