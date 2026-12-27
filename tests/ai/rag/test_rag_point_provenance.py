"""Tests for RAG point provenance, default search exclusions, skill indexing, and single-source KB (#4921)."""

from __future__ import annotations

import json
import subprocess
import textwrap
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from devops_cli.ai import kb as kb_mod
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.ingest import ingest_repository
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.docs.inventory import decision_section, document_class
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]


def _all_points(qdrant: FakeQdrantClient) -> list[dict[str, Any]]:
    return [point for points in qdrant.collections.values() for point in points]


def _make_bare_remote(bare_dir: Path, files: dict[str, str], branch: str = "main") -> Path:
    bare_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "--bare", f"--initial-branch={branch}"],
        cwd=bare_dir,
        check=True,
        capture_output=True,
    )
    work_dir = bare_dir.parent / f"work_{bare_dir.name}"
    work_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", f"--initial-branch={branch}"],
        cwd=work_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=work_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=work_dir, check=True)
    for path_str, content in files.items():
        p = work_dir / path_str
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=work_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "commit 1"], cwd=work_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "remote", "add", "origin", f"file://{bare_dir}"],
        cwd=work_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "push", "-u", "origin", branch],
        cwd=work_dir,
        check=True,
        capture_output=True,
    )
    return bare_dir


def _fake_gh_runner(cmd: list[str], **kwargs: Any) -> SimpleNamespace:
    del kwargs
    repo = (cmd[2] if len(cmd) > 2 else "").removeprefix("repos/")
    return SimpleNamespace(
        returncode=0,
        stdout=json.dumps({"visibility": "public", "name": repo.split("/")[-1]}),
        stderr="",
    )


def test_fixture_ingest_writes_provenance_and_superseded_adr_and_skills(
    tmp_path: Path, qdrant: FakeQdrantClient, embedder: Any
) -> None:
    """Indexed points carry commit, doc_class, generated_from, adr_status, and include .agents/skills SKILL.md."""
    bare = _make_bare_remote(
        tmp_path / "repo.git",
        {
            "src/app.py": "def run():\n    return 1\n",
            "docs/CLI_REFERENCE.md": "# CLI Reference\nCommands list.\n",
            "docs/guide.md": "# Guide\nHand-written guide.\n",
            "docs/adr/0001-legacy.md": textwrap.dedent(
                """\
                ---
                status: superseded
                date: 2026-10-01
                decision-makers:
                  - owner
                ---

                # Legacy choice
                Superseded decision.
                """
            ),
            ".agents/skills/example/SKILL.md": "# Example skill\nUse this workflow.\n",
            ".hidden/secret.md": "# Hidden\nShould not be indexed.\n",
        },
    )
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    result = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=_fake_gh_runner,
        indexer=indexer,
    )
    assert result.success is True
    assert result.head

    by_path = {point["payload"]["file_path"]: point["payload"] for point in _all_points(qdrant)}

    assert "src/app.py" in by_path
    assert by_path["src/app.py"]["commit"] == result.head
    assert by_path["src/app.py"]["doc_class"] == document_class("src/app.py")

    assert "docs/CLI_REFERENCE.md" in by_path
    assert by_path["docs/CLI_REFERENCE.md"]["commit"] == result.head
    assert by_path["docs/CLI_REFERENCE.md"]["doc_class"] == "generated"
    assert by_path["docs/CLI_REFERENCE.md"]["generated_from"] == "src/devops_cli/main.py"

    assert "docs/adr/0001-legacy.md" in by_path
    assert by_path["docs/adr/0001-legacy.md"]["doc_class"] == "record"
    assert by_path["docs/adr/0001-legacy.md"]["adr_status"] == "superseded"

    assert ".agents/skills/example/SKILL.md" in by_path
    assert ".hidden/secret.md" not in by_path


def test_default_search_excludes_changes_archive_and_fixtures(
    tmp_path: Path, qdrant: FakeQdrantClient, embedder: Any
) -> None:
    """Default RAG search excludes openspec/changes, docs/agent/archive, and tests/fixtures."""
    for rel, text in {
        "openspec/changes/example.md": "# Proposal\nChange details about deployment workflow.\n",
        "docs/agent/archive/old.md": "# Archive\nOld notes about deployment workflow.\n",
        "tests/fixtures/example.py": "def deployment_workflow_fixture(): pass\n",
        "docs/guide.md": "# Guide\nCanonical documentation for deployment workflow.\n",
    }.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=tmp_path / ".cache",
    )
    indexer.index_workspace(tmp_path, commit="deadbeef1234", visibility="public", force=True)

    retriever = SemanticRetriever(
        qdrant=cast(Any, qdrant), embedder=embedder, collection="devops_rag"
    )
    results = retriever.search("deployment workflow", top_k=10, hybrid=False)
    returned_paths = {r.chunk.file_path for r in results}

    assert returned_paths == {"docs/guide.md"}


_DESIGN = """\
# Design: example

## Context
The pass skips a repository.

## Decisions
Two decisions.

### 1. One
Use the payload.

## Rejected Alternatives
- A forced index.

## Risks
None.
"""


def test_the_decision_sections_of_an_archived_design_have_their_own_class(
    tmp_path: Path, qdrant: FakeQdrantClient, embedder: Any
) -> None:
    """The decisions and the rejected alternatives of an archived change are class `decision`, with
    their subsections (#9698). The other sections and the active changes stay `record`, and each
    point stays outside a default search."""
    archived = "openspec/changes/archive/2026-01-01-1-example"
    active = "openspec/changes/2-example"
    for rel in (
        f"{archived}/design.md",
        f"{archived}/proposal.md",
        f"{archived}/specs/design.md",
        f"{active}/design.md",
        "docs/agent/archive/design.md",
    ):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_DESIGN, encoding="utf-8")
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=tmp_path / ".cache",
    )

    indexer.index_workspace(tmp_path, commit="deadbeef1234", visibility="public")

    payloads = [point["payload"] for point in _all_points(qdrant)]
    classes: dict[str, dict[str, str]] = {}
    for payload in payloads:
        sections = classes.setdefault(payload["file_path"], {})
        sections[payload["section_path"][-1]] = payload["doc_class"]
    decided = {
        "Design: example": "record",
        "Context": "record",
        "Decisions": "decision",
        "1. One": "decision",
        "Rejected Alternatives": "decision",
        "Risks": "record",
    }
    assert classes[f"{archived}/design.md"] == classes[f"{archived}/proposal.md"] == decided
    for other in (f"{archived}/specs/design.md", f"{active}/design.md"):
        assert set(classes[other].values()) == {"record"}
    assert set(classes["docs/agent/archive/design.md"].values()) == {"record"}
    assert {payload["default_excluded"] for payload in payloads} == {True}


@pytest.mark.parametrize(
    ("section_path", "expected"),
    [
        (["Title", "decisions", "1. One", "Why"], ["decisions", "1. One", "Why"]),
        (["REJECTED ALTERNATIVES"], ["REJECTED ALTERNATIVES"]),
        (["Title", "Approach", "Rejected alternatives"], []),
        (["Title", "Decisions of the review"], []),
        ([], []),
    ],
)
def test_a_decision_section_starts_at_its_level_two_heading(
    section_path: list[str], expected: list[str]
) -> None:
    """A design with no title starts with the level-2 heading. A deeper heading of the same text is
    a part of another section."""
    path = "openspec/changes/archive/2026-01-01-1-example/design.md"

    assert decision_section(path, section_path) == expected


def test_retriever_formats_provenance_fields_in_context(
    qdrant: FakeQdrantClient, embedder: Any
) -> None:
    """retrieve_context prints commit, doc_class, generated_from, and adr_status on a hit."""
    query_vec = embedder.embed_query("adr generated status")
    qdrant.ensure_collection("devops_rag", len(query_vec))
    qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": "p-prov",
                "vector": query_vec,
                "payload": {
                    "file_path": "docs/CLI_REFERENCE.md",
                    "start_line": 1,
                    "end_line": 5,
                    "content": "# CLI Reference\nGenerated docs.",
                    "language": "markdown",
                    "doc_type": "doc",
                    "category": "docs",
                    "project_name": "owner/repo",
                    "visibility": "public",
                    "commit": "abc123def456",
                    "doc_class": "generated",
                    "generated_from": "src/devops_cli/main.py",
                    "adr_status": "superseded",
                    "default_excluded": False,
                    "embedding_model": embedder.model,
                },
            }
        ],
    )

    retriever = SemanticRetriever(
        qdrant=cast(Any, qdrant), embedder=embedder, collection="devops_rag"
    )
    ctx = retriever.retrieve_context("adr generated status")

    assert ctx.has_results is True
    for value in ("abc123def456", "generated", "src/devops_cli/main.py", "superseded"):
        assert value in ctx.formatted_text


def test_knowledge_base_indexed_only_from_tree_copy(
    tmp_path: Path, qdrant: FakeQdrantClient, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """KB documents are indexed only under the tree-copy project, never duplicated in devops-cli-kb."""
    bundled_kb = tmp_path / "bundled_kb"
    bundled_kb.mkdir()
    (bundled_kb / "topic.md").write_text("# Topic\nKnowledge article content.\n", encoding="utf-8")
    monkeypatch.setattr(kb_mod, "_KB_DIR", bundled_kb)

    tree_dir = tmp_path / "tree_repo"
    kb_in_tree = tree_dir / "src" / "devops_cli" / "ai" / "knowledge_base" / "topic.md"
    kb_in_tree.parent.mkdir(parents=True)
    kb_in_tree.write_text("# Topic\nKnowledge article content.\n", encoding="utf-8")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=tmp_path / ".cache",
    )
    indexer.index_workspace(tree_dir, project="owner/tree-repo", visibility="public", force=True)

    docs_points = qdrant.collections.get("devops_rag", [])
    projects = {p["payload"]["project_name"] for p in docs_points}
    assert projects == {"owner/tree-repo"}
    assert "devops-cli-kb" not in projects
    assert len(docs_points) == 1
