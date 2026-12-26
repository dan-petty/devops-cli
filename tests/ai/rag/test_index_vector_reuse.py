"""An index run embeds only the text whose vector the store does not hold (#11693)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_PROJECT = "example/app"
_COLLECTION = "test_rag"


def _functions(name: str, *values: int) -> str:
    """The text of a module with one function, and so one chunk, for each value."""
    return "\n\n".join(f"def {name}_{n}():\n    return {value}\n" for n, value in enumerate(values))


def _write(repo: Path, name: str, *values: int, before: str = "") -> None:
    repo.mkdir(exist_ok=True)
    (repo / f"{name}.py").write_text(before + _functions(name, *values), encoding="utf-8")


def _run(
    cache_dir: Path, qdrant: Any, embedder: Any, repo: Path, *, project: str = _PROJECT, **run: Any
) -> dict[str, Any]:
    """One run of a new pod, which has no cache file."""
    indexer = WorkspaceIndexer(
        qdrant=qdrant, embedder=embedder, collection=_COLLECTION, cache_dir=cache_dir
    )
    return indexer.index_workspace(repo, project=project, visibility="public", **run)


def _release_next_version(monkeypatch: pytest.MonkeyPatch) -> int:
    version = SemanticChunker.version + 1
    monkeypatch.setattr(SemanticChunker, "version", version)
    return version


def _requests_since(embedder: Any, start: int) -> list[list[str]]:
    return [texts for texts, _ in embedder.calls[start:]]


def _points(qdrant: Any) -> dict[str, dict[str, Any]]:
    """Each point by its id, with no time of the write."""
    return {
        point["id"]: {
            "vector": point["vector"],
            "payload": {k: v for k, v in point["payload"].items() if k != "indexed_at"},
        }
        for point in qdrant.collections[_COLLECTION]
    }


def test_a_new_version_and_one_changed_chunk_embed_one_chunk(
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
) -> None:
    """The span of each run counts the chunks that took a stored vector."""
    repo = tmp_path / "repo"
    _write(repo, "a", 1, 2, 3)
    _write(repo, "b", 4, 5)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    version = _release_next_version(monkeypatch)
    _write(repo, "a", 1, 20, 3)
    requests = len(embedder.calls)

    second = _run(tmp_path / "pod-2", qdrant, embedder, repo)

    assert _requests_since(embedder, requests) == [["def a_1():\n    return 20"]]
    assert (second["indexed_files"], second["total_chunks"]) == (2, 5)
    runs = [span for span in otlp.spans if span.name == "ai.rag.index_workspace"]
    assert [span.attributes["rag.reused_vectors"] for span in runs] == ["0", "4"]
    assert {p["payload"]["chunker_version"] for p in qdrant.collections[_COLLECTION]} == {version}


def test_a_reused_vector_is_in_the_point_that_a_new_store_gets(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A line above the functions moves them, so each chunk has another id, line and file hash."""
    repo = tmp_path / "repo"
    _write(repo, "a", 1, 2)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    _release_next_version(monkeypatch)
    _write(repo, "a", 1, 2, before="LIMIT = 3\n\n\n")
    requests = len(embedder.calls)

    _run(tmp_path / "pod-2", qdrant, embedder, repo)

    new_store = FakeQdrantClient()
    _run(tmp_path / "pod-3", new_store, FakeEmbedder(), repo)
    assert _requests_since(embedder, requests) == [["LIMIT = 3"]]
    assert _points(qdrant) == _points(new_store)


def test_a_new_version_that_changes_only_a_section_path_embeds_nothing(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The points of version 2 hold no section path for the pieces of a split section (#11700)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "guide.md").write_text(
        "# Guide\n\n## Long\n\n" + "".join(f"Line {n} {'word ' * 90}\n" for n in range(120)),
        encoding="utf-8",
    )
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    for point in qdrant.collections[_COLLECTION]:
        point["payload"]["section_path"] = []
    _release_next_version(monkeypatch)
    requests = len(embedder.calls)

    _run(tmp_path / "pod-2", qdrant, embedder, repo)

    assert _requests_since(embedder, requests) == []
    paths = [point["payload"]["section_path"] for point in qdrant.collections[_COLLECTION]]
    assert paths == [["Guide"], *[["Guide", "Long"]] * (len(paths) - 1)]
    assert len(paths) > 2


def _of_another_model(point: dict[str, Any]) -> None:
    other = FakeEmbedder()
    other.model = "another-model"
    point["payload"]["vector_key"] = other.vector_key(point["payload"]["content"])


def _of_another_provider(point: dict[str, Any]) -> None:
    other = FakeEmbedder()
    other.provider = "another-provider"
    point["payload"]["vector_key"] = other.vector_key(point["payload"]["content"])


def _of_an_earlier_release(point: dict[str, Any]) -> None:
    del point["payload"]["vector_key"]


@pytest.mark.parametrize(
    "written_by", [_of_another_model, _of_another_provider, _of_an_earlier_release]
)
def test_a_vector_that_the_payload_does_not_prove_is_embedded_again(
    tmp_path: Path,
    qdrant: Any,
    embedder: Any,
    monkeypatch: pytest.MonkeyPatch,
    written_by: Callable[[dict[str, Any]], None],
) -> None:
    repo = tmp_path / "repo"
    _write(repo, "a", 1, 2)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    for point in qdrant.collections[_COLLECTION]:
        written_by(point)
    requests = len(embedder.calls)

    for run in range(2):
        _release_next_version(monkeypatch)
        _run(tmp_path / f"run-{run}", qdrant, embedder, repo)

    assert _requests_since(embedder, requests) == [
        ["def a_0():\n    return 1", "def a_1():\n    return 2"]
    ]


def test_a_vector_of_another_project_is_not_reused(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    _write(repo, "a", 1)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    _run(tmp_path / "pod-2", qdrant, embedder, repo, project="example/fork")
    for point in qdrant.collections[_COLLECTION]:
        if point["payload"]["project_name"] == _PROJECT:
            _of_an_earlier_release(point)
    _release_next_version(monkeypatch)
    requests = len(embedder.calls)

    _run(tmp_path / "pod-3", qdrant, embedder, repo)

    assert _requests_since(embedder, requests) == [["def a_0():\n    return 1"]]


def test_a_forced_run_embeds_each_chunk(tmp_path: Path, qdrant: Any, embedder: Any) -> None:
    repo = tmp_path / "repo"
    _write(repo, "a", 1, 2)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    requests = len(embedder.calls)

    _run(tmp_path / "pod-2", qdrant, embedder, repo, force=True)

    assert [len(texts) for texts in _requests_since(embedder, requests)] == [2]
    assert "scroll_vectors" not in [call[0] for call in qdrant.calls]


def test_a_lookup_reads_only_the_vectors_of_its_batch(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file can have thousands of chunks, so each batch reads one page and not the whole file.
    The key has no index, so the lookup names the files of the batch, whose index finds them."""
    repo = tmp_path / "repo"
    _write(repo, "a", 1, 2, 3, 4)
    _write(repo, "b", 5, 6)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    _release_next_version(monkeypatch)
    embedder.batch_size = 2
    calls = len(qdrant.calls)

    _run(tmp_path / "pod-2", qdrant, embedder, repo)

    pages = [call[2] for call in qdrant.calls[calls:] if call[0] == "scroll_vectors"]
    assert [
        (page["page_size"], page["filter_payload"]["match_any"]["file_path"]) for page in pages
    ] == [(2, ["a.py"]), (2, ["a.py"]), (2, ["b.py"])]


@pytest.mark.parametrize("next_cache", ["pod-2", "pod-3"])
def test_a_refused_text_does_not_stop_the_reuse_in_its_batch(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch, next_cache: str
) -> None:
    """A run skips the changed chunk of `b`, stores the others of its batch, and leaves `b` to
    the next run, which embeds that chunk only, with the cache file of this run or with none."""
    repo = tmp_path / "repo"
    _write(repo, "a", 1)
    _write(repo, "b", 2, 3)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    version = _release_next_version(monkeypatch)
    _write(repo, "b", 2, 30)
    embedder.fail_next(EmbeddingsError("the text is too long", status=400))

    with pytest.raises(EmbeddingsError) as skipped:
        _run(tmp_path / "pod-2", qdrant, embedder, repo)
    stored = [
        (p["payload"]["file_path"], p["payload"]["chunker_version"], p["payload"]["content"][-1:])
        for p in qdrant.collections[_COLLECTION]
    ]
    requests = len(embedder.calls)
    third = _run(tmp_path / next_cache, qdrant, embedder, repo)

    assert skipped.value.details["skipped_files"] == ["b.py"]
    assert sorted(stored) == [
        ("a.py", version, "1"),
        ("b.py", version - 1, "3"),
        ("b.py", version, "2"),
    ]
    assert _requests_since(embedder, requests) == [["def b_1():\n    return 30"]]
    assert (third["indexed_files"], third["skipped_files"]) == (1, 1)


def test_a_file_with_a_refused_chunk_keeps_its_old_points_until_that_chunk_is_stored(
    tmp_path: Path, qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refused chunk has other lines than the old one, and so another id. A search still finds
    the old text, because the store does not hold the new one yet."""
    repo = tmp_path / "repo"
    _write(repo, "b", 2, 3)
    _run(tmp_path / "pod-1", qdrant, embedder, repo)
    _release_next_version(monkeypatch)
    old, new = "def b_1():\n    return 3", "def b_1():\n    value = 30\n    return value"
    (repo / "b.py").write_text(f"{_functions('b', 2)}\n\n{new}\n", encoding="utf-8")

    def contents() -> set[str]:
        return {p["payload"]["content"] for p in qdrant.collections[_COLLECTION]}

    embedder.fail_next(EmbeddingsError("the text is too long", status=400))
    with pytest.raises(EmbeddingsError, match="the text is too long"):
        _run(tmp_path / "pod-2", qdrant, embedder, repo)
    after_the_refusal = contents()
    _run(tmp_path / "pod-3", qdrant, embedder, repo)

    unchanged = "def b_0():\n    return 2"
    assert after_the_refusal == {unchanged, old}
    assert contents() == {unchanged, new}
