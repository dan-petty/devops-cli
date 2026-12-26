"""`devops ai rag ingest` names each repository and the row `rag_ingest` in the GitHub request
counter (#11663).

`run_ingest_pass` enters `request_scope(repo=<repository>, row="rag_ingest")` in the pass of each
repository, so each GitHub read of that repository counts under it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

from devops_cli.ai.rag.embeddings import EmbeddingsEngine
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.ingest import run_ingest_pass
from devops_cli.config.settings import AIConfig, Settings
from devops_cli.github.request_scope import request_labels
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPOS = ("owner/one", "other/two")


class _FixedVectorEngine(EmbeddingsEngine):
    """An engine whose model answers every text with the same unit vector."""

    def __init__(self) -> None:
        super().__init__(AIConfig(provider="custom", ollama_urls=[]), valkey_client=None)
        self.batch_size = 32
        self.model = "test-model"

    @property
    def dimension(self) -> int:
        return 4

    def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in prefixed_miss]


def test_the_rag_ingest_names_the_repository_and_row(tmp_path: Path) -> None:
    settings = Settings.model_validate(
        {
            "service": {"repos": list(REPOS)},
            "data": {"rag_dir": str(tmp_path)},
            "qdrant": {"url": "http://localhost:6333"},
        }
    )
    seen: list[dict[str, str]] = []

    def git_runner(cmd: list[str], **kwargs: Any) -> Any:
        return subprocess.CompletedProcess(cmd, 0, stdout="ref: refs/heads/main\tHEAD\n", stderr="")

    def gh_runner(cmd: list[str], **kwargs: Any) -> Any:
        seen.append(request_labels())
        return subprocess.CompletedProcess(cmd, 0, stdout='{"private": false}', stderr="")

    indexer = WorkspaceIndexer(
        qdrant=cast(Any, FakeQdrantClient()),
        embedder=_FixedVectorEngine(),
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

    assert seen
    assert {labels["row"] for labels in seen} == {"rag_ingest"}
    assert {labels["repo"] for labels in seen} == set(REPOS)
    first_one = next(i for i, labels in enumerate(seen) if labels["repo"] == REPOS[0])
    first_two = next(i for i, labels in enumerate(seen) if labels["repo"] == REPOS[1])
    assert first_one < first_two
