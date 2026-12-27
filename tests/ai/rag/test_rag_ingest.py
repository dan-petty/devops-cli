"""Tests for managed repository RAG ingestion (#1389)."""

from __future__ import annotations

import copy
import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4

import pytest

from devops_cli.ai.rag import ingest as ingest_mod
from devops_cli.ai.rag import labels
from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import EmbeddingsEngine, EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.ingest import (
    IngestResult,
    cleanup_removed_repos,
    ingest_repository,
    read_repo_visibility,
    resolve_repo_paths,
    run_ingest_pass,
    update_points_visibility,
)
from devops_cli.ai.rag.qdrant import QdrantClient, QdrantClientError
from devops_cli.config.constants import (
    CONST_EXIT_FAILURE,
    CONST_EXIT_TEMPFAIL,
    CONST_RAG_FACET_LIMIT,
    CONST_RAG_LABEL_PAYLOAD_FIELDS,
)
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.docs.inventory import SECTION_CLASS_VERSION
from devops_cli.exceptions import ConfigurationError, GitOperationError
from devops_cli.exceptions.ai import RagIngestError
from devops_cli.exceptions.git import GitHubRateLimitError, GitHubUnreadError
from tests.support.fakes.qdrant import FakeQdrantClient, serving_qdrant

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]


class FixedVectorEngine(EmbeddingsEngine):
    """An engine whose model answers every text with the same unit vector."""

    def __init__(self, *, fail_after: int | None = None, batch_size: int = 32) -> None:
        super().__init__(AIConfig(provider="custom", ollama_urls=[]), valkey_client=None)
        self.batch_size = batch_size
        self.model = "test-model"
        self.fail_after = fail_after
        self.call_count = 0

    @property
    def dimension(self) -> int:
        return 4

    def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
        self.call_count += len(prefixed_miss)
        if self.fail_after is not None and self.call_count > self.fail_after:
            raise RuntimeError("Embedder error halfway")
        return [[1.0, 0.0, 0.0, 0.0] for _ in prefixed_miss]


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


class _ProcResult:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _make_fake_gh_runner(visibility_map: dict[str, str]) -> Any:
    def _runner(cmd: list[str], **kwargs: Any) -> Any:
        # Support both batched GraphQL ("gh api graphql ...") and REST ("gh api repos/owner/name")
        if len(cmd) > 2 and cmd[2] == "graphql":
            vars_map: dict[str, str] = {}
            for i, tok in enumerate(cmd):
                if tok == "-f" and i + 1 < len(cmd) and "=" in cmd[i + 1]:
                    k, v = cmd[i + 1].split("=", 1)
                    vars_map[k] = v
            owner = vars_map.get("owner", "")
            data: dict[str, Any] = {}
            for k, name in vars_map.items():
                if k.startswith("n") and k[1:].isdigit():
                    alias = f"r{k[1:]}"
                    vis = visibility_map.get(f"{owner}/{name}", "public")
                    data[alias] = {"isPrivate": vis != "public"}
            return _ProcResult(returncode=0, stdout=json.dumps({"data": data}), stderr="")
        api_path = cmd[2] if len(cmd) > 2 else ""
        repo = api_path.replace("repos/", "")
        vis = visibility_map.get(repo, "public")
        stdout = json.dumps({"visibility": vis, "name": repo.split("/")[-1]})
        return _ProcResult(returncode=0, stdout=stdout, stderr="")

    return _runner


def _run_collection() -> str:
    return f"devops_rag_test_{uuid4().hex[:12]}"


def _indexed_repository_counts(
    qdrant: FakeQdrantClient, collection: str, repos: list[str]
) -> dict[str, int]:
    return {repo: qdrant.count_points(collection, {"project_name": repo}) for repo in repos}


def _assert_repositories_indexed(repos: list[str], counts: dict[str, int]) -> None:
    """Raise unless every repository of `repos` holds at least one indexed point."""
    missing = [repo for repo in repos if counts.get(repo, 0) < 1]
    if missing:
        raise AssertionError("RAG index has no point for: " + ", ".join(missing))


def _make_three_remotes(tmp_path: Path) -> dict[str, str]:
    """Build one bare git remote per fixture repository, as `owner/<name>`."""
    remote_urls: dict[str, str] = {}
    for name in ("alpha", "beta", "gamma"):
        bare = _make_bare_remote(tmp_path / f"{name}.git", {"module.py": "def f(): pass\n"})
        remote_urls[f"owner/{name}"] = f"file://{bare}"
    return remote_urls


def _run_coverage_pass(
    data_dir: Path,
    collection: str,
    repos: list[str],
    remote_urls: dict[str, str],
    qdrant: FakeQdrantClient,
) -> dict[str, int]:
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, qdrant),
        embedder=FixedVectorEngine(),
        collection=collection,
        cache_dir=data_dir,
    )
    settings = Settings(
        service={"repos": repos},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": data_dir},
    )
    run_ingest_pass(
        settings=settings,
        data_dir=data_dir,
        remote_urls=remote_urls,
        gh_runner=_make_fake_gh_runner({repo: "public" for repo in repos}),
        indexer=indexer,
    )
    return _indexed_repository_counts(qdrant, collection, repos)


def test_first_run_indexes_and_records_head(tmp_path: Path) -> None:
    bare = _make_bare_remote(tmp_path / "remote.git", {"file1.py": "def f(): pass\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    res = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert res.success is True

    state_file = rag_dir / "repos" / "owner" / "repo" / "state.json"
    assert not state_file.exists()
    stored = indexer.read_project_state("owner/repo")
    assert stored == {
        "head": res.head,
        "branch": "main",
        "chunker_version": SemanticChunker.version,
        "doc_class_version": SECTION_CLASS_VERSION,
    }

    # Second run at same head makes no embedding calls
    embed_calls_before = embedder.call_count
    res2 = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert res2.success is True
    assert res2.skipped is True
    assert embedder.call_count == embed_calls_before


def test_removed_repository_cleanup_leaves_workstation_projects(tmp_path: Path) -> None:
    rag_dir = tmp_path / "rag"
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    # Seed points in Qdrant for removed repo, kept repo, and a workstation project (no state.json)
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    pts = [
        {
            "id": "p1",
            "vector": [1.0, 0.0, 0.0, 0.0],
            "payload": {
                "project_name": "owner/removed-repo",
                "embedding_model": embedder.model,
            },
        },
        {
            "id": "p2",
            "vector": [1.0, 0.0, 0.0, 0.0],
            "payload": {
                "project_name": "owner/kept-repo",
                "embedding_model": embedder.model,
            },
        },
        {
            "id": "p3",
            "vector": [1.0, 0.0, 0.0, 0.0],
            "payload": {
                "project_name": "workstation-app",
                "embedding_model": embedder.model,
            },
        },
    ]
    fake_qdrant.upsert_points("devops_rag", pts)

    settings = Settings(
        service={"repos": ["owner/kept-repo"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )

    bare = _make_bare_remote(tmp_path / "kept.git", {"a.py": "x=1\n"})
    gh_runner = _make_fake_gh_runner({"owner/kept-repo": "public"})

    run_ingest_pass(
        settings=settings,
        data_dir=rag_dir,
        remote_urls={"owner/kept-repo": f"file://{bare}"},
        gh_runner=gh_runner,
        indexer=indexer,
    )

    # owner/removed-repo points were purged
    assert fake_qdrant.count_points("devops_rag", {"project_name": "owner/removed-repo"}) == 0
    # workstation project remains
    assert fake_qdrant.count_points("devops_rag", {"project_name": "workstation-app"}) == 1
    # kept-repo remains
    assert fake_qdrant.count_points("devops_rag", {"project_name": "owner/kept-repo"}) >= 1
    # state file for removed repo is deleted
    assert not (rag_dir / "repos" / "owner" / "removed-repo" / "state.json").exists()


def test_empty_service_repos_fails_before_requests_and_cleanup(tmp_path: Path) -> None:
    rag_dir = tmp_path / "rag"
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    # State file exists
    state_dir = rag_dir / "repos" / "owner" / "old-repo"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "state.json"
    state_file.write_text(json.dumps({"head": "123", "branch": "main", "visibility": "public"}))

    settings = Settings(
        service={"repos": []},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )

    with pytest.raises(ConfigurationError) as exc_info:
        run_ingest_pass(settings=settings, data_dir=rag_dir, indexer=indexer)

    assert "service.repos" in str(exc_info.value)
    # State file was NOT cleaned up
    assert state_file.exists()


def test_repo_option_outside_service_repos_fails_before_request(tmp_path: Path) -> None:
    settings = Settings(
        service={"repos": ["owner/configured-repo"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": tmp_path / "rag"},
    )
    with pytest.raises(ConfigurationError) as exc_info:
        run_ingest_pass(
            repo_filter=["owner/not-configured"],
            settings=settings,
            data_dir=tmp_path / "rag",
        )
    assert "owner/not-configured" in str(exc_info.value)


def test_unset_qdrant_url_fails_before_clone(tmp_path: Path) -> None:
    settings = Settings(
        service={"repos": ["owner/configured-repo"]},
        qdrant={"url": None},
        data={"rag_dir": tmp_path / "rag"},
    )
    with pytest.raises(ConfigurationError) as exc_info:
        run_ingest_pass(
            settings=settings,
            data_dir=tmp_path / "rag",
        )
    assert "qdrant.url" in str(exc_info.value)


def test_visibility_change_rewrites_payload_and_updates_search(tmp_path: Path) -> None:
    bare = _make_bare_remote(tmp_path / "remote.git", {"pub.py": "def foo(): pass\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    # First run: public
    gh_runner_pub = _make_fake_gh_runner({"owner/repo": "public"})
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner_pub,
        indexer=indexer,
    )

    pts = fake_qdrant.collections["devops_rag"]
    assert pts[0]["payload"]["visibility"] == "public"

    # Second run at same head: now private
    gh_runner_priv = _make_fake_gh_runner({"owner/repo": "private"})
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner_priv,
        indexer=indexer,
    )

    # Points updated to private
    pts = fake_qdrant.collections["devops_rag"]
    assert pts[0]["payload"]["visibility"] == "private"


def test_failed_repository_continues_and_reports_error(tmp_path: Path) -> None:
    bare_ok = _make_bare_remote(tmp_path / "ok.git", {"ok.py": "val=1\n"})
    rag_dir = tmp_path / "rag"
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    settings = Settings(
        service={"repos": ["owner/bad-repo", "owner/good-repo"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )

    gh_runner = _make_fake_gh_runner({"owner/bad-repo": "public", "owner/good-repo": "public"})

    with pytest.raises(RagIngestError, match="owner/bad-repo"):
        run_ingest_pass(
            settings=settings,
            data_dir=rag_dir,
            remote_urls={
                "owner/bad-repo": "file:///nonexistent/path/repo.git",
                "owner/good-repo": f"file://{bare_ok}",
            },
            gh_runner=gh_runner,
            indexer=indexer,
        )

    # good repo was still indexed despite bad repo failing first!
    assert indexer.read_project_state("owner/good-repo")["head"]
    assert not (rag_dir / "repos" / "owner" / "good-repo" / "state.json").exists()


def test_push_edits_deletes_renames(tmp_path: Path) -> None:
    bare_dir = tmp_path / "repo.git"
    bare = _make_bare_remote(bare_dir, {"a.py": "x = 1\n", "b.py": "y = 2\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    # Run 1: initial index
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )

    pts = fake_qdrant.collections["devops_rag"]
    paths = {p["payload"]["file_path"] for p in pts}
    assert paths == {"a.py", "b.py"}

    # Push to bare remote: edit a.py, delete b.py, create c.py
    work_repo = tmp_path / f"work_{bare_dir.name}"
    (work_repo / "a.py").write_text("x = 2\n", encoding="utf-8")
    (work_repo / "b.py").unlink()
    (work_repo / "c.py").write_text("z = 3\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=work_repo, check=True)
    subprocess.run(["git", "commit", "-m", "edit, delete, add"], cwd=work_repo, check=True)
    subprocess.run(["git", "push", "origin", "main"], cwd=work_repo, check=True)

    # Run 2: incremental update
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )

    pts2 = fake_qdrant.collections["devops_rag"]
    paths2 = {p["payload"]["file_path"] for p in pts2}
    assert "b.py" not in paths2
    assert "a.py" in paths2
    assert "c.py" in paths2


def test_emptied_collection_causes_reindex(tmp_path: Path) -> None:
    bare = _make_bare_remote(tmp_path / "remote.git", {"main.py": "print(1)\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert len(fake_qdrant.collections["devops_rag"]) >= 1

    # Empty points in collection
    fake_qdrant.collections["devops_rag"].clear()

    # Re-running must detect missing points and re-index
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert len(fake_qdrant.collections["devops_rag"]) >= 1


def test_renamed_default_branch(tmp_path: Path) -> None:
    bare_dir = tmp_path / "remote.git"
    bare = _make_bare_remote(bare_dir, {"app.py": "pass\n"}, branch="main")
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )

    # In work repo, create branch 'trunk' and push
    work_repo = tmp_path / f"work_{bare_dir.name}"
    subprocess.run(["git", "checkout", "-b", "trunk"], cwd=work_repo, check=True)
    (work_repo / "app.py").write_text("pass # updated\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=work_repo, check=True)
    subprocess.run(["git", "commit", "-m", "trunk branch"], cwd=work_repo, check=True)
    subprocess.run(["git", "push", "-u", "origin", "trunk"], cwd=work_repo, check=True)

    # Point bare remote HEAD to refs/heads/trunk
    subprocess.run(
        ["git", "symbolic-ref", "HEAD", "refs/heads/trunk"],
        cwd=bare,
        check=True,
    )

    res = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert res.branch == "trunk"
    assert indexer.read_project_state("owner/repo")["branch"] == "trunk"
    assert not (rag_dir / "repos" / "owner" / "repo" / "state.json").exists()


def test_pass_leaves_roadmap_clone_untouched(tmp_path: Path) -> None:
    bare = _make_bare_remote(tmp_path / "remote.git", {"file.py": "1\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    rag_dir = tmp_path / "rag"
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    # Setup dummy roadmap clone
    roadmap_clone = rag_dir.parent / "roadmap" / "owner" / "repo" / "clone"
    roadmap_clone.mkdir(parents=True, exist_ok=True)
    marker = roadmap_clone / "sentinel.txt"
    marker.write_text("do-not-touch", encoding="utf-8")

    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )

    assert marker.exists()
    assert marker.read_text(encoding="utf-8") == "do-not-touch"


def test_embedding_failure_halfway_records_no_head_and_resumes(tmp_path: Path) -> None:
    bare = _make_bare_remote(
        tmp_path / "remote.git",
        {"f1.py": "def a(): pass\n", "f2.py": "def b(): pass\n", "f3.py": "def c(): pass\n"},
    )
    rag_dir = tmp_path / "rag"
    fake_qdrant = FakeQdrantClient()
    embedder_fail = FixedVectorEngine(fail_after=1)
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder_fail,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    with pytest.raises(RuntimeError, match="Embedder error halfway"):
        ingest_repository(
            "owner/repo",
            data_dir=rag_dir,
            remote_url=f"file://{bare}",
            gh_runner=gh_runner,
            indexer=indexer,
        )

    assert indexer.read_project_state("owner/repo") == {}

    embedder_ok = FixedVectorEngine()
    indexer_ok = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder_ok,
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    res = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer_ok,
    )
    assert res.success is True
    assert indexer.read_project_state("owner/repo")["head"] == res.head
    assert not (rag_dir / "repos" / "owner" / "repo" / "state.json").exists()


@pytest.mark.usefixtures("clock")
def test_run_ingest_pass_exits_75_when_the_embedding_endpoint_is_down(tmp_path: Path) -> None:
    """An endpoint that fails each batch reaches the pass as the typed transient error of the
    indexer, so the pass asks for a later retry with exit 75 (#9373)."""

    class DownEngine(FixedVectorEngine):
        def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
            raise EmbeddingsError("Gateway 503 Service Unavailable", status=503, is_transient=True)

    bare = _make_bare_remote(tmp_path / "remote.git", {"f1.py": "def a(): pass\n"})
    rag_dir = tmp_path / "rag"
    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/repo"]},
            "data": {"rag_dir": str(rag_dir)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=DownEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    with pytest.raises(RagIngestError) as raised:
        run_ingest_pass(
            settings=settings,
            data_dir=rag_dir,
            remote_urls={"owner/repo": f"file://{bare}"},
            indexer=indexer,
            gh_runner=_make_fake_gh_runner({"owner/repo": "public"}),
        )

    assert raised.value.exit_code == CONST_EXIT_TEMPFAIL
    assert "owner/repo" in str(raised.value)


def test_resolve_repo_paths_invalid(tmp_path: Path) -> None:
    with pytest.raises(GitOperationError, match="Invalid repository format"):
        resolve_repo_paths(tmp_path, "not-a-slug")

    with pytest.raises(GitOperationError, match="Invalid repository slug components"):
        resolve_repo_paths(tmp_path, "../repo")

    with pytest.raises(GitOperationError, match="Invalid repository slug components"):
        resolve_repo_paths(tmp_path, "owner/.hidden")


def test_read_repo_visibility_edge_cases() -> None:
    class _ProcResult:
        def __init__(self, returncode: int, stdout: str = "") -> None:
            self.returncode = returncode
            self.stdout = stdout

    # Error exit code
    assert read_repo_visibility("owner/repo", lambda cmd, **kwargs: _ProcResult(1)) == "private"

    # Invalid JSON
    assert (
        read_repo_visibility("owner/repo", lambda cmd, **kwargs: _ProcResult(0, "not json"))
        == "private"
    )

    # Private boolean false -> public
    assert (
        read_repo_visibility(
            "owner/repo", lambda cmd, **kwargs: _ProcResult(0, json.dumps({"private": False}))
        )
        == "public"
    )


def test_a_failed_delete_of_the_points_keeps_the_checkout_of_a_removed_repository(
    tmp_path: Path,
) -> None:
    """A removed repository whose points stay in the store keeps its visibility label, and a
    public label keeps the points readable by every task: the cleanup raises and the local
    checkout stays until a later pass deletes the points (#9677)."""
    repo_dir = tmp_path / "repos" / "owner" / "old-repo"
    repo_dir.mkdir(parents=True, exist_ok=True)

    class FailingDeleteQdrant(FakeQdrantClient):
        def delete_points_by_project(
            self,
            name: str,
            project_name: str,
            batch_size: int = 100,
            wait: bool = True,
        ) -> bool:
            raise QdrantClientError("delete failed")

    fake_qdrant = FailingDeleteQdrant()
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": "old-1",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/old-repo"},
            }
        ],
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(QdrantClientError, match="delete failed"):
        cleanup_removed_repos(tmp_path, {"owner/new-repo"}, indexer)

    assert repo_dir.exists()


@pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection")
@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize(
    ("failure", "exit_code"),
    [
        (lambda: _qdrant_write_failure(status=503), CONST_EXIT_TEMPFAIL),
        (lambda: QdrantClientError("delete failed"), CONST_EXIT_FAILURE),
    ],
    ids=["transient", "other"],
)
def test_a_pass_whose_cleanup_fails_still_indexes_the_configured_repositories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Any, exit_code: int
) -> None:
    """The cleanup of a removed repository fails the pass with the exit code of its cause, but
    only after each configured repository got its turn: a repository that turned private gets
    its visibility label, and the checkout of the removed repository stays for the pass that
    deletes the points (#9677)."""
    error = failure()
    rag_dir = tmp_path / "rag"
    repo_dir = rag_dir / "repos" / "owner" / "gone"
    repo_dir.mkdir(parents=True, exist_ok=True)

    class FailingDeleteQdrant(FakeQdrantClient):
        def delete_points_by_project(
            self,
            name: str,
            project_name: str,
            batch_size: int = 100,
            wait: bool = True,
        ) -> bool:
            raise error

    fake_qdrant = FailingDeleteQdrant()
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": "gone-1",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/gone"},
            }
        ],
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    settings = Settings(
        service={"repos": ["owner/kept"]},
        qdrant={"url": "http://localhost:6333"},
        data={"rag_dir": rag_dir},
    )
    indexed: list[str] = []

    def fake_ingest_repository(repo: str, **kwargs: Any) -> IngestResult:
        indexed.append(repo)
        return IngestResult(repo, "abc", "main", "private", success=True)

    monkeypatch.setattr("devops_cli.ai.rag.ingest.ingest_repository", fake_ingest_repository)

    with pytest.raises(RagIngestError, match="cleanup of removed repositories") as raised:
        run_ingest_pass(
            settings=settings,
            data_dir=rag_dir,
            indexer=indexer,
            gh_runner=_make_fake_gh_runner({"owner/kept": "private"}),
        )

    assert raised.value.exit_code == exit_code
    assert indexed == ["owner/kept"]
    assert repo_dir.exists()


def test_a_visibility_flip_that_fails_fails_the_repository_pass(tmp_path: Path) -> None:
    """A repository that turned private keeps the label `public` on its points until the flip
    lands, and a public point is visible to every task: the pass fails and the next pass retries
    (#9636)."""
    called = []

    class FailingPayloadQdrant(FakeQdrantClient):
        def set_payload(
            self,
            name: str,
            payload: dict[str, Any],
            filter_payload: dict[str, Any] | None = None,
            *,
            wait: bool = True,
        ) -> None:
            called.append(name)
            raise QdrantClientError("set_payload failed")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FailingPayloadQdrant()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(QdrantClientError, match="set_payload failed"):
        update_points_visibility(indexer, "owner/repo", "private")

    assert called == ["devops_rag"]


def test_a_repository_that_turned_private_and_whose_flip_fails_fails_the_pass(
    tmp_path: Path,
) -> None:
    bare = _make_bare_remote(tmp_path / "remote.git", {"pub.py": "def foo(): pass\n"})
    fake_qdrant = FakeQdrantClient()
    rag_dir = tmp_path / "rag"
    settings = Settings(
        service={"repos": ["owner/repo"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=_make_fake_gh_runner({"owner/repo": "public"}),
        indexer=indexer,
    )
    fake_qdrant.fail_operation("set_payload")

    with pytest.raises(RagIngestError) as failed:
        run_ingest_pass(
            settings=settings,
            data_dir=rag_dir,
            remote_urls={"owner/repo": f"file://{bare}"},
            gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
            indexer=indexer,
        )

    labels = {p["payload"]["visibility"] for p in fake_qdrant.collections["devops_rag"]}
    assert ("owner/repo: Simulated set_payload failure" in str(failed.value), labels) == (
        True,
        {"public"},
    )
    fake_qdrant.recover()
    run_ingest_pass(
        settings=settings,
        data_dir=rag_dir,
        remote_urls={"owner/repo": f"file://{bare}"},
        gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
        indexer=indexer,
    )
    assert {p["payload"]["visibility"] for p in fake_qdrant.collections["devops_rag"]} == {
        "private"
    }


def test_ingest_empty_repository(tmp_path: Path) -> None:
    bare = tmp_path / "empty.git"
    bare.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "--bare"], cwd=bare, check=True, capture_output=True)

    rag_dir = tmp_path / "rag"
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    gh_runner = _make_fake_gh_runner({"owner/empty": "public"})
    res = ingest_repository(
        "owner/empty",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer,
    )
    assert res.skipped is True
    assert res.head == ""


def test_run_ingest_pass_catches_repo_failure(tmp_path: Path) -> None:
    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/bad", "owner/good"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )

    def failing_git_runner(cmd: list[str], **kwargs: Any) -> Any:
        if any("owner/bad" in arg for arg in cmd):
            raise GitOperationError("network down")
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    gh_runner = _make_fake_gh_runner({"owner/bad": "public", "owner/good": "public"})
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(RagIngestError, match="RAG ingestion failed for repositories: owner/bad"):
        run_ingest_pass(
            settings=settings,
            data_dir=tmp_path,
            indexer=indexer,
            git_runner=failing_git_runner,
            gh_runner=gh_runner,
        )


def test_run_ingest_pass_names_the_reason_of_each_failed_repo(tmp_path: Path) -> None:
    """The error shows why each repository failed, so a reader of the pod log needs no telemetry."""
    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/bad", "owner/good"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )

    def failing_git_runner(cmd: list[str], **kwargs: Any) -> Any:
        if any("owner/bad" in arg for arg in cmd):
            raise GitOperationError("network down")
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(RagIngestError) as raised:
        run_ingest_pass(
            settings=settings,
            data_dir=tmp_path,
            indexer=indexer,
            git_runner=failing_git_runner,
            gh_runner=_make_fake_gh_runner({"owner/bad": "public", "owner/good": "public"}),
        )
    assert "owner/bad: network down" in str(raised.value)
    assert "owner/good" not in str(raised.value)


def _transient_embeddings() -> Exception:
    return EmbeddingsError("endpoint down", is_transient=True)


def _github_unread() -> Exception:
    return GitHubUnreadError(
        "GitHub gave no readable answer to POST /app/installations/1/access_tokens"
    )


def _github_rate_limit() -> Exception:
    return GitHubRateLimitError("GitHub rate limit is unknown")


@pytest.mark.parametrize(
    ("errors", "exit_code"),
    [
        ([_transient_embeddings], CONST_EXIT_TEMPFAIL),
        ([_github_unread], CONST_EXIT_TEMPFAIL),
        ([_github_rate_limit], CONST_EXIT_TEMPFAIL),
        ([_transient_embeddings, _github_unread], CONST_EXIT_TEMPFAIL),
        ([lambda: EmbeddingsError("model not served")], CONST_EXIT_FAILURE),
        ([lambda: GitOperationError("network down")], CONST_EXIT_FAILURE),
        ([lambda: ConfigurationError("no such setting")], CONST_EXIT_FAILURE),
        (
            [_transient_embeddings, lambda: ConfigurationError("no such setting")],
            CONST_EXIT_FAILURE,
        ),
        ([_github_unread, lambda: RuntimeError("boom")], CONST_EXIT_FAILURE),
    ],
    ids=[
        "transient-embeddings",
        "github-unread",
        "github-rate-limit",
        "two-transient-kinds",
        "permanent-embeddings",
        "git-failure",
        "configuration",
        "transient-and-configuration",
        "transient-and-untyped",
    ],
)
def test_run_ingest_pass_exits_75_only_when_each_failed_repo_failed_transiently(
    tmp_path: Path, errors: list[Any], exit_code: int
) -> None:
    """A pass asks for a later retry (exit 75) when each failed repository has a typed transient
    error. One repository with another error makes the pass exit 1 (#9373)."""
    repos = [f"owner/bad{index}" for index in range(len(errors))]
    settings = Settings.model_validate(
        {
            "service": {"repos": [*repos, "owner/good"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )
    raising = dict(zip(repos, errors, strict=True))

    def failing_git_runner(cmd: list[str], **kwargs: Any) -> Any:
        for repo, make_error in raising.items():
            if any(repo in arg for arg in cmd):
                raise make_error()
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(RagIngestError) as raised:
        run_ingest_pass(
            settings=settings,
            data_dir=tmp_path,
            indexer=indexer,
            git_runner=failing_git_runner,
            gh_runner=_make_fake_gh_runner(
                {**dict.fromkeys(repos, "public"), "owner/good": "public"}
            ),
        )

    assert raised.value.exit_code == exit_code
    assert all(repo in str(raised.value) for repo in repos)


def _qdrant_write_failure(*, status: int | None = None, drops: int = 0) -> QdrantClientError:
    """The error that the real client raises for a visibility write that a server answers with
    `status`, or that a cut connection breaks `drops` times, after its retries."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        served.error_statuses = [status] * 3 if status else []
        served.drop_connections = drops
        with pytest.raises(QdrantClientError) as raised:
            client.set_payload("devops_rag", {"visibility": "private"}, {"project_name": "owner/x"})
    return raised.value


@pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection")
@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize(
    ("failure", "exit_code"),
    [
        (lambda: _qdrant_write_failure(status=408), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(status=429), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(status=502), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(status=503), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(status=504), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(drops=3), CONST_EXIT_TEMPFAIL),
        (lambda: _qdrant_write_failure(status=400), CONST_EXIT_FAILURE),
        (lambda: _qdrant_write_failure(status=401), CONST_EXIT_FAILURE),
        (lambda: _qdrant_write_failure(status=500), CONST_EXIT_TEMPFAIL),
        (lambda: QdrantClientError("Set payload failed"), CONST_EXIT_FAILURE),
    ],
    ids=[
        "http-408",
        "http-429",
        "http-502",
        "http-503",
        "http-504",
        "connection-cut",
        "http-400",
        "http-401",
        "http-500",
        "no-cause",
    ],
)
def test_a_qdrant_failure_is_transient_when_the_client_retries_that_cause(
    tmp_path: Path, failure: Any, exit_code: int
) -> None:
    """A failed write that a later run can get past, such as a gateway answer or a cut
    connection, makes the pass exit 75. A refusal by Qdrant fails the pass (#9636)."""
    error = failure()
    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/bad"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )

    def failing_git_runner(cmd: list[str], **kwargs: Any) -> Any:
        raise error

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(RagIngestError) as raised:
        run_ingest_pass(
            settings=settings,
            data_dir=tmp_path,
            indexer=indexer,
            git_runner=failing_git_runner,
            gh_runner=_make_fake_gh_runner({"owner/bad": "public"}),
        )

    assert raised.value.exit_code == exit_code


def test_run_ingest_pass_scopes_each_repo_for_the_github_app(tmp_path: Path) -> None:
    """A GitHub App with several owners picks the installation from the repository in scope."""
    from devops_cli.telemetry.repo_context import current_repo

    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/one", "other/two"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )
    seen: list[tuple[str, str | None]] = []

    def git_runner(cmd: list[str], **kwargs: Any) -> Any:
        scoped = current_repo()
        seen.append(("git", scoped.display if scoped else None))
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    def gh_runner(cmd: list[str], **kwargs: Any) -> Any:
        scoped = current_repo()
        seen.append(("gh", scoped.display if scoped else None))
        return subprocess.CompletedProcess(cmd, 0, stdout='{"private": false}', stderr="")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    run_ingest_pass(
        settings=settings,
        data_dir=tmp_path,
        indexer=indexer,
        git_runner=git_runner,
        gh_runner=gh_runner,
    )
    assert seen == [
        ("gh", "owner/one"),
        ("git", "owner/one"),
        ("gh", "other/two"),
        ("git", "other/two"),
    ]


def test_run_ingest_pass_updates_last_success_timestamp(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    from devops_cli.telemetry.instruments import RAG_INGEST_LAST_SUCCESS_TIMESTAMP

    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner/repo"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )

    def empty_git_runner(cmd: list[str], **kwargs: Any) -> Any:
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    results = run_ingest_pass(
        settings=settings,
        data_dir=tmp_path,
        indexer=indexer,
        git_runner=empty_git_runner,
        gh_runner=gh_runner,
    )
    assert len(results) == 1
    found = [
        (val, labels)
        for labels, val in otlp.points(RAG_INGEST_LAST_SUCCESS_TIMESTAMP.name)
        if labels.get("repo") == "owner/repo"
    ]
    assert len(found) == 1
    val, labels = found[0]
    assert val > 0
    assert labels == {"repo": "owner/repo"}


def test_ingest_pass_indexes_each_managed_repository(tmp_path: Path) -> None:
    """One pass over three remotes leaves a point for each configured repository."""
    remote_urls = _make_three_remotes(tmp_path)
    repos = list(remote_urls)
    qdrant = FakeQdrantClient()
    collection = _run_collection()
    data_dir = tmp_path / "rag"

    try:
        counts = _run_coverage_pass(data_dir, collection, repos, remote_urls, qdrant)
        _assert_repositories_indexed(repos, counts)
        for repo in repos:
            assert counts[repo] >= 1
    finally:
        qdrant.delete_collection(collection)
        assert collection not in qdrant.list_collections()


def test_coverage_assertion_names_the_repository_with_no_point() -> None:
    repos = ["owner/alpha", "owner/beta", "owner/gamma"]

    with pytest.raises(AssertionError) as exc_info:
        _assert_repositories_indexed(repos, {"owner/alpha": 3, "owner/beta": 1})
    message = str(exc_info.value)
    assert "owner/gamma" in message
    assert "owner/alpha" not in message
    assert "owner/beta" not in message

    with pytest.raises(AssertionError) as zero_info:
        _assert_repositories_indexed(repos, {"owner/alpha": 3, "owner/beta": 0, "owner/gamma": 2})
    zero_message = str(zero_info.value)
    assert "owner/beta" in zero_message
    assert "owner/alpha" not in zero_message
    assert "owner/gamma" not in zero_message


def test_ingest_pass_leaves_no_run_collection(tmp_path: Path) -> None:
    """Two runs on one fake client give the same counts and leave no collection behind."""
    remote_urls = _make_three_remotes(tmp_path)
    repos = list(remote_urls)
    qdrant = FakeQdrantClient()
    run_counts: list[dict[str, int]] = []
    run_collections: list[str] = []

    for run_name in ("run1", "run2"):
        data_dir = tmp_path / run_name
        collection = _run_collection()
        run_collections.append(collection)
        try:
            run_counts.append(_run_coverage_pass(data_dir, collection, repos, remote_urls, qdrant))
        finally:
            qdrant.delete_collection(collection)

    assert run_counts[0] == run_counts[1]
    _assert_repositories_indexed(repos, run_counts[0])
    listed = qdrant.list_collections()
    for collection in run_collections:
        assert collection not in listed


def test_every_written_point_carries_the_repository_project_name(tmp_path: Path) -> None:
    """The pass names each point `owner/name`, never the directory that it runs in (#3771)."""
    bare = _make_bare_remote(
        tmp_path / "remote.git",
        {"src/main.py": "def f():\n    return 1\n", "README.md": "# Roadmap\n"},
    )
    worktree = tmp_path / "w-3566"
    worktree.mkdir()
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=worktree,
    )

    result = ingest_repository(
        "example/roadmap",
        data_dir=worktree,
        remote_url=f"file://{bare}",
        gh_runner=_make_fake_gh_runner({"example/roadmap": "private"}),
        indexer=indexer,
    )

    assert result.success is True
    points = [point for collection in fake_qdrant.collections.values() for point in collection]
    assert points
    assert {point["payload"]["project_name"] for point in points} == {"example/roadmap"}


def test_second_pass_in_new_data_folder_skips_clone_and_embedding(tmp_path: Path) -> None:
    """A new pod with an empty data folder skips clone and embed when Qdrant holds the head."""
    bare = _make_bare_remote(tmp_path / "remote.git", {"app.py": "def run():\n    return 1\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    rag_dir_1 = tmp_path / "pod1"
    indexer_1 = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir_1,
    )
    first = ingest_repository(
        "owner/repo",
        data_dir=rag_dir_1,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=indexer_1,
    )
    assert first.skipped is False

    rag_dir_2 = tmp_path / "pod2"
    rag_dir_2.mkdir()
    git_calls: list[list[str]] = []
    embed_calls_before = embedder.call_count

    def _recording_git(cmd: list[str], **kwargs: Any) -> Any:
        git_calls.append(cmd)
        return subprocess.run(
            cmd, check=True, capture_output=True, text=True, cwd=kwargs.get("cwd")
        )

    indexer_2 = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=embedder,
        collection="devops_rag",
        cache_dir=rag_dir_2,
    )
    second = ingest_repository(
        "owner/repo",
        data_dir=rag_dir_2,
        remote_url=f"file://{bare}",
        git_runner=_recording_git,
        gh_runner=gh_runner,
        indexer=indexer_2,
    )

    assert second.skipped is True
    assert second.head == first.head
    assert embedder.call_count == embed_calls_before
    assert not any("clone" in cmd for cmd in git_calls)
    assert not (rag_dir_2 / "repos" / "owner" / "repo" / "state.json").exists()


def test_reindexes_with_force_when_points_not_intact_at_same_head(tmp_path: Path) -> None:
    """When Qdrant points are lost at the same head, the pass clones and force-indexes."""
    import shutil

    bare = _make_bare_remote(tmp_path / "remote.git", {"app.py": "def run():\n    return 1\n"})
    fake_qdrant = FakeQdrantClient()
    embedder = FixedVectorEngine()
    gh_runner = _make_fake_gh_runner({"owner/repo": "public"})

    rag_dir = tmp_path / "pod"
    first = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=gh_runner,
        indexer=WorkspaceIndexer(
            qdrant=cast(Any, fake_qdrant),
            embedder=embedder,
            collection="devops_rag",
            cache_dir=rag_dir,
        ),
    )

    fake_qdrant.collections["devops_rag"].clear()
    shutil.rmtree(rag_dir / "repos" / "owner" / "repo" / "tree")
    fake_qdrant.calls.clear()
    git_calls: list[list[str]] = []

    def _recording_git(cmd: list[str], **kwargs: Any) -> Any:
        git_calls.append(cmd)
        return subprocess.run(
            cmd, check=True, capture_output=True, text=True, cwd=kwargs.get("cwd")
        )

    second = ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        git_runner=_recording_git,
        gh_runner=gh_runner,
        indexer=WorkspaceIndexer(
            qdrant=cast(Any, fake_qdrant),
            embedder=embedder,
            collection="devops_rag",
            cache_dir=rag_dir,
        ),
    )

    assert second.skipped is False
    assert second.head == first.head
    assert any("clone" in cmd for cmd in git_calls)
    assert any(name == "delete_points_by_project" for name, _args, _kwargs in fake_qdrant.calls)
    assert fake_qdrant.count_points("devops_rag", {"project_name": "owner/repo"}) >= 1


def test_failed_index_workspace_records_no_head(tmp_path: Path) -> None:
    """A failure in `index_workspace` records no `head` in the metadata of the collection."""
    bare = _make_bare_remote(
        tmp_path / "remote.git",
        {"f1.py": "def a(): pass\n", "f2.py": "def b(): pass\n"},
    )
    fake_qdrant = FakeQdrantClient()

    with pytest.raises(RuntimeError, match="Embedder error halfway"):
        ingest_repository(
            "owner/repo",
            data_dir=tmp_path / "pod",
            remote_url=f"file://{bare}",
            gh_runner=_make_fake_gh_runner({"owner/repo": "public"}),
            indexer=WorkspaceIndexer(
                qdrant=cast(Any, fake_qdrant),
                embedder=FixedVectorEngine(fail_after=1),
                collection="devops_rag",
                cache_dir=tmp_path / "pod",
            ),
        )

    assert not any(
        name == "update_collection_metadata" and "head" in (args[1].get("owner/repo") or {})
        for name, args, _kwargs in fake_qdrant.calls
    )


def test_cleanup_in_new_data_folder_respects_repo_filter_and_keeps_others(tmp_path: Path) -> None:
    """Cleanup in an empty data folder removes unlisted `owner/name` repos and respects `--repo`."""
    bare_a = _make_bare_remote(tmp_path / "a.git", {"a.py": "x = 1\n"})
    fake_qdrant = FakeQdrantClient()
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": "1",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/a", "embedding_model": "test-model"},
            },
            {
                "id": "2",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/b", "embedding_model": "test-model"},
            },
            {
                "id": "3",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/gone", "embedding_model": "test-model"},
            },
            {
                "id": "4",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "workstation-proj", "embedding_model": "test-model"},
            },
            {
                "id": "5",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {
                    "project_name": "owner/gone",
                    "category": "docs",
                    "embedding_model": "test-model",
                },
            },
        ],
    )

    rag_dir = tmp_path / "empty_pod"
    rag_dir.mkdir()
    settings = Settings(
        service={"repos": ["owner/a", "owner/b"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )

    run_ingest_pass(
        repo_filter=["owner/a"],
        settings=settings,
        data_dir=rag_dir,
        remote_urls={"owner/a": f"file://{bare_a}"},
        gh_runner=_make_fake_gh_runner({"owner/a": "public"}),
        indexer=indexer,
    )

    assert fake_qdrant.count_points("devops_rag", {"project_name": "owner/gone"}) == 0
    assert fake_qdrant.count_points("devops_rag", {"project_name": "owner/b"}) == 1
    assert fake_qdrant.count_points("devops_rag", {"project_name": "workstation-proj"}) == 1


def test_a_failed_read_of_the_project_state_raises(tmp_path: Path) -> None:
    """A read that fails says nothing about the stored state, so it is no empty state: a pass
    that took it for one would skip the flip of the visibility of a repository that turned
    private."""
    fake_qdrant = FakeQdrantClient()
    fake_qdrant.fail_operation("get_collection_info")
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(QdrantClientError, match="Simulated get_collection_info failure"):
        indexer.read_project_state("owner/repo")


def test_a_failed_listing_of_the_project_names_logs_a_warning_and_lists_none(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    fake_qdrant = FakeQdrantClient()
    fake_qdrant.fail_operation("facet")
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with caplog.at_level("WARNING"):
        names = indexer.list_project_names()

    assert (names, "Failed listing project names" in caplog.text) == (set(), True)


def test_a_collection_that_is_not_there_or_a_project_with_no_record_has_no_stored_state(
    tmp_path: Path,
) -> None:
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    no_collection = indexer.read_project_state("owner/repo")
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [{"id": "1", "vector": [1.0, 0.0, 0.0, 0.0], "payload": {"project_name": "owner/other"}}],
    )
    indexer.write_project_state("owner/other", {"head": "abc"})

    assert (no_collection, indexer.read_project_state("owner/repo")) == ({}, {})


@pytest.mark.usefixtures("clock")
def test_a_collection_that_qdrant_answers_404_for_has_no_stored_state(tmp_path: Path) -> None:
    with serving_qdrant() as served:
        served.error_statuses = [404]
        indexer = WorkspaceIndexer(
            qdrant=QdrantClient(served.url, timeout=5.0),
            embedder=FixedVectorEngine(),
            collection="devops_rag",
            cache_dir=tmp_path,
        )

        assert indexer.read_project_state("owner/repo") == {}


_STATE_READ_FAILURES = [
    pytest.param(
        400,
        '{"status":{"error":"Bad request: Index required but not found for \\"project_name\\""}}',
        id="400-text-not-found",
    ),
    pytest.param(
        500, '{"status":{"error":"Service internal error: shard 1404 failed"}}', id="500-text-404"
    ),
    pytest.param(500, "", id="500"),
]


@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize(("status", "body"), _STATE_READ_FAILURES)
def test_a_read_of_the_project_state_that_fails_raises_whatever_the_answer_says(
    tmp_path: Path, status: int, body: str
) -> None:
    """The status decides, not the words of the answer. A 400 that says "not found" and a 500 that
    holds "404" are failed reads, so none of them reads as a project with no stored state."""
    with serving_qdrant() as served:
        served.error_statuses = [status] * (3 if status == 500 else 1)
        served.error_body = body
        indexer = WorkspaceIndexer(
            qdrant=QdrantClient(served.url, timeout=5.0),
            embedder=FixedVectorEngine(),
            collection="devops_rag",
            cache_dir=tmp_path,
        )

        with pytest.raises(QdrantClientError, match="Error fetching collection info"):
            indexer.read_project_state("owner/repo")


@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize(("status", "body"), _STATE_READ_FAILURES)
def test_a_repository_pass_whose_state_read_fails_with_a_text_of_not_found_fails(
    tmp_path: Path, status: int, body: str
) -> None:
    """A pass that took the failed read for an empty state would skip the early flip of the
    visibility of a repository that turned private, and end with no trace (#9636)."""
    with serving_qdrant() as served:
        served.error_statuses = [status] * (3 if status == 500 else 1)
        served.error_body = body
        indexer = WorkspaceIndexer(
            qdrant=QdrantClient(served.url, timeout=5.0),
            embedder=FixedVectorEngine(),
            collection="devops_rag",
            cache_dir=tmp_path,
        )

        with pytest.raises(QdrantClientError, match="Error fetching collection info"):
            ingest_repository(
                "owner/repo",
                data_dir=tmp_path,
                git_runner=_git_runner_with_no_head,
                gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
                indexer=indexer,
            )


def test_a_pass_whose_read_of_the_stored_state_fails_fails_and_flips_no_label(
    tmp_path: Path,
) -> None:
    """The read of the stored state decides whether the points of a repository change label. A
    read that fails fails the pass, and the next pass retries, so the flip is never skipped
    with no trace (#9636)."""
    bare = _make_bare_remote(tmp_path / "remote.git", {"pub.py": "def foo(): pass\n"})
    fake_qdrant = FakeQdrantClient()
    rag_dir = tmp_path / "rag"
    settings = Settings(
        service={"repos": ["owner/repo"]},
        qdrant={"url": "http://example.com:6333"},
        data={"rag_dir": rag_dir},
    )
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=rag_dir,
    )
    ingest_repository(
        "owner/repo",
        data_dir=rag_dir,
        remote_url=f"file://{bare}",
        gh_runner=_make_fake_gh_runner({"owner/repo": "public"}),
        indexer=indexer,
    )
    fake_qdrant.fail_operation("get_collection_info")

    with pytest.raises(RagIngestError) as failed:
        run_ingest_pass(
            settings=settings,
            data_dir=rag_dir,
            remote_urls={"owner/repo": f"file://{bare}"},
            gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
            indexer=indexer,
        )

    labels = {p["payload"]["visibility"] for p in fake_qdrant.collections["devops_rag"]}
    assert ("owner/repo: Simulated get_collection_info failure" in str(failed.value), labels) == (
        True,
        {"public"},
    )
    fake_qdrant.recover()
    run_ingest_pass(
        settings=settings,
        data_dir=rag_dir,
        remote_urls={"owner/repo": f"file://{bare}"},
        gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
        indexer=indexer,
    )
    assert {p["payload"]["visibility"] for p in fake_qdrant.collections["devops_rag"]} == {
        "private"
    }


def _git_runner_with_no_head(cmd: list[str], **kwargs: Any) -> Any:
    """A remote with no commit: a pass that reaches it ends with no work, and it asks for no network."""
    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


@pytest.mark.usefixtures("clock")
def test_a_pass_whose_read_of_the_stored_state_fails_with_a_gateway_answer_exits_75(
    tmp_path: Path,
) -> None:
    with serving_qdrant() as served:
        # The first 3 answers end the retries of the clean-up, which lists the project names and
        # fails soft. The next 3 end the retries of the read of the stored state.
        served.error_statuses = [503] * 6
        settings = Settings(
            service={"repos": ["owner/repo"]},
            qdrant={"url": served.url},
            data={"rag_dir": tmp_path},
        )
        indexer = WorkspaceIndexer(
            qdrant=QdrantClient(served.url, timeout=5.0),
            embedder=FixedVectorEngine(),
            collection="devops_rag",
            cache_dir=tmp_path,
        )

        with pytest.raises(RagIngestError) as failed:
            run_ingest_pass(
                settings=settings,
                data_dir=tmp_path,
                git_runner=_git_runner_with_no_head,
                gh_runner=_make_fake_gh_runner({"owner/repo": "private"}),
                indexer=indexer,
            )

    assert failed.value.exit_code == CONST_EXIT_TEMPFAIL


def test_a_failed_project_state_write_raises(tmp_path: Path) -> None:
    """A write that fails raises, so a pass never ends with a head that the store does not hold."""
    fake_qdrant = FakeQdrantClient()
    fake_qdrant.fail_operation("update_collection_metadata")
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    with pytest.raises(QdrantClientError, match="Simulated update_collection_metadata failure"):
        indexer.write_project_state("owner/repo", {"head": "abc"})


_WRITE_FAILURES = [
    pytest.param(404, "", id="404"),
    pytest.param(
        400,
        '{"status":{"error":"Bad request: Index required but not found for \\"project_name\\""}}',
        id="400-text-not-found",
    ),
    pytest.param(
        500, '{"status":{"error":"Service internal error: shard 1404 failed"}}', id="500-text-404"
    ),
    pytest.param(500, "", id="500"),
]


def _write_visibility(indexer: WorkspaceIndexer) -> None:
    update_points_visibility(indexer, "owner/repo", "private")


def _write_state(indexer: WorkspaceIndexer) -> None:
    indexer.write_project_state("owner/repo", {"head": "abc"})


@pytest.mark.parametrize("write", [_write_visibility, _write_state], ids=["visibility", "state"])
@pytest.mark.parametrize(("status", "body"), _WRITE_FAILURES)
@pytest.mark.usefixtures("clock")
def test_a_write_that_the_server_refuses_raises_whatever_the_answer_says(
    tmp_path: Path, write: Any, status: int, body: str
) -> None:
    """A write of the visibility or of the state that fails raises `QdrantClientError`. The
    status decides, so words such as "not found" or "404" in an answer hide no failure: a point
    that keeps the label `public` stays visible to every task."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, timeout=5.0)
        indexer = WorkspaceIndexer(
            qdrant=client,
            embedder=FixedVectorEngine(),
            collection="devops_rag",
            cache_dir=tmp_path,
        )
        client.ensure_collection("devops_rag", 4)
        served.error_statuses = [status] * (3 if status == 500 else 1)
        served.error_body = body

        with pytest.raises(
            QdrantClientError,
            match=r"(Set payload|Metadata update) failed in 'devops_rag'|Qdrant answered 404 for the collection devops_rag",
        ):
            write(indexer)


def test_the_write_of_the_visibility_waits_for_qdrant(tmp_path: Path) -> None:
    """With `wait=True` Qdrant applies the write before it answers, so a failed apply is seen
    and the pass cannot report success while a point still holds the label `public`."""
    fake_qdrant = FakeQdrantClient()
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )

    _write_visibility(indexer)

    waits = [kwargs["wait"] for name, _args, kwargs in fake_qdrant.calls if name == "set_payload"]
    assert waits == [True]


def test_the_project_names_come_from_one_facet_request(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A facet of `project_name` names each project of the collection with no scroll of points:
    the scroll of 164,297 points took 14.9 s, the facet 0.05 s (#9636)."""
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": f"{project}-{n}",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": project},
            }
            for project in ("owner/a", "owner/b", "workstation")
            for n in range(3)
        ],
    )
    fake_qdrant.calls.clear()

    with caplog.at_level("WARNING"):
        names = indexer.list_project_names()

    assert names == {"owner/a", "owner/b", "workstation"}
    assert [call[0] for call in fake_qdrant.calls] == ["facet"]
    assert caplog.text == ""


def test_a_facet_of_the_project_names_that_hits_its_limit_asks_for_that_limit_and_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A facet that returns as many names as its limit may hold more: the listing says so, and
    asks for the limit of the constant, not for the default of 1,000 names of the server."""
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": str(n),
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": f"owner/repo-{n}"},
            }
            for n in range(CONST_RAG_FACET_LIMIT + 5)
        ],
    )
    fake_qdrant.calls.clear()

    with caplog.at_level("WARNING"):
        names = indexer.list_project_names()

    limits = [kwargs["limit"] for name, _args, kwargs in fake_qdrant.calls if name == "facet"]
    assert (len(names), limits, "may hold more" in caplog.text) == (
        CONST_RAG_FACET_LIMIT,
        [CONST_RAG_FACET_LIMIT],
        True,
    )


def test_run_ingest_pass_batches_visibility_in_one_graphql_call_per_owner(tmp_path: Path) -> None:
    """`run_ingest_pass` reads visibility in one GraphQL call per owner with `isPrivate`, sends
    zero `api repos/` REST calls, scopes each call to that owner, and runs before indexing (#9224)."""
    from devops_cli.telemetry.repo_context import current_repo

    events: list[tuple[str, Any]] = []
    gh_calls: list[tuple[list[str], str | None]] = []

    def gh_runner(cmd: list[str], **kwargs: Any) -> Any:
        scoped = current_repo()
        scope_name = scoped.display if scoped else None
        gh_calls.append((list(cmd), scope_name))
        events.append(("gh", scope_name))
        return _make_fake_gh_runner(
            {
                "owner-a/r1": "public",
                "owner-a/r2": "private",
                "owner-a/r3": "public",
                "owner-b/r4": "public",
            }
        )(cmd, **kwargs)

    def git_runner(cmd: list[str], **kwargs: Any) -> Any:
        if "ls-remote" in cmd:
            return _ProcResult(0, "ref: refs/heads/main\tHEAD\n" + "a" * 40 + "\tHEAD\n")
        target = Path(cmd[-1])
        target.mkdir(parents=True, exist_ok=True)
        (target / ".git").mkdir(exist_ok=True)
        (target / "README.md").write_text("# hello\n", encoding="utf-8")
        return _ProcResult(0, "")

    fake_qdrant = FakeQdrantClient()
    base_indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    orig_index = WorkspaceIndexer.index_workspace

    def tracked_index(self: WorkspaceIndexer, *args: Any, **kwargs: Any) -> Any:
        events.append(("index_workspace", kwargs.get("project")))
        return orig_index(self, *args, **kwargs)

    settings = Settings.model_validate(
        {
            "service": {"repos": ["owner-a/r1", "owner-a/r2", "owner-a/r3", "owner-b/r4"]},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(WorkspaceIndexer, "index_workspace", tracked_index)
    try:
        results = run_ingest_pass(
            settings=settings,
            data_dir=tmp_path,
            indexer=base_indexer,
            git_runner=git_runner,
            gh_runner=gh_runner,
        )
    finally:
        monkeypatch.undo()

    assert len(gh_calls) == 2
    assert all("graphql" in cmd and any("isPrivate" in tok for tok in cmd) for cmd, _ in gh_calls)
    assert all(not any("repos/" in tok for tok in cmd) for cmd, _ in gh_calls)
    assert [scope for _, scope in gh_calls] == ["owner-a/r1", "owner-b/r4"]
    first_call_str = " ".join(gh_calls[0][0])
    assert all(name in first_call_str for name in ("r1", "r2", "r3"))
    assert events.index(("gh", "owner-a/r1")) < events.index(("index_workspace", "owner-a/r1"))
    vis_by_repo = {r.repo: r.visibility for r in results}
    assert vis_by_repo == {
        "owner-a/r1": "public",
        "owner-a/r2": "private",
        "owner-a/r3": "public",
        "owner-b/r4": "public",
    }


def test_ingest_repository_sends_no_gh_call_when_visibility_is_given(tmp_path: Path) -> None:
    """`ingest_repository` sends zero `gh` calls when `visibility` is passed in, and still
    updates stored points when visibility flips (#9224)."""
    fake_qdrant = FakeQdrantClient()
    indexer = WorkspaceIndexer(
        qdrant=cast(Any, fake_qdrant),
        embedder=FixedVectorEngine(),
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    fake_qdrant.ensure_collection("devops_rag", vector_size=4)
    fake_qdrant.upsert_points(
        "devops_rag",
        [
            {
                "id": "p1",
                "vector": [1.0, 0.0, 0.0, 0.0],
                "payload": {"project_name": "owner/repo", "visibility": "public"},
            }
        ],
    )
    indexer.write_project_state(
        "owner/repo",
        {
            "head": "a" * 40,
            "chunker_version": SemanticChunker.version,
            "doc_class_version": SECTION_CLASS_VERSION,
        },
    )
    gh_calls: list[list[str]] = []

    def fail_gh(cmd: list[str], **kwargs: Any) -> Any:
        gh_calls.append(cmd)
        raise AssertionError("gh_runner should not be called when visibility is given")

    def git_ls(_cmd: list[str], **kwargs: Any) -> Any:
        return _ProcResult(0, "ref: refs/heads/main\tHEAD\n" + "a" * 40 + "\tHEAD\n")

    res1 = ingest_repository(
        "owner/repo",
        data_dir=tmp_path,
        git_runner=git_ls,
        gh_runner=fail_gh,
        indexer=indexer,
        visibility="public",
    )
    assert res1.skipped is True
    assert res1.visibility == "public"
    assert gh_calls == []

    res2 = ingest_repository(
        "owner/repo",
        data_dir=tmp_path,
        git_runner=git_ls,
        gh_runner=fail_gh,
        indexer=indexer,
        visibility="private",
    )
    assert res2.skipped is True
    assert res2.visibility == "private"
    assert {p["payload"]["visibility"] for p in fake_qdrant.collections["devops_rag"]} == {
        "private"
    }
    assert gh_calls == []


def test_batch_visibility_fails_closed_on_error_and_partial_answer(tmp_path: Path) -> None:
    """A failing GraphQL batch call or a partial answer missing a repository marks affected
    repositories `private` (#9224)."""
    from devops_cli.ai.rag.ingest import read_owner_visibilities

    def raising_gh(cmd: list[str], **kwargs: Any) -> Any:
        raise RuntimeError("network down")

    assert read_owner_visibilities("owner", ["owner/a", "owner/b"], raising_gh) == {
        "owner/a": "private",
        "owner/b": "private",
    }
    assert read_owner_visibilities(
        "owner", ["owner/a", "owner/b"], lambda c, **kw: _ProcResult(1, "")
    ) == {
        "owner/a": "private",
        "owner/b": "private",
    }
    assert read_owner_visibilities(
        "owner", ["owner/a", "owner/b"], lambda c, **kw: _ProcResult(0, "bad")
    ) == {
        "owner/a": "private",
        "owner/b": "private",
    }
    partial_json = json.dumps({"data": {"r0": {"isPrivate": False}}})
    assert read_owner_visibilities(
        "owner", ["owner/a", "owner/b"], lambda c, **kw: _ProcResult(0, partial_json)
    ) == {"owner/a": "public", "owner/b": "private"}


def test_rag_ingest_table_prints_unchanged_for_skipped_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run table renders `unchanged` (and not `indexed`) for a skipped `IngestResult` (#9224)."""
    from devops_cli.ai.rag.ingest import IngestResult
    from devops_cli.commands import rag as rag_cmd

    captured_rows: list[list[str]] = []

    def fake_print_table(title: str, columns: Any, rows: list[list[str]], **kwargs: Any) -> None:
        captured_rows.extend(rows)

    monkeypatch.setattr(rag_cmd, "print_table", fake_print_table)
    monkeypatch.setattr(rag_cmd, "print_success", lambda *_a, **_kw: None)

    rag_cmd._render_ingest_results(
        [
            IngestResult(
                repo="owner/same",
                head="11111111",
                branch="main",
                visibility="public",
                success=True,
                skipped=True,
            ),
            IngestResult(
                repo="owner/new",
                head="22222222",
                branch="main",
                visibility="private",
                success=True,
                skipped=False,
            ),
        ],
        output_format="table",
        json_output=False,
    )
    assert "unchanged" in captured_rows[0][4]
    assert "indexed" not in captured_rows[0][4]
    assert "indexed" in captured_rows[1][4]


class _Pass:
    """Runs ingest passes of `owner/repo` over one fake store, each at a visibility."""

    def __init__(self, tmp_path: Path, qdrant: FakeQdrantClient) -> None:
        self.qdrant = qdrant
        self.rag_dir = tmp_path / "rag"
        self.work = tmp_path / "work_remote.git"
        self.url = f"file://{_make_bare_remote(tmp_path / 'remote.git', _THREE_FILES)}"
        self.indexer = self.indexer_with(FixedVectorEngine())

    def indexer_with(self, embedder: FixedVectorEngine) -> WorkspaceIndexer:
        return WorkspaceIndexer(
            qdrant=cast(Any, self.qdrant),
            embedder=embedder,
            collection="devops_rag",
            cache_dir=self.rag_dir,
        )

    def push(self, name: str, content: str) -> None:
        (self.work / name).parent.mkdir(parents=True, exist_ok=True)
        (self.work / name).write_text(content, encoding="utf-8")
        for args in (["add", "."], ["commit", "-m", "next"], ["push"]):
            subprocess.run(["git", *args], cwd=self.work, check=True, capture_output=True)

    def run(self, visibility: str, *, indexer: WorkspaceIndexer | None = None) -> IngestResult:
        self.qdrant.payload_writes = 0
        return ingest_repository(
            "owner/repo",
            data_dir=self.rag_dir,
            remote_url=self.url,
            visibility=visibility,
            indexer=indexer or self.indexer,
        )

    @property
    def state(self) -> dict[str, Any]:
        return self.indexer.read_project_state("owner/repo")

    @property
    def files(self) -> set[str]:
        return {p["payload"]["file_path"] for p in self.qdrant.collections["devops_rag"]}

    @property
    def texts(self) -> set[str]:
        return {p["payload"]["content"] for p in self.qdrant.collections["devops_rag"]}

    @property
    def labels(self) -> set[str]:
        return {
            p["payload"]["visibility"]
            for p in self.qdrant.collections["devops_rag"]
            if p["payload"]["project_name"] == "owner/repo"
        }


_THREE_FILES = {f"f{n}.py": f"def f{n}(): pass\n" for n in range(3)}


class _HalfWrittenQdrant(FakeQdrantClient):
    """A store whose next payload write reaches one point and then fails, while `cut` holds."""

    cut = False

    def set_payload(
        self,
        name: str,
        payload: dict[str, Any],
        filter_payload: dict[str, Any] | None = None,
        *,
        wait: bool = True,
    ) -> None:
        if self.cut:
            self.collections[name][0]["payload"].update(payload)
            raise QdrantClientError("cut midway")
        super().set_payload(name, payload, filter_payload, wait=wait)


class _LabelsCutQdrant(FakeQdrantClient):
    """A store that fails the label writes after the first `label_writes_left` ones."""

    label_writes_left = 0

    def set_payload(
        self,
        name: str,
        payload: dict[str, Any],
        filter_payload: dict[str, Any] | None = None,
        *,
        wait: bool = True,
    ) -> None:
        if "doc_class" in payload:
            if not self.label_writes_left:
                raise QdrantClientError("cut midway")
            self.label_writes_left -= 1
        super().set_payload(name, payload, filter_payload, wait=wait)


def test_a_pass_that_changes_one_file_writes_no_payload_on_the_points(tmp_path: Path) -> None:
    """A write on each point of a repository took 31 to 60 s and held up the reads (#11075)."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.push("f0.py", "def changed(): pass\n")

    second = passes.run("public")

    assert (second.skipped, passes.qdrant.payload_writes) == (False, 0)
    assert passes.state == {
        "head": second.head,
        "branch": "main",
        "chunker_version": SemanticChunker.version,
        "doc_class_version": SECTION_CLASS_VERSION,
    }


def test_a_pass_at_the_recorded_head_indexes_again_after_a_new_chunker_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unchanged head says nothing about the chunks of an earlier chunker (#11649). The chunks
    are the same here, so the pass writes each point again with the vector of the store (#11693)."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    first = passes.run("public")
    version = SemanticChunker.version + 1
    monkeypatch.setattr(SemanticChunker, "version", version)
    embedder = FixedVectorEngine()

    second = passes.run("public", indexer=passes.indexer_with(embedder))
    third = passes.run("public", indexer=passes.indexer_with(embedder))

    assert (first.head, second.skipped, third.skipped) == (second.head, False, True)
    points = passes.qdrant.collections["devops_rag"]
    assert [point["payload"]["chunker_version"] for point in points] == [version] * 3
    assert embedder.call_count == 0


def test_a_recorded_head_with_no_chunker_version_is_indexed_again(tmp_path: Path) -> None:
    """A release before #11649 recorded the head only, and its points hold no version and no vector
    key. The next pod embeds each file once and records the version."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    first = passes.run("public")
    passes.indexer.write_project_state("owner/repo", {"head": first.head, "branch": "main"})
    for point in passes.qdrant.collections["devops_rag"]:
        del point["payload"]["chunker_version"], point["payload"]["vector_key"]
    passes.rag_dir = tmp_path / "new-pod"
    embedder = FixedVectorEngine()

    second = passes.run("public", indexer=passes.indexer_with(embedder))
    third = passes.run("public", indexer=passes.indexer_with(embedder))

    assert (second.skipped, third.skipped, embedder.call_count) == (False, True, 3)


def test_a_pass_of_an_earlier_release_skips_the_head_that_a_later_one_indexed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    passes = _Pass(tmp_path, FakeQdrantClient())
    earlier = SemanticChunker.version
    monkeypatch.setattr(SemanticChunker, "version", earlier + 1)
    passes.run("public")
    monkeypatch.setattr(SemanticChunker, "version", earlier)

    assert passes.run("public").skipped is True


_ARCHIVED = "openspec/changes/archive/2026-01-01-1-example/design.md"
_ACTIVE = "openspec/changes/2-example/design.md"
_DESIGN = "# Title\n\n## Context\nWhy.\n\n## Decisions\n### 1. One\nThis.\n\n## Rejected Alternatives\nThat.\n"


def _classes(passes: _Pass) -> dict[tuple[str, str], str]:
    """The class of each stored section, by its file and its heading."""
    payloads = [point["payload"] for point in passes.qdrant.collections["devops_rag"]]
    return {
        (p["file_path"], p["section_path"][-1]): p["doc_class"]
        for p in payloads
        if p["section_path"]
    }


def _label_reads(qdrant: FakeQdrantClient) -> list[dict[str, Any]]:
    """The filter of each request that read the stored classes."""
    return [
        named["filter_payload"]
        for operation, _, named in qdrant.calls
        if operation == "scroll_payloads" and named["keys"] == list(CONST_RAG_LABEL_PAYLOAD_FIELDS)
    ]


def _stored_by_an_earlier_release(passes: _Pass) -> dict[tuple[str, str], str]:
    """Index an archived and an active design, and give the store the labels and the record of a
    release that had one class for each file. The result is the classes of this release."""
    for path in (_ARCHIVED, _ACTIVE):
        passes.push(path, _DESIGN)
    passes.run("public")
    expected = _classes(passes)
    for point in passes.qdrant.collections["devops_rag"]:
        if point["payload"]["doc_class"] == "decision":
            point["payload"]["doc_class"] = "record"
    state = passes.state
    del state["doc_class_version"]
    passes.indexer.write_project_state("owner/repo", state)
    return expected


def test_a_pass_after_a_new_class_rule_labels_the_stored_points_and_embeds_nothing(
    tmp_path: Path,
) -> None:
    """The head did not change, and the points of the decisions hold the class of their file. One
    pass writes the class of these points only, and the next pass reads no point (#9698)."""
    qdrant = FakeQdrantClient()
    passes = _Pass(tmp_path, qdrant)
    expected = _stored_by_an_earlier_release(passes)
    before = copy.deepcopy(qdrant.collections["devops_rag"])
    passes.rag_dir = tmp_path / "new-pod"
    embedder = FixedVectorEngine()
    qdrant.calls.clear()

    second = passes.run("public", indexer=passes.indexer_with(embedder))
    writes = [call for call in qdrant.calls if call[0] in {"set_payload", "upsert_points"}]
    reads = _label_reads(qdrant)
    qdrant.calls.clear()
    third = passes.run("public", indexer=passes.indexer_with(embedder))

    decided = {key for key, doc_class in expected.items() if doc_class == "decision"}
    assert decided == {
        (_ARCHIVED, heading) for heading in ("Decisions", "1. One", "Rejected Alternatives")
    }
    assert _classes(passes) == expected
    for point in before:
        path, sections = point["payload"]["file_path"], point["payload"]["section_path"]
        if sections and (path, sections[-1]) in decided:
            point["payload"]["doc_class"] = "decision"
    assert qdrant.collections["devops_rag"] == before
    # The first write is the one of the visibility, which each pass sends.
    assert [(call[0], call[1][1]) for call in writes] == [
        ("set_payload", {"visibility": "public"}),
        ("set_payload", {"doc_class": "decision"}),
    ]
    assert (second.success, third.skipped, embedder.call_count) == (True, True, 0)
    assert reads == [{"project_name": "owner/repo"}]
    assert not [call for call in qdrant.calls if call[0] == "scroll_payloads"]


def test_a_label_write_that_stops_midway_is_repeated_by_the_next_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record of the version comes after the last write, so the next pass writes the rest."""
    monkeypatch.setattr(labels, "_BATCH_POINTS", 2)
    qdrant = _LabelsCutQdrant()
    passes = _Pass(tmp_path, qdrant)
    expected = _stored_by_an_earlier_release(passes)
    qdrant.label_writes_left = 1

    with pytest.raises(QdrantClientError, match="cut midway"):
        passes.run("public")
    after_the_cut = Counter(_classes(passes).values())
    recorded = passes.state.get("doc_class_version")
    qdrant.label_writes_left = 10
    passes.run("public")

    assert (after_the_cut["decision"], recorded) == (2, None)
    assert _classes(passes) == expected
    assert qdrant.label_writes_left == 9
    assert passes.state["doc_class_version"] == SECTION_CLASS_VERSION


def test_a_pass_at_a_new_head_labels_the_points_of_the_unchanged_files_one_time(
    tmp_path: Path,
) -> None:
    """The read takes 20 s for a large repository, so only the first pass after a new rule sends it."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    expected = _stored_by_an_earlier_release(passes)
    passes.push("f0.py", "def changed(): pass\n")
    passes.run("public")
    classes = _classes(passes)
    passes.qdrant.calls.clear()
    passes.push("f0.py", "def changed_again(): pass\n")

    passes.run("public")

    assert (classes, _classes(passes)) == (expected, expected)
    assert _label_reads(passes.qdrant) == []


def test_a_later_class_rule_labels_the_points_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The version serves each later change of the rule, also one that takes a class away."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    _stored_by_an_earlier_release(passes)
    passes.run("public")
    monkeypatch.setattr(ingest_mod, "SECTION_CLASS_VERSION", SECTION_CLASS_VERSION + 1)
    monkeypatch.setattr(labels, "section_class", lambda path, sections: "record")

    passes.run("public")

    assert set(_classes(passes).values()) == {"record"}
    assert passes.state["doc_class_version"] == SECTION_CLASS_VERSION + 1


def test_the_labels_of_another_repository_stay(tmp_path: Path) -> None:
    passes = _Pass(tmp_path, FakeQdrantClient())
    _stored_by_an_earlier_release(passes)
    points = passes.qdrant.collections["devops_rag"]
    other = [copy.deepcopy(p) for p in points if p["payload"]["file_path"] == _ARCHIVED]
    for number, point in enumerate(other):
        point["id"] = f"other-{number}"
        point["payload"]["project_name"] = "owner/other"
    points.extend(other)

    passes.run("public")

    others = [p for p in points if p["payload"]["project_name"] == "owner/other"]
    assert {p["payload"]["doc_class"] for p in others} == {"record"}


def test_a_rewrite_that_stops_midway_is_repeated_when_the_repository_flips_back(
    tmp_path: Path,
) -> None:
    """Private, then public with a rewrite that stops midway, then private again: one point holds
    `public`, and a pass at the recorded head must still hide it."""
    qdrant = _HalfWrittenQdrant()
    passes = _Pass(tmp_path, qdrant)
    passes.run("private")
    qdrant.cut = True
    with pytest.raises(QdrantClientError, match="cut midway"):
        passes.run("public")
    after_the_cut = passes.labels
    qdrant.cut = False

    third = passes.run("private")

    assert (after_the_cut, passes.labels) == ({"private", "public"}, {"private"})
    assert (third.skipped, qdrant.payload_writes) == (True, 1)


def test_a_head_that_comes_back_after_a_failed_pass_is_indexed_again(tmp_path: Path) -> None:
    """A pass for a new head stores the new points of a changed file and dies. A force-push then
    puts the old head back. The next pod must not take the older record of that head for a full
    index."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    first = passes.run("public")
    passes.push("f0.py", "def changed(): pass\n")
    passes.qdrant.fail_operation("delete_points_by_files")
    with pytest.raises(QdrantClientError, match="Simulated delete_points_by_files failure"):
        passes.run("public")
    after_the_failure = passes.texts
    passes.qdrant.recover()
    for args in (["reset", "--hard", first.head], ["push", "--force"]):
        subprocess.run(["git", *args], cwd=passes.work, check=True, capture_output=True)
    passes.rag_dir = tmp_path / "new-pod"

    again = passes.run("public")

    assert ("def changed(): pass" in after_the_failure, again.head) == (True, first.head)
    assert (again.skipped, passes.texts) == (False, {f"def f{n}(): pass" for n in range(3)})


@pytest.mark.parametrize("collection_exists", [False, True])
def test_the_points_of_a_failed_pass_get_the_visibility_of_the_next_pass(
    tmp_path: Path, collection_exists: bool
) -> None:
    """A pass stores one public point and fails. The next pass reads private, so it hides it."""
    qdrant = FakeQdrantClient()
    if collection_exists:
        qdrant.ensure_collection("devops_rag", 4)
    passes = _Pass(tmp_path, qdrant)
    failing = FixedVectorEngine(fail_after=1, batch_size=1)
    with pytest.raises(RuntimeError, match="Embedder error halfway"):
        passes.run("public", indexer=passes.indexer_with(failing))
    stored = passes.labels

    passes.run("private")

    assert (stored, passes.labels) == ({"public"}, {"private"})


def test_an_index_run_with_another_visibility_makes_the_next_pass_rewrite_the_points(
    tmp_path: Path,
) -> None:
    """`devops ai rag index` can store public points of a private repository, also while a pass
    of that repository runs."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("private")
    passes.push("f0.py", "def changed(): pass\n")
    passes.indexer.index_workspace(passes.work, project="owner/repo", visibility="public")
    between = passes.labels

    passes.run("private")

    assert (between, passes.labels) == ({"private", "public"}, {"private"})


def test_public_points_that_an_index_run_stores_during_a_pass_are_hidden_by_the_next_pass(
    tmp_path: Path,
) -> None:
    """The index run stores its points after the rewrite of the pass, so that pass ends with a
    public point. The next pass hides it, also when it skips the index at the same head."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("private")
    passes.push("f0.py", "def changed(): pass\n")
    local = tmp_path / "local"
    local.mkdir()
    (local / "f3.py").write_text("def f3(): pass\n", encoding="utf-8")

    class _IndexRunDuringThePass(FixedVectorEngine):
        def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
            passes.indexer.index_workspace(local, project="owner/repo", visibility="public")
            return super()._dispatch_embed(prefixed_miss)

    during = passes.run("private", indexer=passes.indexer_with(_IndexRunDuringThePass()))
    after_the_pass = passes.labels

    following = passes.run("private")

    assert (during.skipped, after_the_pass) == (False, {"private", "public"})
    assert (following.skipped, passes.labels) == (True, {"private"})


def test_points_with_no_recorded_state_get_one_visibility_rewrite_and_no_new_embedding(
    tmp_path: Path,
) -> None:
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.qdrant.collection_metadata.clear()
    embedder = FixedVectorEngine()

    second = passes.run("private", indexer=passes.indexer_with(embedder))
    rewritten = passes.qdrant.payload_writes
    third = passes.run("private")

    assert (second.skipped, rewritten, embedder.call_count) == (False, 3, 0)
    assert (third.skipped, passes.qdrant.payload_writes, passes.labels) == (True, 0, {"private"})


def test_a_removed_repository_that_comes_back_at_the_same_head_is_indexed_again(
    tmp_path: Path,
) -> None:
    """The cleanup removes the record with the points. A recorded head with no point would make
    each later pass skip the repository."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.indexer.write_project_state("owner/kept", {"head": "abc"})

    cleanup_removed_repos(passes.rag_dir, {"owner/kept"}, passes.indexer)
    removed = (passes.state, passes.indexer.read_project_state("owner/kept"))
    again = passes.run("public")

    assert (removed, again.skipped, passes.labels) == (({}, {"head": "abc"}), False, {"public"})


def test_a_pass_in_a_new_data_folder_refills_a_project_whose_points_are_gone(
    tmp_path: Path,
) -> None:
    """The recorded head stays when the points of a project go, and a new pod has no counts file."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.qdrant.collections["devops_rag"].clear()
    passes.rag_dir = tmp_path / "new-pod"

    again = passes.run("public")

    assert (again.skipped, passes.labels) == (False, {"public"})


def test_a_refill_that_fails_records_no_head(tmp_path: Path) -> None:
    """The purge of a project that lost its points removes its record too. With the old head in
    the record, the next pass would find one point, take the project for intact and skip it."""
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.qdrant.collections["devops_rag"].clear()
    failing = FixedVectorEngine(fail_after=1, batch_size=1)
    with pytest.raises(RuntimeError, match="Embedder error halfway"):
        passes.run("public", indexer=passes.indexer_with(failing))
    after_the_failure = passes.state

    again = passes.run("public")

    assert (after_the_failure, again.skipped, passes.files) == ({}, False, set(_THREE_FILES))


def test_the_cleanup_removes_the_record_of_a_repository_with_no_point(tmp_path: Path) -> None:
    passes = _Pass(tmp_path, FakeQdrantClient())
    passes.run("public")
    passes.qdrant.collections["devops_rag"].clear()

    cleanup_removed_repos(passes.rag_dir, {"owner/kept"}, passes.indexer)

    assert passes.state == {}
