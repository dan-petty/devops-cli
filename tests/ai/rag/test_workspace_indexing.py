"""Indexing a workspace into Qdrant, and searching what was indexed, over the edge fakes."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.retriever import SemanticRetriever
from tests.support.fakes.process import ProcessAnswer, ProcessFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]


def _indexer(tmp_path: Path, qdrant: Any, embedder: Any) -> WorkspaceIndexer:
    return WorkspaceIndexer(
        qdrant=qdrant, embedder=embedder, collection="devops_rag", cache_dir=tmp_path / ".cache"
    )


def _indexed_files(qdrant: Any) -> set[str]:
    return {
        point["payload"]["file_path"] for points in qdrant.collections.values() for point in points
    }


def test_indexing_stores_files_skips_unchanged_ones_and_purges_deleted_ones(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text("def run_app():\n    print('app running')\n", encoding="utf-8")
    doc_file = tmp_path / "README.md"
    doc_file.write_text("# App Documentation\nHow to run app.\n", encoding="utf-8")
    indexer = _indexer(tmp_path, qdrant, embedder)

    first = indexer.index_workspace(tmp_path, visibility="public")
    second = indexer.index_workspace(tmp_path, visibility="public")
    doc_file.unlink()
    third = indexer.index_workspace(tmp_path, visibility="public")

    assert (first["indexed_files"], first["removed_files"]) == (2, 0)
    assert first["total_chunks"] >= 2
    assert (second["indexed_files"], second["skipped_files"], second["removed_files"]) == (0, 2, 0)
    assert (third["indexed_files"], third["skipped_files"], third["removed_files"]) == (0, 1, 1)
    assert [
        p
        for p in qdrant.collections[indexer.collection]
        if p.get("payload", {}).get("category") == "docs"
    ] == []


def test_a_search_finds_what_was_indexed(tmp_path: Path, qdrant: Any, embedder: Any) -> None:
    (tmp_path / "app.py").write_text("def run_app():\n    print('app running')\n", encoding="utf-8")
    _indexer(tmp_path, qdrant, embedder).index_workspace(tmp_path, visibility="public")

    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    results = retriever.search("how to run app", top_k=5)
    context = retriever.retrieve_context("how to run app")

    assert any("app" in r.chunk.content for r in results)
    assert (context.has_results, "<rag_context>" in context.formatted_text) == (True, True)


def test_indexing_the_workspace_and_reindexing_keep_existing_points(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "main.py").write_text("print('hello workspace')", encoding="utf-8")
    indexer = _indexer(tmp_path, qdrant, embedder)

    workspace_stats = indexer.index_workspace(
        workspace, project="my-workspace", visibility="public"
    )
    code_points = len(qdrant.collections[indexer.collection])
    workspace_again = indexer.index_workspace(
        workspace, project="my-workspace", visibility="public"
    )

    assert workspace_stats["indexed_files"] == 1
    assert len(qdrant.collections[indexer.collection]) == code_points
    assert workspace_again["removed_files"] == 0


def test_indexing_skips_ignored_lock_and_hidden_files(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """Only source and documents are indexed: not .gitignore matches, lockfiles or hidden files."""
    (tmp_path / ".gitignore").write_text("*.tmp\nbuild/\n", encoding="utf-8")
    kept = {"main.py": "print('hi')", "Dockerfile": "FROM alpine"}
    skipped = {
        "test.tmp": "temp",
        "uv.lock": "lock",
        "Cargo.lock": "lock",
        "poetry.lock": "lock",
        "package-lock.json": "lock",
        "pnpm-lock.yaml": "lock",
        "go.sum": "lock",
        ".hidden.py": "print('hidden')",
    }
    for name, text in {**kept, **skipped}.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "out.py").write_text("print('built')", encoding="utf-8")

    _indexer(tmp_path, qdrant, embedder).index_workspace(tmp_path, visibility="public")

    assert _indexed_files(qdrant) == set(kept)


def test_indexing_skips_vendored_files_and_keeps_generated_ones(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """A file that the work tree's `.gitattributes` mark vendored is the data of a third party,
    not text to search: the tiktoken vocabularies gave thousands of chunks and stopped a full
    index. A generated file, such as the command reference, is a document to search (#6717)."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / ".gitattributes").write_text(
        "*.tiktoken linguist-vendored\n"
        "reference.md linguist-generated\n"
        "kept.py linguist-vendored=false\n",
        encoding="utf-8",
    )
    for name in ("main.py", "vocab.tiktoken", "kept.py"):
        (tmp_path / name).write_text(f"print('{name}')\n", encoding="utf-8")
    (tmp_path / "reference.md").write_text(
        "# devops ai rag index\n\nIndex the workspace.\n", encoding="utf-8"
    )

    _indexer(tmp_path, qdrant, embedder).index_workspace(tmp_path, visibility="public")

    assert _indexed_files(qdrant) == {"main.py", "kept.py", "reference.md"}


def _answer_work_tree(process_fake: ProcessFake, root: Path, attributes: str) -> None:
    """Answer the git reads of a walk of `root`: a work tree, and the `check-attr` output."""
    process_fake.answer(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        ProcessAnswer(stdout=f"{root}\n"),
    )
    process_fake.answer(["git", "-C", str(root), "check-attr"], ProcessAnswer(stdout=attributes))


def test_one_git_call_reads_the_attributes_of_all_files(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    root = tmp_path.resolve()
    for name in ("a.py", "b.py", "c.py"):
        (root / name).write_text(f"print('{name}')\n", encoding="utf-8")
    _answer_work_tree(
        process_fake,
        root,
        "a.py\0linguist-vendored\0unspecified\0"
        "b.py\0linguist-vendored\0set\0"
        "c.py\0linguist-vendored\0false\0",
    )

    files = WorkspaceIndexer.collect_files(root)

    attribute_reads = [call for call in process_fake.calls if "check-attr" in call.argv]
    assert [(call.argv[3:], call.stdin) for call in attribute_reads] == [
        (
            ("check-attr", "-z", "--stdin", "linguist-vendored"),
            "a.py\0b.py\0c.py\0",
        )
    ]
    assert [path.name for path in files] == ["a.py", "c.py"]


def test_a_directory_with_no_repository_starts_no_attribute_read(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    root = tmp_path.resolve()
    (root / "main.py").write_text("print('hi')\n", encoding="utf-8")
    process_fake.answer(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        ProcessAnswer(returncode=128, stderr="fatal: not a git repository\n"),
    )

    files = WorkspaceIndexer.collect_files(root)

    assert [call.argv for call in process_fake.calls if "check-attr" in call.argv] == []
    assert [path.name for path in files] == ["main.py"]


def test_collect_files_finds_nothing_under_a_missing_directory(tmp_path: Path) -> None:
    assert WorkspaceIndexer.collect_files(tmp_path / "nonexistent") == []


def test_a_run_writes_code_and_documents_into_the_one_collection(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    (tmp_path / "app.py").write_text("def run_app():\n    return 1\n", encoding="utf-8")
    (tmp_path / "guide.md").write_text("# Guide\n\nRun the app.\n", encoding="utf-8")
    indexer = _indexer(tmp_path, qdrant, embedder)

    indexer.index_workspace(tmp_path, visibility="public")

    stored = {
        (p["payload"]["file_path"], p["payload"]["category"])
        for p in qdrant.collections["devops_rag"]
    }
    assert (set(qdrant.collections), stored) == (
        {"devops_rag"},
        {("app.py", "code"), ("guide.md", "docs")},
    )


def test_a_run_reports_one_name_for_each_count(tmp_path: Path, qdrant: Any, embedder: Any) -> None:
    (tmp_path / "app.py").write_text("def run_app():\n    return 1\n", encoding="utf-8")
    indexer = _indexer(tmp_path, qdrant, embedder)

    first = indexer.index_workspace(tmp_path, visibility="public")
    second = indexer.index_workspace(tmp_path, visibility="public")

    expected = {"indexed_files", "total_chunks", "removed_files", "skipped_files", "files_left"}
    assert (set(first), set(second)) == (expected, expected)


def test_an_indexer_needs_the_name_of_its_collection(qdrant: Any, embedder: Any) -> None:
    with pytest.raises(TypeError, match="collection"):
        WorkspaceIndexer(qdrant=qdrant, embedder=embedder)  # type: ignore[call-arg]


def test_a_point_records_its_project_the_model_and_the_index_time(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    (tmp_path / "sample.md").write_text("# Sample\nDevops instructions.\n", encoding="utf-8")

    stats = _indexer(tmp_path, qdrant, embedder).index_workspace(
        tmp_path, project="owner/sample-repo", force=True, visibility="public"
    )

    payload = qdrant.collections["devops_rag"][0]["payload"]
    assert stats["total_chunks"] > 0
    assert (
        payload["project_name"],
        payload["embedding_model"],
        "kb_digest" in payload,
        bool(payload["indexed_at"]),
    ) == ("owner/sample-repo", embedder.model, False, True)
