"""Tests for `devops research measure` CLI command (#4015)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import time_machine

from devops_cli.ai.page_text import PageText
from devops_cli.ai.research.store import ResearchStore
from devops_cli.ai.web_search import SearchHit
from tests.support.fakes.github import GitHubApiFake, github_json

pytestmark = pytest.mark.usefixtures("keyring_store")

_NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_measure_dry_run_prints_plan_without_network(
    cli: Callable[..., Any],
    github_api: GitHubApiFake,
    pin_github_session: str,
) -> None:
    result = cli(
        "research",
        "measure",
        "--issue",
        "3877",
        "--repo",
        "dan-petty/devops-cli",
        "--dry-run",
        "--json",
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["dry_run"] is True
    assert any("issues/3877/comments" in req["target"] for req in payload["requests"])
    assert github_api.requested == []


@time_machine.travel(_NOW, tick=False)
def test_measure_cli_reports_hit_rate_and_cost_per_question_with_fakes(
    cli: Callable[..., Any],
    config: Callable[..., Path],
    github_api: GitHubApiFake,
    pin_github_session: str,
    qdrant: Any,
    embedder: Any,
) -> None:
    """`devops research measure` runs `measure_research` over recorded issue questions and outputs
    hit rate and cost per question for both modes with zero network calls (#4015)."""
    config(qdrant={"url": "http://localhost:6333"})
    store = ResearchStore(qdrant, embedder)
    store.upsert(
        PageText(
            text="Cached Qdrant answer",
            source_url="https://example.com/qdrant",
            fetched_at=_NOW,
            truncated=False,
        ),
        "How does Qdrant handle JWT RBAC?",
    )

    recent_iso = (_NOW - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    comments_url = (
        "https://api.github.com/repos/dan-petty/devops-cli/issues/3877/comments?per_page=100"
    )
    comments_body = [
        {
            "id": 1,
            "body": "How does Qdrant handle JWT RBAC?\nWhat is the latest Ruff release?",
            "created_at": recent_iso,
            "updated_at": recent_iso,
            "user": {"login": "dan-petty"},
        }
    ]
    github_api.route("GET", comments_url, github_json(comments_body), github_json(comments_body))

    fetched_page = PageText(
        text="Ruff release page",
        source_url="https://example.com/ruff",
        fetched_at=_NOW,
        truncated=False,
    )
    fake_hits = [
        SearchHit(
            url="https://example.com/ruff",
            title="Ruff",
            snippet="snippet",
            provider="searxng",
        )
    ]

    with (
        patch("devops_cli.commands.research.web_search", return_value=fake_hits),
        patch("devops_cli.roadmap.page_fetch.PageFetch.page_of", return_value=fetched_page),
    ):
        json_res = cli(
            "research",
            "measure",
            "--issue",
            "3877",
            "--repo",
            "dan-petty/devops-cli",
            "--json",
        )
        table_res = cli(
            "research",
            "measure",
            "--issue",
            "3877",
            "--repo",
            "dan-petty/devops-cli",
        )

    assert json_res.exit_code == 0, json_res.output
    data = json.loads(json_res.output)
    assert data["total_questions"] == 2
    assert data["candidate_hit_rate"] == 1.0
    assert data["baseline_hit_rate"] == 1.0
    assert "candidate_requests_per_question" in data
    assert "baseline_requests_per_question" in data

    assert table_res.exit_code == 0, table_res.output
    assert "Hit rate" in table_res.output
    assert "Cost per question" in table_res.output
