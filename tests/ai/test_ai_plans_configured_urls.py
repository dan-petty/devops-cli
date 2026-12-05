"""Dry-run AI plan builders resolve configured endpoints and emit setting placeholders (#5395)."""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.ai_plans import (
    plan_ai_agents,
    plan_ai_analyze_path,
    plan_ai_ask_jev,
    plan_ai_benchmark,
    plan_ai_chat,
    plan_ai_gateway_model_info,
    plan_ai_gateway_status,
    plan_ai_gateway_tune,
    plan_ai_models,
    plan_ai_prewarm,
    plan_ai_rag_clear,
    plan_ai_rag_drift,
    plan_ai_rag_index,
    plan_ai_rag_index_kb,
    plan_ai_rag_ingest,
    plan_ai_rag_query,
    plan_ai_rag_status,
    plan_ai_test,
)


def test_resolve_ai_plan_base_returns_placeholders_when_unset(
    config: Callable[..., Path],
) -> None:
    """resolve_ai_plan_base returns setting placeholders when required URLs are unset."""
    from devops_cli.ai.endpoints import resolve_ai_plan_base

    config(ai={"provider": "ollama", "ollama_urls": []})
    assert resolve_ai_plan_base() == ("ollama", "<ai.ollama_urls>")

    config(ai={"provider": "gateway", "gateway_url": None})
    assert resolve_ai_plan_base() == ("gateway", "<ai.gateway_url>")


def test_ollama_unset_plans_emit_placeholder_without_localhost(
    config: Callable[..., Path],
) -> None:
    """AI plans emit `<ai.ollama_urls>` placeholders instead of localhost when ollama_urls is empty."""
    config(ai={"provider": "ollama", "ollama_urls": []})

    assert plan_ai_chat()[0].target == "<ai.ollama_urls>/api/chat"
    assert plan_ai_agents()[0].target == "<ai.ollama_urls>/api/chat"
    assert plan_ai_test()[0].target == "<ai.ollama_urls>/api/chat"
    assert plan_ai_models()[0].target == "<ai.ollama_urls>/api/tags"
    assert plan_ai_analyze_path()[0].target == "<ai.ollama_urls>/api/embeddings"
    assert plan_ai_prewarm()[0].target.startswith("<ai.ollama_urls>/")
    assert plan_ai_benchmark()[0].target.startswith("<ai.ollama_urls>/")


@pytest.mark.parametrize(
    ("ai", "expected_chat", "expected_embed", "expected_models"),
    [
        pytest.param(
            {"provider": "gateway", "gateway_url": None},
            "<ai.gateway_url>/chat/completions",
            "<ai.gateway_url>/embeddings",
            "<ai.gateway_url>/models",
            id="gateway-unset",
        ),
        pytest.param(
            {"provider": "gateway", "gateway_url": "https://gateway.example.com/v1"},
            "https://gateway.example.com/v1/chat/completions",
            "https://gateway.example.com/v1/embeddings",
            "https://gateway.example.com/v1/models",
            id="gateway-set",
        ),
        pytest.param(
            {"provider": "claude"},
            "https://api.anthropic.com/v1/messages",
            "https://api.anthropic.com/embeddings",
            "https://api.anthropic.com/models",
            id="claude",
        ),
    ],
)
def test_provider_plan_targets_use_resolved_endpoint(
    config: Callable[..., Path],
    ai: dict[str, Any],
    expected_chat: str,
    expected_embed: str,
    expected_models: str,
) -> None:
    """Non-Ollama providers resolve targets via resolve_ai_plan_base rather than OpenAI fallback."""
    config(ai=ai)

    assert plan_ai_chat()[0].target == expected_chat
    assert plan_ai_agents()[0].target == expected_chat
    assert plan_ai_test()[0].target == expected_chat
    assert plan_ai_analyze_path()[0].target == expected_embed
    assert plan_ai_models()[0].target == expected_models


def test_gateway_and_qdrant_plans_emit_placeholders_when_unset(
    config: Callable[..., Path],
) -> None:
    """Gateway, benchmark, ask-jev, and Qdrant plans use `<setting>` placeholders when unset."""
    config(ai={"provider": "gateway", "gateway_url": None}, qdrant={"url": None})

    assert plan_ai_gateway_status()[0].target == "<ai.gateway_url>/health"
    assert plan_ai_gateway_model_info()[0].target == "<ai.gateway_url>/model/info"
    assert plan_ai_gateway_tune()[0].target == "<ai.gateway_url>/chat/completions"
    assert (
        plan_ai_ask_jev("binary", "status?", context="gateway health status")[0].target
        == "<ai.gateway_url>/v1/systemone"
    )
    assert (
        plan_ai_benchmark(benchmark_type="embedding")[0].target == "<ai.gateway_url>/v1/embeddings"
    )
    assert plan_ai_rag_status()[0].target == "<qdrant.url>/collections"


def test_rag_plans_take_configured_collection_names_and_query_route(
    config: Callable[..., Path],
) -> None:
    """Each RAG plan takes collections from `rag_collection_names()` and uses `/points/query`."""
    config(
        qdrant={"url": "https://qdrant.example.com", "collection_prefix": "demo"},
        service={"repos": ["example/repo"]},
    )

    all_targets = [
        req.target
        for requests in (
            plan_ai_rag_clear(),
            plan_ai_rag_drift(),
            plan_ai_rag_ingest(),
            plan_ai_rag_index(),
            plan_ai_rag_index_kb(),
            plan_ai_rag_query("find helper"),
        )
        for req in requests
    ]
    qdrant_targets = [t for t in all_targets if t.startswith("https://qdrant.example.com/")]
    assert qdrant_targets
    assert all("demo_rag" in target for target in qdrant_targets), qdrant_targets
    for forbidden in ("devops-code", "devops-docs", "devops_rag"):
        assert all(forbidden not in target for target in qdrant_targets), (
            forbidden,
            qdrant_targets,
        )

    query_plan = plan_ai_rag_query("find helper")
    assert query_plan[1].target == "https://qdrant.example.com/collections/demo_rag/points/query"


def test_ai_plans_does_not_import_default_service_urls() -> None:
    """`ai_plans.py` must not import DEFAULT_AI_GATEWAY_URL or DEFAULT_QDRANT_URL."""
    source = Path("src/devops_cli/ai/ai_plans.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert "DEFAULT_AI_GATEWAY_URL" not in imported
    assert "DEFAULT_QDRANT_URL" not in imported
