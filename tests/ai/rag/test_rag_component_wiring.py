"""One public function builds the Qdrant client, the embedder and the collection name (#1329).

Qdrant and the embedder come from their seams, so each test installs the fake of the edge and
no test patches a devops_cli name.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag import embeddings
from devops_cli.ai.rag.indexer import RagComponents, rag_collection_name, resolve_rag_components
from devops_cli.ai.rag.ingest import _build_default_indexer, ingest_repository
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions import ConfigurationError

pytestmark = pytest.mark.usefixtures("keyring_store")

_CONFIGURED_QDRANT = "qdrant:\n  url: http://localhost:6333\n"


def _unconfigure_qdrant(config: Path) -> None:
    """Remove the address of Qdrant from the config file of the test."""
    config.write_text(config.read_text(encoding="utf-8").replace(_CONFIGURED_QDRANT, ""))


def test_the_components_are_the_clients_of_the_seams(qdrant: Any, embedder: Any) -> None:
    components = resolve_rag_components()

    assert isinstance(components, RagComponents)
    assert (components.qdrant is qdrant, components.embedder is embedder) == (True, True)


def test_the_collection_takes_the_default_prefix(qdrant: Any, embedder: Any) -> None:
    components = resolve_rag_components()

    assert (components.collection, rag_collection_name()) == ("devops_rag", "devops_rag")


def test_the_collection_takes_the_configured_prefix(
    qdrant: Any, embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_QDRANT_COLLECTION_PREFIX", "team")

    components = resolve_rag_components()

    assert (components.collection, rag_collection_name()) == ("team_rag", "team_rag")


def test_an_empty_prefix_gives_the_default_name(qdrant: Any, embedder: Any) -> None:
    settings = load_settings()
    settings.qdrant.collection_prefix = ""

    components = resolve_rag_components(settings)

    assert (components.collection, rag_collection_name(settings)) == ("devops_rag", "devops_rag")


def test_the_components_follow_the_settings_that_the_caller_gives(
    embedder: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The client has the address and the timeout of the given settings, not the loaded ones."""
    monkeypatch.setenv("DEVOPS_CLI_QDRANT_COLLECTION_PREFIX", "loaded")
    given = Settings.model_validate(
        {"qdrant": {"url": "http://127.0.0.1:6334", "collection_prefix": "given", "timeout": 42}}
    )

    components = resolve_rag_components(given)

    assert (
        components.qdrant.base_url,
        components.qdrant.timeout,
        components.collection,
    ) == ("http://127.0.0.1:6334", 42.0, "given_rag")


def test_a_missing_qdrant_address_names_the_setting(
    embedder: Any, isolate_devops_cli_config: Path
) -> None:
    _unconfigure_qdrant(isolate_devops_cli_config)

    with pytest.raises(ConfigurationError) as refused:
        resolve_rag_components()

    assert (str(refused.value), refused.value.details.get("key")) == (
        "No Qdrant vector store URL configured. Run: devops config set qdrant.url <url>",
        "qdrant.url",
    )


def test_the_manual_index_engine_keeps_the_default_of_no_rate_limit_wait(qdrant: Any) -> None:
    """`devops ai rag index` resolves the components with no wait, as the issue asks (#11560)."""
    components = resolve_rag_components()

    assert components.embedder.wait_for_rate_limit is False


def test_the_resolved_engine_waits_when_the_caller_asks_for_it(qdrant: Any) -> None:
    components = resolve_rag_components(wait_for_rate_limit=True)

    assert components.embedder.wait_for_rate_limit is True


def test_the_default_indexer_of_the_ingest_pass_waits_for_the_rate_limit(
    qdrant: Any, tmp_path: Path
) -> None:
    indexer = _build_default_indexer(load_settings(), tmp_path / "rag")

    assert indexer.embedder.wait_for_rate_limit is True


def test_the_repository_ingest_resolves_an_engine_that_waits_for_the_rate_limit(
    qdrant: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[Any] = []
    create = embeddings.create_embedder

    def record(*args: Any, **kwargs: Any) -> Any:
        engine = create(*args, **kwargs)
        built.append((engine, kwargs.get("wait_for_rate_limit")))
        return engine

    monkeypatch.setattr(embeddings, "create_embedder", record)

    def git_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    ingest_repository(
        "owner/repo",
        data_dir=tmp_path / "rag",
        git_runner=git_runner,
        visibility="private",
    )

    assert [(engine.wait_for_rate_limit, asked) for engine, asked in built] == [(True, True)]
