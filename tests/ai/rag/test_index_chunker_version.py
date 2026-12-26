"""An index run chunks an unchanged file again when an older version of the chunker made its stored
points, and the file stays searchable while the run replaces them (#11649)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.config.constants import CONST_INDEX_CACHE_FILENAME
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_PROJECT = "example/app"

# The token limit of a line window of two releases, which split the constants of a file at other
# lines and give its function the same chunk id.
_BEFORE = 40
_AFTER = 2400


def _module(name: str) -> str:
    constants = "".join(f"{name.upper()}_{n} = {n}\n" for n in range(30))
    return f"def {name}():\n    return 1\n\n\n{constants}"


def _repo(tmp_path: Path, *names: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in names:
        (repo / f"{name}.py").write_text(_module(name), encoding="utf-8")
    return repo


def _indexer(cache_dir: Path, qdrant: Any, embedder: Any, window: int) -> WorkspaceIndexer:
    return WorkspaceIndexer(
        qdrant=qdrant,
        embedder=embedder,
        collection="test_rag",
        cache_dir=cache_dir,
        chunk_size=window,
        chunk_overlap=0,
    )


def _run(indexer: WorkspaceIndexer, repo: Path) -> dict[str, Any]:
    return indexer.index_workspace(repo, project=_PROJECT, visibility="public")


def _release_next_version(monkeypatch: pytest.MonkeyPatch) -> int:
    version = SemanticChunker.version + 1
    monkeypatch.setattr(SemanticChunker, "version", version)
    return version


def _chunk_ids(indexer: WorkspaceIndexer, repo: Path, name: str) -> set[str]:
    chunks = indexer.chunker.chunk_file(
        repo / name, relative_to=repo.resolve(), project_name=_PROJECT
    )
    return {chunk.id for chunk in chunks}


def _points(qdrant: Any, name: str) -> list[dict[str, Any]]:
    return [p for p in qdrant.collections["test_rag"] if p["payload"]["file_path"] == name]


def _stored_ids(qdrant: Any, name: str) -> set[str]:
    return {point["id"] for point in _points(qdrant, name)}


def _embedded_since(embedder: Any, start: int) -> list[str]:
    return [text for texts, _ in embedder.calls[start:] for text in texts]


def _forget_versions(qdrant: Any, cache_dir: Path) -> None:
    """Leave the points and the cache file as a release with no chunker version wrote them."""
    for point in qdrant.collections["test_rag"]:
        del point["payload"]["chunker_version"], point["payload"]["vector_key"]
    _forget_cached_versions(qdrant, cache_dir)


def _forget_cached_versions(qdrant: Any, cache_dir: Path) -> None:
    hashes = {
        f"{_PROJECT}:{point['payload']['file_path']}": point["payload"]["file_hash"]
        for point in qdrant.collections["test_rag"]
    }
    (cache_dir / CONST_INDEX_CACHE_FILENAME).write_text(json.dumps(hashes), encoding="utf-8")


@pytest.mark.parametrize("second_cache", ["pod-1", "pod-2"])
def test_a_new_chunker_version_replaces_the_points_of_an_unchanged_file(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch, second_cache: str
) -> None:
    """With the cache file of the first run, as on a workstation, and with none, as in a pod."""
    repo = _repo(tmp_path, "a")
    _run(_indexer(tmp_path / "pod-1", qdrant, embedder, _BEFORE), repo)
    before = _stored_ids(qdrant, "a.py")
    version = _release_next_version(monkeypatch)
    indexer = _indexer(tmp_path / second_cache, qdrant, embedder, _AFTER)

    second = _run(indexer, repo)

    after = _chunk_ids(indexer, repo, "a.py")
    assert (len(before & after) > 0, len(before - after) > 0) == (True, True)
    assert (second["indexed_files"], _stored_ids(qdrant, "a.py")) == (1, after)
    assert {p["payload"]["chunker_version"] for p in _points(qdrant, "a.py")} == {version}


class _SearchedQdrant(FakeQdrantClient):
    """A store that a search reads after each write, and that records the files it finds."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[tuple[str, set[str]]] = []

    def _search_after(self, write: str) -> None:
        hits = self.search_points("test_rag", [1.0, 0.0, 0.0, 0.0], limit=100)
        self.found.append((write, {hit["payload"]["file_path"] for hit in hits}))

    def upsert_points(self, *args: Any, **kwargs: Any) -> int:
        count = super().upsert_points(*args, **kwargs)
        self._search_after("upsert")
        return count

    def delete_points_by_files(self, *args: Any, **kwargs: Any) -> bool:
        done = super().delete_points_by_files(*args, **kwargs)
        self._search_after("delete")
        return done


def test_a_search_finds_a_file_after_each_write_that_replaces_its_points(
    tmp_path: Path, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path, "a")
    qdrant = _SearchedQdrant()
    _run(_indexer(tmp_path / "pod-1", qdrant, embedder, _BEFORE), repo)
    qdrant.found.clear()
    _release_next_version(monkeypatch)
    embedder.batch_size = 1

    _run(_indexer(tmp_path / "pod-2", qdrant, embedder, _AFTER), repo)

    assert qdrant.found == [("upsert", {"a.py"}), ("upsert", {"a.py"}), ("delete", {"a.py"})]


def test_a_run_that_stopped_after_the_first_file_goes_on_with_the_second(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path, "a", "b")
    _run(_indexer(tmp_path / "pod-1", qdrant, embedder, _BEFORE), repo)
    b_before = _stored_ids(qdrant, "b.py")
    _release_next_version(monkeypatch)
    embedder.batch_size = 2  # The chunks of one file after the change.

    def stop_at_b(texts: list[str], is_query: bool) -> None:
        if any("B_0" in text for text in texts):
            raise EmbeddingsError("the pod reached its deadline")

    embedder.before_embed = stop_at_b
    with pytest.raises(EmbeddingsError, match="the pod reached its deadline"):
        _run(_indexer(tmp_path / "pod-2", qdrant, embedder, _AFTER), repo)
    b_after_the_stop = _stored_ids(qdrant, "b.py")
    embedder.before_embed = None
    embedded = len(embedder.calls)
    indexer = _indexer(tmp_path / "pod-3", qdrant, embedder, _AFTER)

    third = _run(indexer, repo)

    texts = _embedded_since(embedder, embedded)
    assert b_after_the_stop == b_before
    # The function of `b` is the same chunk as before, so it takes the vector of the store.
    assert (third["indexed_files"], [text[:7] for text in texts]) == (1, ["B_0 = 0"])
    assert _stored_ids(qdrant, "b.py") == _chunk_ids(indexer, repo, "b.py")


def test_points_with_no_chunker_version_are_embedded_once_then_skipped(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """A release before #11649 wrote no version, and its chunks are not known, so they are old."""
    repo = _repo(tmp_path, "a")
    cache = tmp_path / "workstation"
    _run(_indexer(cache, qdrant, embedder, _AFTER), repo)
    _forget_versions(qdrant, cache)

    second = _run(_indexer(cache, qdrant, embedder, _AFTER), repo)
    third = _run(_indexer(tmp_path / "pod", qdrant, embedder, _AFTER), repo)

    assert (second["indexed_files"], third["indexed_files"]) == (1, 0)


def test_a_cache_file_with_no_version_reads_the_version_from_the_store(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    """A workstation updates after a pod indexed the same files: it embeds none of them again."""
    repo = _repo(tmp_path, "a")
    cache = tmp_path / "workstation"
    _run(_indexer(cache, qdrant, embedder, _AFTER), repo)
    _forget_cached_versions(qdrant, cache)
    embedded = len(embedder.calls)

    second = _run(_indexer(cache, qdrant, embedder, _AFTER), repo)

    assert (second["skipped_files"], _embedded_since(embedder, embedded)) == (1, [])


def test_two_releases_do_not_index_one_file_back_and_forth(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The points of a later version are current for an earlier one, so only an update embeds."""
    repo = _repo(tmp_path, "a")
    earlier = SemanticChunker.version
    later = _release_next_version(monkeypatch)
    _run(_indexer(tmp_path / "pod", qdrant, embedder, _AFTER), repo)
    stored = _stored_ids(qdrant, "a.py")
    embedded = len(embedder.calls)

    runs = []
    for run, version in enumerate((earlier, later, earlier, later)):
        monkeypatch.setattr(SemanticChunker, "version", version)
        window = _BEFORE if version == earlier else _AFTER
        runs.append(_run(_indexer(tmp_path / f"run-{run}", qdrant, embedder, window), repo))

    assert [run["skipped_files"] for run in runs] == [1, 1, 1, 1]
    assert (_embedded_since(embedder, embedded), _stored_ids(qdrant, "a.py")) == ([], stored)


def test_a_file_with_no_chunk_left_keeps_no_point(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    repo = _repo(tmp_path, "a", "b")
    _run(_indexer(tmp_path / "pod-1", qdrant, embedder, _AFTER), repo)
    (repo / "a.py").write_text("\n", encoding="utf-8")

    _run(_indexer(tmp_path / "pod-2", qdrant, embedder, _AFTER), repo)

    assert (_stored_ids(qdrant, "a.py"), len(_stored_ids(qdrant, "b.py"))) == (set(), 2)
