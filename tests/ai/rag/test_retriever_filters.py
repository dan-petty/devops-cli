"""The semantic retriever's access rule, faceted filters, de-duplication and size budget."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.models import CodeChunk, SearchResult
from devops_cli.ai.rag.qdrant import QdrantClientError, QdrantCollectionNotFoundError
from devops_cli.ai.rag.retriever import SemanticRetriever, _project_search_results
from devops_cli.config.constants import (
    CONST_RAG_MAX_TOP_K,
    CONST_RAG_RESULT_PAYLOAD_FIELDS,
    CONST_RAG_RRF_TIE_MARGIN,
)
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.qdrant import seed_scored_chunk

pytestmark = pytest.mark.usefixtures("keyring_store")


def _retriever(qdrant: Any, embedder: Any) -> SemanticRetriever:
    return SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")


def test_retriever_faceted_filtering(qdrant: Any, embedder: Any) -> None:
    query_vector = embedder.embed_query("start database")
    seed_scored_chunk(
        qdrant,
        query_vector,
        0.88,
        "func StartDB() {}",
        file_path="backend/main.go",
        language="go",
        doc_type="code",
        category="code",
        project_name="backend-service",
        symbol_names=["StartDB"],
    )
    seed_scored_chunk(
        qdrant,
        query_vector,
        0.95,
        "def start_db(): pass",
        file_path="tools/db.py",
        language="python",
        category="code",
        project_name="tools",
    )

    context = _retriever(qdrant, embedder).retrieve_context(
        "start database",
        project="backend-service",
        language="go",
        category="code",
    )

    assert [(r.chunk.file_path, r.chunk.project_name) for r in context.results] == [
        ("backend/main.go", "backend-service")
    ]
    assert 'project="backend-service"' in context.formatted_text
    assert 'language="go"' in context.formatted_text
    searches = [call for call in qdrant.calls if call[0] == "search_points"]
    assert [call[2]["filter_payload"] for call in searches] == [
        {
            "any_of": [{"visibility": "public"}],
            "category": "code",
            "language": "go",
            "project_name": "backend-service",
            "must_not": {"default_excluded": True},
        }
    ]


def _result(
    chunk_id: str, file_path: str, start: int, end: int, content: str, score: float
) -> SearchResult:
    chunk = CodeChunk(
        id=chunk_id,
        file_path=file_path,
        start_line=start,
        end_line=end,
        content=content,
        language="python",
    )
    return SearchResult(chunk=chunk, score=score)


def test_a_chunk_that_overlaps_a_better_one_of_the_same_file_is_dropped(
    qdrant: Any, embedder: Any
) -> None:
    results = [
        _result("p1", "src/app.py", 1, 30, "def main():\n    pass\n" * 10, 0.90),
        # p2 lies inside p1.
        _result("p2", "src/app.py", 5, 25, "def main():\n    pass\n" * 8, 0.85),
        _result("p3", "src/utils.py", 1, 10, "def util(): return 42", 0.80),
    ]

    kept = _retriever(qdrant, embedder).filter_and_validate_results(results, max_chars=10000)

    assert [r.chunk.id for r in kept] == ["p1", "p3"]


def test_the_character_budget_stops_the_context(qdrant: Any, embedder: Any) -> None:
    results = [
        _result("p1", "src/app.py", 1, 30, "def main():\n    pass\n" * 10, 0.90),
        _result("p3", "src/utils.py", 1, 10, "def util(): return 42", 0.80),
    ]

    kept = _retriever(qdrant, embedder).filter_and_validate_results(results, max_chars=50)

    assert [r.chunk.id for r in kept] == ["p1"]


def test_visibility_keyword_index_declared() -> None:
    from devops_cli.config.constants import CONST_RAG_PAYLOAD_INDEXES

    names = {idx["field_name"] for idx in CONST_RAG_PAYLOAD_INDEXES}
    assert "visibility" in names
    vis_spec = next(idx for idx in CONST_RAG_PAYLOAD_INDEXES if idx["field_name"] == "visibility")
    assert vis_spec["field_schema"] == "keyword"


def test_retriever_allows_default_excluded_when_requested(qdrant: Any, embedder: Any) -> None:
    query_vector = embedder.embed_query("change notes")
    seed_scored_chunk(
        qdrant,
        query_vector,
        0.95,
        "openspec change draft",
        point_id="p-excluded",
        file_path="openspec/changes/x/proposal.md",
        default_excluded=True,
    )
    seed_scored_chunk(
        qdrant,
        query_vector,
        0.85,
        "canonical guide",
        point_id="p-included",
        file_path="docs/guide.md",
        default_excluded=False,
    )

    retriever = _retriever(qdrant, embedder)
    default_ids = [r.chunk.id for r in retriever.retrieve_context("change notes").results]
    all_ids = [
        r.chunk.id
        for r in retriever.retrieve_context("change notes", include_excluded=True).results
    ]

    assert default_ids == ["p-included"]
    assert set(all_ids) == {"p-included", "p-excluded"}


def _seed_repositories(qdrant: Any, embedder: Any) -> None:
    """Public and private points of two repositories, a point with no visibility and an `internal`
    one. Each project holds a point that a dense search finds and a point that only BM25 finds
    (its vector is at right angles to the query, and its text holds the query term)."""
    vector = embedder.embed_query("retry_policy")
    rows = [
        ("pub-a", "org/a", "public"),
        ("priv-a", "org/a", "private"),
        ("pub-b", "org/b", "public"),
        ("priv-b", "org/b", "private"),
        ("internal-b", "org/b", "internal"),
        ("novis-b", "org/b", None),
    ]
    for name, project, visibility in rows:
        seed_scored_chunk(
            qdrant,
            vector,
            0.9,
            f"def {name}(): pass",
            point_id=f"dense-{name}",
            file_path=f"src/{name}.py",
            project_name=project,
            visibility=visibility,
        )
        seed_scored_chunk(
            qdrant,
            vector,
            0.0,
            f"retry_policy of {name}",
            point_id=f"bm25-{name}",
            file_path=f"lexical/{name}.py",
            project_name=project,
            visibility=visibility,
        )


def _ids(retriever: SemanticRetriever, *, repo: str | None = None, **kwargs: Any) -> set[str]:
    """The point ids that a search finds in the run of `repo`, or in no run."""
    with repo_scope(repo):
        results = retriever.search("retry_policy", top_k=50, **kwargs)
    return {result.chunk.id for result in results}


def _point_ids(*names: str) -> set[str]:
    return {f"{kind}-{name}" for name in names for kind in ("dense", "bm25")}


def test_a_search_with_no_task_repository_sees_public_points_only(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    assert _ids(_retriever(qdrant, embedder)) == _point_ids("pub-a", "pub-b")


def test_a_search_sees_the_private_points_of_the_task_repository_and_no_other_private_point(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), repo="org/a")

    assert seen == _point_ids("pub-a", "priv-a", "pub-b")


def test_a_search_never_sees_a_private_point_of_another_project_by_dense_or_by_bm25(
    qdrant: Any, embedder: Any
) -> None:
    """The point that only BM25 finds is hidden as the point that only the dense search finds."""
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), repo="org/a")

    assert seen.isdisjoint(_point_ids("priv-b"))


def test_a_point_with_no_visibility_or_an_internal_one_is_hidden_from_another_project(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), repo="org/a")

    assert seen.isdisjoint(_point_ids("internal-b", "novis-b"))


def test_the_task_repository_sees_its_own_point_that_holds_no_visibility(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), repo="org/b")

    assert seen == _point_ids("pub-a", "pub-b", "priv-b", "internal-b", "novis-b")


def test_a_narrowing_project_that_is_private_and_not_the_task_repository_gives_nothing(
    qdrant: Any, embedder: Any
) -> None:
    """`project` joins the access rule by AND: a caller or a model that names a private project
    reads none of it."""
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), project="org/b", repo="org/a")

    assert seen == _point_ids("pub-b")


def test_a_narrowing_project_with_no_task_repository_gives_its_public_points_only(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    assert _ids(_retriever(qdrant, embedder), project="org/b") == _point_ids("pub-b")


def test_a_narrowing_project_that_is_the_task_repository_gives_all_its_points(
    qdrant: Any, embedder: Any
) -> None:
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), project="org/a", repo="org/a")

    assert seen == _point_ids("pub-a", "priv-a")


def test_the_task_repository_of_the_run_is_read_at_each_search(qdrant: Any, embedder: Any) -> None:
    """One retriever serves two runs: the scope belongs to the call, not to the retriever."""
    _seed_repositories(qdrant, embedder)
    retriever = _retriever(qdrant, embedder)

    in_a = _ids(retriever, repo="org/a")
    in_b = _ids(retriever, repo="org/b")

    assert (in_a, in_b, _ids(retriever)) == (
        _point_ids("pub-a", "priv-a", "pub-b"),
        _point_ids("pub-a", "pub-b", "priv-b", "internal-b", "novis-b"),
        _point_ids("pub-a", "pub-b"),
    )


def test_a_dense_only_search_applies_the_same_access_rule(qdrant: Any, embedder: Any) -> None:
    _seed_repositories(qdrant, embedder)

    seen = _ids(_retriever(qdrant, embedder), repo="org/a", hybrid=False)

    assert seen == _point_ids("pub-a", "priv-a", "pub-b")


def test_doc_classes_keep_the_points_of_those_classes_in_the_search(
    qdrant: Any, embedder: Any
) -> None:
    vector = embedder.embed_query("guide")
    for name, doc_class in (("hand", "hand-written"), ("gen", "generated"), ("tool", "tool-owned")):
        seed_scored_chunk(
            qdrant,
            vector,
            0.9,
            f"a guide {name}",
            point_id=name,
            file_path=f"docs/{name}.md",
            doc_class=doc_class,
        )

    kept = _retriever(qdrant, embedder).search(
        "guide", top_k=10, doc_classes=("hand-written", "generated")
    )

    assert {result.chunk.id for result in kept} == {"hand", "gen"}


def test_a_search_asks_for_hybrid_tie_margin_and_dense_k_points_with_payload_fields(
    qdrant: Any, embedder: Any
) -> None:
    qdrant.ensure_collection("devops_rag", 4)

    _retriever(qdrant, embedder).search("retry_policy", top_k=3)
    _retriever(qdrant, embedder).search("retry_policy", top_k=3, hybrid=False)

    searches = [call[2] for call in qdrant.calls if call[0] == "search_points"]
    assert [
        (call["limit"], call["score_threshold"], call["with_payload"], bool(call["query_text"]))
        for call in searches
    ] == [(3 + CONST_RAG_RRF_TIE_MARGIN, None, CONST_RAG_RESULT_PAYLOAD_FIELDS, True)] + [
        (3, None, CONST_RAG_RESULT_PAYLOAD_FIELDS, False)
    ]


def test_the_file_filter_keeps_the_points_of_that_file_only(qdrant: Any, embedder: Any) -> None:
    vector = embedder.embed_query("retry_policy")
    for name in ("a", "b"):
        seed_scored_chunk(
            qdrant,
            vector,
            0.9,
            f"def {name}(): pass",
            point_id=f"p-{name}",
            file_path=f"src/{name}.py",
            project_name="org/a",
            visibility="public",
        )

    found = _retriever(qdrant, embedder).search("retry_policy", top_k=10, file_filter="src/a.py")

    assert {result.chunk.id for result in found} == {"p-a"}


def test_a_hybrid_search_keeps_a_point_with_a_dense_score_below_zero(
    qdrant: Any, embedder: Any
) -> None:
    """The dense prefetch of Qdrant has no score threshold, so a point at an obtuse angle to the
    query ranks last and stays in the result."""
    vector = embedder.embed_query("retry_policy")
    seed_scored_chunk(
        qdrant, vector, -0.4, "def opposite(): pass", point_id="p-opposite", file_path="src/o.py"
    )

    found = _retriever(qdrant, embedder).search("retry_policy", top_k=5)

    assert [result.chunk.id for result in found] == ["p-opposite"]


def test_a_search_asks_for_no_more_than_the_cap_and_for_at_least_one_point(
    qdrant: Any, embedder: Any
) -> None:
    """A caller that sets `top_k` can be a model, so a huge value gives the cap and a value of
    zero or less gives one point."""
    qdrant.ensure_collection("devops_rag", 4)

    _retriever(qdrant, embedder).search("retry_policy", top_k=10**6)
    _retriever(qdrant, embedder).search("retry_policy", top_k=0)

    limits = [call[2]["limit"] for call in qdrant.calls if call[0] == "search_points"]
    assert limits == [CONST_RAG_MAX_TOP_K + CONST_RAG_RRF_TIE_MARGIN, 1 + CONST_RAG_RRF_TIE_MARGIN]


def test_a_search_with_no_top_k_asks_for_the_count_of_the_setting(
    qdrant: Any, embedder: Any, config: Callable[..., Path]
) -> None:
    config(ai={"rag": {"top_k": 7}})
    qdrant.ensure_collection("devops_rag", 4)

    _retriever(qdrant, embedder).search("retry_policy")

    limits = [call[2]["limit"] for call in qdrant.calls if call[0] == "search_points"]
    assert limits == [7 + CONST_RAG_RRF_TIE_MARGIN]


def test_the_requested_payload_fields_are_the_keys_that_the_projection_reads() -> None:
    """A key that the projection reads and the request leaves out would read as its default, and a
    key that the request names and nothing reads would travel for nothing."""
    read: set[str] = set()

    class _Recording(dict[str, Any]):
        def get(self, key: str, default: Any = None) -> Any:
            read.add(key)
            return super().get(key, default)

    _project_search_results([{"id": "p1", "score": 0.5, "payload": _Recording()}])

    assert read == set(CONST_RAG_RESULT_PAYLOAD_FIELDS)


def test_a_search_of_a_collection_that_does_not_exist_raises_and_an_empty_one_gives_no_hit(
    qdrant: Any, embedder: Any
) -> None:
    retriever = _retriever(qdrant, embedder)

    with pytest.raises(QdrantCollectionNotFoundError, match="devops ai rag index"):
        retriever.search("retry_policy")

    qdrant.ensure_collection("devops_rag", 4)
    assert retriever.search("retry_policy") == []


def test_a_search_that_qdrant_fails_raises_and_never_reads_as_no_hit(
    qdrant: Any, embedder: Any
) -> None:
    qdrant.ensure_collection("devops_rag", 4)
    qdrant.fail_operation("search_points")

    with pytest.raises(QdrantClientError, match="Simulated search_points failure"):
        _retriever(qdrant, embedder).retrieve_context("retry_policy")
