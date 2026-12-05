"""Tests for `devops research ingest` CLI command (#3913)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.research.sources import SOURCES_FILE
from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def _write_sources(repo: Path, url: str) -> None:
    sources_path = repo / SOURCES_FILE
    sources_path.parent.mkdir(parents=True, exist_ok=True)
    sources_path.write_text(
        '[[sources]]\nid = "notice:kubernetes-cve-feed"\nkind = "json_feed"\n'
        f'url = "{url}"\nlicence = "CC-BY-4.0"\n',
        encoding="utf-8",
    )


def test_ingest_dry_run_reports_planned_sources_without_fetching(
    cli: Callable[..., Any], web: WebFake, tmp_path: Path
) -> None:
    feed_url = "https://k8s.io/docs/reference/issues-security/official-cve-feed/index.json"
    _write_sources(tmp_path, feed_url)

    result = cli("research", "ingest", "--root", tmp_path, "--dry-run", "--json")

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert [req["target"] for req in payload["requests"]] == [feed_url]
    assert web.requested == []


def test_ingest_cli_upserts_json_feed_into_research_store(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    web: WebFake,
    qdrant: Any,
    embedder: Any,
    tmp_path: Path,
) -> None:
    feed_url = "https://k8s.io/docs/reference/issues-security/official-cve-feed/index.json"
    _write_sources(tmp_path, feed_url)
    config(qdrant={"url": "http://localhost:6333"})
    web.respond(
        "GET",
        feed_url,
        200,
        {
            "version": "https://jsonfeed.org/version/1.1",
            "items": [
                {
                    "id": "CVE-2026-9999",
                    "url": "https://k8s.io/cve/CVE-2026-9999",
                    "title": "CVE-2026-9999",
                    "content_text": "Patch cluster.",
                }
            ],
        },
    )

    result = cli("research", "ingest", "--root", tmp_path, "--json")

    report = json.loads(result.output)
    assert (result.exit_code, report["total_points"], report["failures"]) == (0, 1, 0)
    assert len(qdrant.collections.get("devops_research", [])) == 1
    assert len(embedder.calls) >= 1


def test_ingest_cli_exits_1_when_a_source_fails_or_is_invalid(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    web: WebFake,
    qdrant: Any,
    embedder: Any,
    tmp_path: Path,
) -> None:
    feed_url = "https://k8s.io/docs/reference/issues-security/official-cve-feed/index.json"
    _write_sources(tmp_path, feed_url)
    config(qdrant={"url": "http://localhost:6333"})
    web.respond("GET", feed_url, 503, {})

    result = cli("research", "ingest", "--root", tmp_path)

    assert result.exit_code == 1
    assert "failed" in result.output


def test_ingest_cli_table_dry_run_and_missing_sources_exit_1(
    cli: Callable[..., Any], web: WebFake, tmp_path: Path
) -> None:
    missing = cli("research", "ingest", "--root", tmp_path, "--dry-run")
    assert missing.exit_code == 1

    feed_url = "https://k8s.io/docs/reference/issues-security/official-cve-feed/index.json"
    _write_sources(tmp_path, feed_url)
    dry = cli("research", "ingest", "--root", tmp_path, "--dry-run")
    assert (
        dry.exit_code,
        "Plan for research ingest" in dry.output,
        "official-cve-feed/index.json" in dry.output,
        web.requested,
    ) == (0, True, True, [])


def test_ingest_cli_table_mode_succeeds(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    web: WebFake,
    qdrant: Any,
    embedder: Any,
    tmp_path: Path,
) -> None:
    _ = qdrant, embedder
    feed_url = "https://k8s.io/docs/reference/issues-security/official-cve-feed/index.json"
    _write_sources(tmp_path, feed_url)
    config(qdrant={"url": "http://localhost:6333"})
    web.respond(
        "GET",
        feed_url,
        200,
        {"items": [{"id": "CVE-1", "content_text": "Apply patch."}]},
    )

    result = cli("research", "ingest", "--root", tmp_path)

    assert (result.exit_code, "1 points upserted" in result.output) == (0, True)
