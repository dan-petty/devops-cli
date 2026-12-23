"""Unit tests for AI open-source pricing registry, matching heuristics, and catalog management."""

from __future__ import annotations

import ast
import json
import logging
import re
from collections.abc import Callable, Generator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import genai_prices
import httpx2
import pytest
from genai_prices.data_snapshot import set_custom_snapshot

from devops_cli.ai.spend.models import ModelPricing
from devops_cli.ai.spend.pricing import (
    PricingRegistry,
    RequestCost,
    _get_installed_genai_prices_version,
)
from devops_cli.config.defaults import DEFAULT_AI_REFERENCE_MODEL
from devops_cli.config.settings import AIConfig, AIPriceOverride, Settings
from tests.support.fakes.http import WebFake
from tests.support.paths import REPO_ROOT
from tests.support.trees import parse_python_file


@pytest.fixture(autouse=True)
def _reset_process_snapshot() -> Generator[None]:
    """Reset genai-prices process-wide custom snapshot before and after every test."""
    set_custom_snapshot(None)
    yield
    set_custom_snapshot(None)


def test_pricing_registry_offline_defaults(tmp_path: Path) -> None:
    """Verify PricingRegistry loads genai-prices bundled snapshot with 1,000+ models."""
    registry = PricingRegistry(data_dir=tmp_path)
    catalog = registry.list_all_pricing()

    assert (len(catalog) >= 500, "gpt-4o" in catalog, "claude-3-5-sonnet" in catalog) == (
        True,
        True,
        True,
    )


def test_pricing_registry_exact_and_normalized_matching(tmp_path: Path) -> None:
    """Verify exact and normalized model lookup resolution via genai-prices."""
    registry = PricingRegistry(data_dir=tmp_path)
    peak_ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    p_exact = registry.get_pricing("gpt-4o", request_timestamp=peak_ts)
    p_claude = registry.get_pricing("claude-3-5-sonnet-20241022", request_timestamp=peak_ts)
    p_deepseek = registry.get_pricing("deepseek/deepseek-chat", request_timestamp=peak_ts)

    assert (
        (p_exact.prompt_usd_per_million, p_exact.completion_usd_per_million),
        (p_claude.prompt_usd_per_million, p_claude.completion_usd_per_million),
        (p_deepseek.prompt_usd_per_million, p_deepseek.completion_usd_per_million),
    ) == (
        (2.5, 10.0),
        (3.0, 15.0),
        (0.27, 1.1),
    )


def test_pricing_registry_local_calls_zero_cost(tmp_path: Path) -> None:
    """Verify local and ollama calls cost nothing unless overridden."""
    registry = PricingRegistry(data_dir=tmp_path)

    p_ollama = registry.get_pricing(
        "qwen2.5-coder:7b", server="http://localhost:11434", provider="ollama"
    )
    p_localhost = registry.get_pricing("gpt-4o", server="http://localhost:11434", provider="ollama")
    p_loopback_ip = registry.get_pricing("custom-model", server="http://127.0.0.1:8000")
    p_direct = registry.get_pricing("llama3:8b", server="direct")
    p_unknown_remote = registry.get_pricing("some-completely-unknown-cloud-model")

    assert (
        (p_ollama.prompt_usd_per_million, p_ollama.completion_usd_per_million, p_ollama.source),
        (
            p_localhost.prompt_usd_per_million,
            p_localhost.completion_usd_per_million,
            p_localhost.source,
        ),
        (
            p_loopback_ip.prompt_usd_per_million,
            p_loopback_ip.completion_usd_per_million,
            p_loopback_ip.source,
        ),
        (p_direct.prompt_usd_per_million, p_direct.completion_usd_per_million, p_direct.source),
        (
            p_unknown_remote.prompt_usd_per_million,
            p_unknown_remote.completion_usd_per_million,
            p_unknown_remote.source,
        ),
    ) == (
        (0.0, 0.0, "local"),
        (0.0, 0.0, "local"),
        (0.0, 0.0, "local"),
        (0.0, 0.0, "local"),
        (0.0, 0.0, "unknown"),
    )


def test_pricing_registry_custom_overrides(tmp_path: Path) -> None:
    """Verify a custom price for a hosted model or server persists and prices its calls."""
    registry = PricingRegistry(data_dir=tmp_path)

    registry.set_custom_pricing("gpt-4o", prompt_rate=0.15, completion_rate=0.30)
    registry.set_custom_pricing("example.com", prompt_rate=0.05, completion_rate=0.10)

    # Model override takes priority over the server's
    resolved_model = registry.get_pricing("gpt-4o", server="example.com", provider="openai")
    assert (
        resolved_model.prompt_usd_per_million,
        resolved_model.completion_usd_per_million,
        resolved_model.source,
    ) == (
        0.15,
        0.30,
        "custom_override",
    )

    # Server override applies when model has no override
    resolved_server = registry.get_pricing("other-model", server="example.com", provider="openai")
    assert (
        resolved_server.prompt_usd_per_million,
        resolved_server.completion_usd_per_million,
        resolved_server.source,
    ) == (
        0.05,
        0.10,
        "custom_override",
    )

    # Recreate registry from disk cache to ensure persistence
    reloaded_registry = PricingRegistry(data_dir=tmp_path)
    reloaded = reloaded_registry.get_pricing("gpt-4o", server="example.com", provider="openai")
    assert (
        reloaded.prompt_usd_per_million,
        reloaded.completion_usd_per_million,
        reloaded.source,
    ) == (
        0.15,
        0.30,
        "custom_override",
    )


def test_a_custom_price_leaves_a_local_call_at_no_cost(tmp_path: Path) -> None:
    """Verify a custom price for a local model or a local server books no spend, so the call
    stays in local savings (#1631)."""
    registry = PricingRegistry(data_dir=tmp_path)
    registry.set_custom_pricing("qwen2.5-coder:7b", prompt_rate=0.15, completion_rate=0.30)
    registry.set_custom_pricing("http://localhost:11434", prompt_rate=0.05, completion_rate=0.10)

    by_model = registry.get_pricing(
        "qwen2.5-coder:7b", server="http://localhost:11434", provider="ollama"
    )
    by_server = registry.get_pricing("other-model", server="http://localhost:11434")

    assert (
        (by_model.prompt_usd_per_million, by_model.completion_usd_per_million, by_model.source),
        (by_server.prompt_usd_per_million, by_server.completion_usd_per_million, by_server.source),
        registry.calculate_request_cost(
            "qwen2.5-coder:7b", 1_000_000, 1_000_000, server="localhost:11434", provider="ollama"
        ),
        registry.calculate_request_cost(
            "other-model", 1_000_000, 0, server="http://localhost:11434"
        ),
    ) == (
        (0.0, 0.0, "local"),
        (0.0, 0.0, "local"),
        RequestCost(0.0, "local"),
        RequestCost(0.0, "local"),
    )


def test_the_provider_and_the_request_time_decide_the_cost_of_a_request(tmp_path: Path) -> None:
    """Verify the provider of a request decides whether a custom price applies to it, and the
    request time decides the rate that genai-prices gives: the same tokens cost half at the
    off-peak hour of a DeepSeek model (#1631)."""
    registry = PricingRegistry(data_dir=tmp_path)
    registry.set_custom_pricing("local-embed", prompt_rate=1.5, completion_rate=0.0)
    peak = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    off_peak = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)

    by_provider = [
        registry.calculate_request_cost("local-embed", 100_000, 0, provider=provider)
        for provider in ("ollama", "openai")
    ]
    by_time = [
        registry.calculate_request_cost(
            "deepseek-chat", 1_000_000, 0, provider="deepseek", request_timestamp=moment
        )
        for moment in (peak, off_peak)
    ]

    assert (by_provider, by_time) == (
        [RequestCost(0.0, "local"), RequestCost(0.15, "custom_override")],
        [RequestCost(0.27, "genai_prices:deepseek"), RequestCost(0.135, "genai_prices:deepseek")],
    )


def test_a_gateway_call_is_priced_by_the_backend_that_served_it(tmp_path: Path) -> None:
    """Verify a call a hosted API served through a loopback gateway is priced at the model's
    hosted rate, and one a cluster Ollama served through a gateway host nothing configures
    costs nothing (#1631)."""
    registry = PricingRegistry(data_dir=tmp_path)
    peak_ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    hosted = registry.calculate_request_cost(
        "gpt-4o",
        1_000_000,
        0,
        server="localhost:4000",
        provider="gateway",
        request_timestamp=peak_ts,
        served_by="https://api.openai.com",
    )
    hosted_rate = registry.get_pricing(
        "gpt-4o", server="localhost:4000", provider="gateway", served_by="https://api.openai.com"
    )
    local = registry.calculate_request_cost(
        "gpt-4o",
        1_000_000,
        0,
        server="example.com:4000",
        provider="gateway",
        request_timestamp=peak_ts,
        served_by="http://ollama-16gib.ollama.svc.cluster.local:11434",
    )

    assert (hosted, hosted_rate.prompt_usd_per_million, local) == (
        RequestCost(2.5, "genai_prices:openai"),
        2.5,
        RequestCost(0.0, "local"),
    )


def test_pricing_registry_cost_calculation(tmp_path: Path) -> None:
    """Verify exact approximate USD calculation for prompt and completion tokens."""
    pricing = ModelPricing(
        prompt_usd_per_million=2.00,
        completion_usd_per_million=6.00,
    )

    # 1,000,000 prompt tokens ($2.00) + 500,000 completion tokens ($3.00) = $5.00
    cost = pricing.calculate_cost(prompt_tokens=1_000_000, completion_tokens=500_000)
    # 1,000 prompt tokens ($0.002) + 500 completion tokens ($0.003) = $0.005
    cost_small = pricing.calculate_cost(prompt_tokens=1_000, completion_tokens=500)

    assert (cost, cost_small) == (5.0, 0.005)


def test_a_price_that_a_person_sets_records_an_exact_rate(tmp_path: Path) -> None:
    """A price of `ai.price_overrides` names no bound. It wins over the upper-bound price of the
    group `deepseek-v4.1-flash`, so `reconcile-openrouter` keeps the two-sided band for the
    group (#9244)."""
    settings = Settings(
        ai=AIConfig(
            price_overrides={
                "deepseek-v4.1-flash": AIPriceOverride(
                    prompt_usd_per_million=0.3,
                    completion_usd_per_million=1.2,
                    cache_read_usd_per_million=0.006,
                )
            }
        )
    )
    registry = PricingRegistry(data_dir=tmp_path, settings=settings)

    pricing = registry.get_pricing("deepseek/deepseek-v4.1-flash")

    assert (pricing.upper_bound, pricing.source) == (False, "settings:ai.price_overrides")


def test_update_pricing_plan_names_the_url_that_genai_prices_fetches() -> None:
    """The dry-run plan of `ai cost update-pricing` names the price URL of the installed genai-prices."""
    from devops_cli.ai.ai_plans import plan_ai_cost_update_pricing

    plan = plan_ai_cost_update_pricing()

    assert [(r.method, r.target) for r in plan] == [("GET", genai_prices.UpdatePrices().url)]


def test_pricing_registry_remote_catalog_update(tmp_path: Path, web: WebFake) -> None:
    """Verify the default registry is fetched from its public host, written as a snapshot and reloaded.

    The fetch goes through a client of the HTTP entry point at the public level, and the request
    names the registry host.
    """

    raw = [
        {
            "id": "mock-provider",
            "name": "Mock Provider",
            "api_pattern": ".*",
            "model_match": {"contains": "mock"},
            "models": [
                {
                    "id": "mock-custom-model",
                    "name": "Mock Custom Model",
                    "match": {"equals": "mock-custom-model"},
                    "prices": {"input_mtok": 4.0, "output_mtok": 12.0},
                }
            ],
        }
    ]

    web.serve(lambda request: httpx2.Response(200, json=raw))

    registry = PricingRegistry(data_dir=tmp_path)
    res = registry.update_from_remote()

    snapshot_file = tmp_path / "ai" / "pricing_snapshot.json"
    assert (res.source_model_count, snapshot_file.is_file(), [r.url.host for r in web.sent]) == (
        1,
        True,
        [urlsplit(genai_prices.UpdatePrices().url).hostname],
    )

    # Recreate registry after clearing process snapshot to ensure reload from disk
    set_custom_snapshot(None)
    reloaded = PricingRegistry(data_dir=tmp_path)
    updated_pricing = reloaded.get_pricing("mock-custom-model")
    assert (
        updated_pricing.prompt_usd_per_million,
        updated_pricing.completion_usd_per_million,
        updated_pricing.source,
    ) == (
        4.0,
        12.0,
        "genai_prices:mock-provider",
    )


def test_pricing_registry_tiered_models_rates_and_costs(tmp_path: Path) -> None:
    """Verify tiered models don't get double-priced for base rates and calculate exact costs."""
    registry = PricingRegistry(data_dir=tmp_path)

    # Base rates per million must come from small usage (<200k), not >200k tiered rates
    p_sonnet = registry.get_pricing("claude-sonnet-4-5")
    assert (p_sonnet.prompt_usd_per_million, p_sonnet.completion_usd_per_million) == (3.0, 15.0)

    # Exact call calculation with 20K input and 2K output tokens:
    # 20_000 * 3.0 / 1_000_000 = 0.06
    # 2_000 * 15.0 / 1_000_000 = 0.03
    # Total = 0.09
    exact_cost = registry.calculate_request_cost(
        "claude-sonnet-4-5",
        prompt_tokens=20_000,
        completion_tokens=2_000,
    )
    assert exact_cost == RequestCost(0.09, "genai_prices:anthropic")


def test_pricing_registry_update_from_file_and_persistence(tmp_path: Path) -> None:
    """Verify updating pricing from a local file persists snapshot and reloads on startup."""
    custom_data = [
        {
            "id": "file-provider",
            "name": "File Provider",
            "api_pattern": ".*",
            "model_match": {"contains": "file"},
            "models": [
                {
                    "id": "file-custom-model",
                    "name": "File Custom Model",
                    "match": {"equals": "file-custom-model"},
                    "prices": {"input_mtok": 5.0, "output_mtok": 15.0},
                }
            ],
        }
    ]
    file_path = tmp_path / "custom_prices.json"
    file_path.write_text(json.dumps(custom_data), encoding="utf-8")

    registry = PricingRegistry(data_dir=tmp_path)
    res = registry.update_from_remote(source_url=str(file_path))
    assert res.source_model_count == 1

    pricing = registry.get_pricing("file-custom-model")
    assert (pricing.prompt_usd_per_million, pricing.completion_usd_per_million) == (5.0, 15.0)

    # Verify snapshot file exists
    assert (tmp_path / "ai" / "pricing_snapshot.json").is_file()

    # Clear process-wide snapshot before building second registry to verify persistence
    set_custom_snapshot(None)
    reloaded = PricingRegistry(data_dir=tmp_path)
    p_reloaded = reloaded.get_pricing("file-custom-model")
    assert (p_reloaded.prompt_usd_per_million, p_reloaded.completion_usd_per_million) == (
        5.0,
        15.0,
    )


def test_partial_snapshot_merges_onto_bundled_data_and_keeps_prices(tmp_path: Path) -> None:
    """Verify partial snapshot merges onto bundled data, keeps bundled models, and prices file models."""
    custom_data = [
        {
            "id": "custom-unbundled-provider",
            "name": "Custom Provider",
            "api_pattern": ".*",
            "model_match": {"contains": "custom-unbundled"},
            "models": [
                {
                    "id": "custom-unbundled-model",
                    "name": "Custom Model",
                    "match": {"equals": "custom-unbundled-model"},
                    "prices": {"input_mtok": 11.0, "output_mtok": 22.0},
                }
            ],
        }
    ]
    file_path = tmp_path / "partial.json"
    file_path.write_text(json.dumps(custom_data), encoding="utf-8")

    registry = PricingRegistry(data_dir=tmp_path)
    registry.update_from_remote(source_url=str(file_path))

    set_custom_snapshot(None)
    new_reg = PricingRegistry(data_dir=tmp_path)

    # gpt-4o call (provider openai, pinned timestamp) costs same as with no snapshot
    ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    cost_4o = new_reg.calculate_request_cost(
        "gpt-4o",
        prompt_tokens=20_000,
        completion_tokens=2_000,
        provider="openai",
        request_timestamp=ts,
    )
    # Bundled gpt-4o price without provider has source genai_prices:openai
    p_bundled = new_reg.get_pricing("gpt-4o", request_timestamp=ts)
    # Custom unbundled model looked up with provider has file price
    p_custom = new_reg.get_pricing("custom-unbundled-model", provider="custom-unbundled-provider")

    assert (
        cost_4o,
        (p_bundled.prompt_usd_per_million, p_bundled.completion_usd_per_million, p_bundled.source),
        (p_custom.prompt_usd_per_million, p_custom.completion_usd_per_million, p_custom.source),
    ) == (
        RequestCost(0.07, "genai_prices:openai"),
        (2.5, 10.0, "genai_prices:openai"),
        (11.0, 22.0, "genai_prices:custom-unbundled-provider"),
    )


def test_provider_fields_merge_one_at_a_time(tmp_path: Path) -> None:
    """Verify provider fields merge one by one, keeping bundled matchers, extractors, and other models."""
    custom_data = [
        {
            "id": "openai",
            "name": "OpenAI",
            "api_pattern": "https://api.openai.com/v1",
            "models": [
                {
                    "id": "gpt-4o",
                    "name": "GPT-4o",
                    "match": {"equals": "gpt-4o"},
                    "prices": {"input_mtok": 99.0, "output_mtok": 199.0},
                }
            ],
        }
    ]
    file_path = tmp_path / "openai_override.json"
    file_path.write_text(json.dumps(custom_data), encoding="utf-8")

    registry = PricingRegistry(data_dir=tmp_path)
    registry.update_from_remote(source_url=str(file_path))

    set_custom_snapshot(None)
    new_reg = PricingRegistry(data_dir=tmp_path)
    ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    p_4o_with_prov = new_reg.get_pricing("gpt-4o", provider="openai", request_timestamp=ts)
    p_4o_no_prov = new_reg.get_pricing("gpt-4o", request_timestamp=ts)
    p_mini_with_prov = new_reg.get_pricing("gpt-4o-mini", provider="openai", request_timestamp=ts)
    p_mini_no_prov = new_reg.get_pricing("gpt-4o-mini", request_timestamp=ts)

    assert (
        (p_4o_with_prov.prompt_usd_per_million, p_4o_with_prov.completion_usd_per_million),
        (
            p_4o_no_prov.prompt_usd_per_million,
            p_4o_no_prov.completion_usd_per_million,
            p_4o_no_prov.source,
        ),
        (p_mini_with_prov.prompt_usd_per_million, p_mini_with_prov.completion_usd_per_million),
        (p_mini_no_prov.prompt_usd_per_million, p_mini_no_prov.completion_usd_per_million),
    ) == (
        (99.0, 199.0),
        (99.0, 199.0, "genai_prices:openai"),
        (0.15, 0.6),
        (0.15, 0.6),
    )


def test_token_extraction_survives_partial_snapshot(tmp_path: Path) -> None:
    """Verify pydantic_ai token extraction succeeds under partial snapshots for unbundled and bundled providers."""
    import pydantic_ai.usage

    def _extract_tokens() -> tuple[int, int]:
        usage = pydantic_ai.usage.RequestUsage.extract(
            {
                "model": "gpt-4o",
                "usage": {"prompt_tokens": 20000, "completion_tokens": 2000, "total_tokens": 22000},
            },
            provider="ollama",
            provider_url="http://localhost:11434/v1",
            provider_fallback="openai",
            api_flavor="chat",
        )
        return (usage.input_tokens, usage.output_tokens)

    # 1. Test with unbundled provider
    custom_unbundled = [
        {
            "id": "unbundled-provider",
            "name": "Unbundled Provider",
            "api_pattern": ".*",
            "models": [
                {
                    "id": "m1",
                    "name": "M1",
                    "match": {"equals": "m1"},
                    "prices": {"input_mtok": 1.0, "output_mtok": 2.0},
                }
            ],
        }
    ]
    f1 = tmp_path / "f1.json"
    f1.write_text(json.dumps(custom_unbundled), encoding="utf-8")
    r1 = PricingRegistry(data_dir=tmp_path / "d1")
    r1.update_from_remote(source_url=str(f1))
    tokens1 = _extract_tokens()

    # 2. Test with partial openai provider
    custom_openai = [
        {
            "id": "openai",
            "name": "OpenAI",
            "api_pattern": "https://api.openai.com/v1",
            "models": [
                {
                    "id": "gpt-4o",
                    "name": "GPT-4o",
                    "match": {"equals": "gpt-4o"},
                    "prices": {"input_mtok": 50.0, "output_mtok": 100.0},
                }
            ],
        }
    ]
    f2 = tmp_path / "f2.json"
    f2.write_text(json.dumps(custom_openai), encoding="utf-8")
    r2 = PricingRegistry(data_dir=tmp_path / "d2")
    r2.update_from_remote(source_url=str(f2))
    tokens2 = _extract_tokens()

    assert (tokens1, tokens2) == ((20000, 2000), (20000, 2000))


def test_snapshot_records_version_and_fetch_time_and_ignores_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Verify snapshot records genai-prices version and fetch time, and ignores version mismatch."""
    import logging

    custom_data = [
        {
            "id": "version-test-provider",
            "name": "Version Test",
            "api_pattern": ".*",
            "models": [
                {
                    "id": "v-model",
                    "name": "V Model",
                    "match": {"equals": "v-model"},
                    "prices": {"input_mtok": 3.0, "output_mtok": 6.0},
                }
            ],
        }
    ]
    f = tmp_path / "v_test.json"
    f.write_text(json.dumps(custom_data), encoding="utf-8")

    registry = PricingRegistry(data_dir=tmp_path)
    registry.update_from_remote(source_url=str(f))

    # Verify snapshot content
    snap_path = tmp_path / "ai" / "pricing_snapshot.json"
    snap_data = json.loads(snap_path.read_text(encoding="utf-8"))
    assert ("genai_prices_version" in snap_data, "fetched_at" in snap_data) == (True, True)

    # Monkeypatch installed version to different version
    monkeypatch.setattr(
        "devops_cli.ai.spend.pricing._get_installed_genai_prices_version",
        lambda: "99.99.99",
    )
    set_custom_snapshot(None)

    with caplog.at_level(logging.WARNING):
        reloaded = PricingRegistry(data_dir=tmp_path)

    # The snapshot should NOT be loaded, prices come from bundled data
    p = reloaded.get_pricing("v-model", provider="version-test-provider")
    warning_text = caplog.text

    assert (
        p.source != "genai_prices:version-test-provider",
        str(snap_path) in warning_text,
        "devops ai cost update-pricing --reset" in warning_text,
    ) == (True, True, True)


def test_old_bare_list_snapshot_format_is_ignored_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Verify old snapshot format (bare list without version metadata) is ignored with warning."""
    import logging

    ai_dir = tmp_path / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    snap_file = ai_dir / "pricing_snapshot.json"
    # Bare list format written by 9c879ae
    snap_file.write_text(
        json.dumps([{"id": "bare-list-prov", "name": "Bare", "api_pattern": ".*", "models": []}]),
        encoding="utf-8",
    )

    set_custom_snapshot(None)
    with caplog.at_level(logging.WARNING):
        _ = PricingRegistry(data_dir=tmp_path)

    warning_text = caplog.text
    assert (
        str(snap_file) in warning_text,
        "devops ai cost update-pricing --reset" in warning_text,
    ) == (True, True)


def test_loaded_snapshot_passes_recorded_fetch_time_as_auto_update_timestamp(
    tmp_path: Path,
) -> None:
    """Verify loaded snapshot preserves recorded fetch time as auto_update_timestamp."""
    from genai_prices.data_snapshot import get_snapshot

    recorded_time = datetime(2025, 6, 15, 10, 30, tzinfo=UTC)
    snap_payload = {
        "genai_prices_version": _get_installed_genai_prices_version(),
        "fetched_at": recorded_time.isoformat(),
        "providers": [
            {
                "id": "ts-prov",
                "name": "TS Prov",
                "api_pattern": ".*",
                "models": [
                    {
                        "id": "ts-model",
                        "name": "TS Model",
                        "match": {"equals": "ts-model"},
                        "prices": {"input_mtok": 1.0, "output_mtok": 2.0},
                    }
                ],
            }
        ],
    }
    ai_dir = tmp_path / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    (ai_dir / "pricing_snapshot.json").write_text(json.dumps(snap_payload), encoding="utf-8")

    set_custom_snapshot(None)
    PricingRegistry(data_dir=tmp_path)
    current_snapshot = get_snapshot()

    assert current_snapshot.timestamp == recorded_time


def test_full_snapshot_loaded_with_source_works_offline(tmp_path: Path, web: WebFake) -> None:
    """Verify snapshot loaded with --source operates completely offline without network requests."""

    custom_data = [
        {
            "id": "offline-prov",
            "name": "Offline Prov",
            "api_pattern": ".*",
            "models": [
                {
                    "id": "offline-model",
                    "name": "Offline Model",
                    "match": {"equals": "offline-model"},
                    "prices": {"input_mtok": 8.0, "output_mtok": 16.0},
                }
            ],
        }
    ]
    f = tmp_path / "offline_prices.json"
    f.write_text(json.dumps(custom_data), encoding="utf-8")

    registry = PricingRegistry(data_dir=tmp_path)
    res = registry.update_from_remote(source_url=str(f))
    assert res.source_model_count == 1

    set_custom_snapshot(None)
    reloaded = PricingRegistry(data_dir=tmp_path)
    p = reloaded.get_pricing("offline-model", provider="offline-prov")
    assert (p.prompt_usd_per_million, p.completion_usd_per_million) == (8.0, 16.0)
    assert web.sent == []


def test_is_local_configured_cluster_and_gateway(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify is_local recognizes cluster domain subdomains and configured gateway URLs."""
    from devops_cli.ai.spend.pricing import is_local

    custom_cfg = tmp_path / "config.yaml"
    custom_cfg.write_text(
        "k8s:\n"
        "  domain: example.com\n"
        "cloudflare:\n"
        "  domain: example.com\n"
        "ai:\n"
        "  gateway_url: https://example.com/v1\n"
        "  api_base_url: https://example.com/v1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(custom_cfg))

    assert (
        is_local("example.com", "gateway"),
        is_local("https://example.com/v1", "gateway"),
        is_local("example.com:8000", "gateway"),
        is_local(None, "gateway"),
        is_local("https://api.openai.com/v1", "openai"),
        is_local("example.com:11434, example.com:11435", "ollama"),
    ) == (
        True,
        True,
        True,
        True,
        False,
        True,
    )


def test_a_gateway_call_is_local_by_the_backend_that_served_it(
    config: Callable[..., Path],
) -> None:
    """Verify the backend a gateway reply names decides whether the call is local: a cluster
    Service or a configured Ollama URL is local behind a gateway host nothing configures, and a
    hosted API is hosted behind a loopback gateway. With no backend named, the host decides
    (#1631)."""
    from devops_cli.ai.spend.pricing import is_local

    config(ai={"ollama_urls": ["http://ollama.example.com:11434"]})
    cluster_ollama = "http://ollama-16gib.ollama.svc.cluster.local:11434"

    assert [
        is_local("example.com:4000", "gateway", served_by=cluster_ollama),
        is_local("example.com:4000", "gateway", served_by="http://ollama.example.com:11434"),
        is_local("localhost:4000", "gateway", served_by="https://api.openai.com"),
        is_local("localhost:4000", "gateway"),
        is_local("example.com:4000", "gateway"),
    ] == [True, True, False, True, False]


@pytest.mark.parametrize(
    ("served_by", "expected"),
    [
        pytest.param("http://[::1", False, id="unclosed-bracket"),
        pytest.param("http://[", False, id="open-bracket"),
        pytest.param("http://localhost:11434,http://[::1", False, id="list-with-unreadable"),
        pytest.param("http://localhost:11434", True, id="local-url"),
        pytest.param("http+unix://%2fvar%2frun%2fdocker.sock", True, id="http-unix-url"),
        pytest.param("unix", True, id="unix-transport-label"),
    ],
)
def test_a_stored_served_by_that_urlsplit_cannot_read_is_hosted(
    served_by: str, expected: bool
) -> None:
    """Verify is_local counts an unreadable served_by as hosted instead of stopping (#2462)."""
    from devops_cli.ai.spend.pricing import is_local

    assert (
        is_local(
            server="gateway.example.com:4000",
            provider="gateway",
            served_by=served_by,
        )
        is expected
    )


def test_a_gateway_reply_that_names_a_deployment_model_and_no_backend_is_hosted(
    config: Callable[..., Path],
) -> None:
    """Verify a hosted group sets no `api_base`, so its reply names a deployment model and no
    backend. That call is hosted behind a loopback gateway, a configured gateway host and a
    gateway with no server, while a reply that names a local backend stays local."""
    from devops_cli.ai.spend.pricing import is_local

    config(k8s={"domain": "example.com"}, ai={"gateway_url": "https://gw.example.com/v1"})
    claude = "anthropic/claude-haiku-5-5"
    cluster_ollama = "http://ollama-16gib.ollama.svc.cluster.local:11434"

    assert [
        is_local("localhost:4000", "gateway", served_model=claude),
        is_local("gw.example.com", "gateway", served_model=claude),
        is_local(None, "gateway", served_model=claude),
        is_local("localhost:4000", "gateway", served_by=cluster_ollama, served_model=claude),
        is_local("localhost:4000", "gateway", served_model=" "),
    ] == [False, False, False, True, True]


@pytest.mark.parametrize(
    ("server", "served_model", "model", "expected"),
    [
        pytest.param("llm.example.com:4000", "devops-coder", None, True, id="local-group"),
        pytest.param("llm.example.com:4000", "ollama:qwen3-coder:30b", None, True, id="ollama"),
        pytest.param("localhost:4000", "deepseek-v4.1-flash-1214", None, False, id="hosted-group"),
        pytest.param("localhost:4000", "openai/gpt-4o", None, False, id="deployment-model"),
        pytest.param("llm.example.com:4000", None, "devops-coder", True, id="asked-local-group"),
        pytest.param(
            "llm.example.com:4000",
            "deepseek-v4.1-flash-1214",
            "devops-coder",
            False,
            id="local-group-falls-back-to-hosted",
        ),
        pytest.param(
            "llm.example.com:4000",
            "devops-coder",
            "deepseek-v4.1-flash-1214",
            True,
            id="hosted-group-falls-back-to-local",
        ),
        pytest.param(
            "localhost:4000",
            "local/devops-coder",
            None,
            True,
            id="prefixed-local-group",
        ),
        pytest.param(
            "localhost:4000",
            "anthropic/claude-sonnet-5-5",
            None,
            False,
            id="prefixed-cloud-group",
        ),
        pytest.param(
            "",
            None,
            "anthropic/claude-sonnet-5-6",
            False,
            id="hosted-group-with-no-server",
        ),
        pytest.param(
            "localhost:4000",
            "gemini/gemini-3.8-flash",
            None,
            False,
            id="prefixed-gemini-group",
        ),
    ],
)
def test_the_gateway_group_that_answered_decides_whether_a_call_is_local(
    config: Callable[..., Path],
    server: str,
    served_model: str | None,
    model: str | None,
    expected: bool,
) -> None:
    """Verify a gateway reply that names no backend is local when it names a local group or an
    `ollama:` model, and hosted when it names a hosted group or another deployment model, on a
    gateway host that nothing configures and on a loopback one. The asked model decides when the
    reply names none (#4523)."""
    from devops_cli.ai.spend.pricing import is_local

    config()

    assert is_local(server, "gateway", served_model=served_model, model=model) is expected


@pytest.mark.parametrize(
    ("served_by", "expected"),
    [
        pytest.param(
            "http://ollama-48gib-fast.ollama.svc.cluster.local:11434", True, id="cluster-local"
        ),
        pytest.param("http://workstation.local:11434", True, id="mdns-local"),
        pytest.param("http://localhost:11434", True, id="localhost"),
        pytest.param("http://127.0.0.1:11434", True, id="ipv4-loopback"),
        pytest.param("http://[::1]:11434", True, id="ipv6-loopback"),
        pytest.param("http://10.0.0.1:8000", False, id="rfc1918-10"),
        pytest.param("http://172.16.0.1:8000", False, id="rfc1918-172"),
        pytest.param("http://192.168.1.1:8000", False, id="rfc1918-192"),
        pytest.param("http://backend.internal:8000", False, id="internal-domain"),
        pytest.param("http://gpu-worker.corp:8000", False, id="corp-domain"),
        pytest.param("https://api.openai.com", False, id="public-api"),
        pytest.param("http://foo..bar:8000", False, id="invalid-dns"),
        pytest.param(
            "http://127.0.0.1:8000, http://ollama.local:8000", True, id="comma-separated-local"
        ),
        pytest.param(
            "http://127.0.0.1:8000, http://10.0.0.1:8000", False, id="comma-separated-cloud"
        ),
    ],
)
def test_all_traffic_routed_to_dot_local_api_base_is_local_savings(
    served_by: str, expected: bool
) -> None:
    """Verify all traffic routed to a *.local api_base counts as local savings. Verify all requests
    not routed to a *.local api_base count as spend (#1631)."""
    from devops_cli.ai.spend.pricing import is_local

    assert is_local(server="localhost:4000", provider="gateway", served_by=served_by) is expected


def test_local_model_prefix_recognized_as_local_tier() -> None:
    """Verify models with the local/ prefix count as local tiers (#4886)."""
    from devops_cli.ai.spend.pricing import is_local

    assert is_local(provider="gateway", served_model="local/devops-chat") is True
    assert is_local(provider="gateway", served_model="local/devops-coder") is True
    assert is_local(provider="gateway", served_model="local/qwen3.8:27b") is True
    assert is_local(provider="gateway", served_model="local/custom-model") is True
    assert is_local(provider="gateway", served_model="anthropic/claude-sonnet-5-5") is False
    assert is_local(provider="gateway", served_model="gemini/gemini-3.8-flash") is False
    assert (
        is_local(provider="gateway", served_model="openrouter/deepseek/deepseek-v4.1-flash")
        is False
    )
    assert is_local(provider="gateway", model="local/devops-chat") is True
    assert is_local(provider="gateway", model="local/custom-model") is True


def test_gateway_proxy_endpoint_in_served_by_is_not_treated_as_local_backend() -> None:
    """Verify served_by pointing to the gateway proxy is not classified as a local serving backend (#5867)."""
    from devops_cli.ai.spend.pricing import is_local

    gw_cluster_url = "http://llm-gateway.llm.svc.cluster.local:4000/v1"
    gw_server = "llm-gateway.llm.svc.cluster.local:4000"

    # Hosted models through the gateway endpoint must count as spend, not local savings
    assert (
        is_local(
            server=gw_server,
            provider="gateway",
            served_by=gw_cluster_url,
            model="deepseek-v4.1-flash-1214",
        )
        is False
    )
    assert (
        is_local(
            server=gw_server,
            provider="gateway",
            served_by=gw_cluster_url,
            model="gemini/gemini-3.8-flash",
        )
        is False
    )

    # Local models through the gateway endpoint must still count as local savings
    assert (
        is_local(
            server=gw_server,
            provider="gateway",
            served_by=gw_cluster_url,
            model="local/devops-chat",
        )
        is True
    )
    assert (
        is_local(
            server=gw_server,
            provider="gateway",
            served_by=gw_cluster_url,
            model="local/qwen3.8:27b",
        )
        is True
    )


def test_gateway_server_detection_branches(config: Callable[..., Path]) -> None:
    """Verify is_gateway_server and is_local cover all fallback and configuration branches."""
    from devops_cli.ai.spend.pricing import is_gateway_server, is_local

    assert is_gateway_server(None) is False
    assert is_gateway_server("") is False
    assert is_gateway_server("a,b") is False
    assert is_gateway_server("http://") is False

    # Target with invalid port
    assert is_gateway_server("http://example.com:notaport") is False

    # Settings value is None fallback
    empty_settings = type("EmptySettings", (), {"value": None})()
    assert (
        is_gateway_server("http://configured-gw.example.com:4000", settings=empty_settings) is False
    )

    # Configured gateway matching host and port
    config(
        ai={
            "gateway_url": "http://gw1.example.com:4000",
        }
    )
    # Matches configured URL
    assert is_gateway_server("http://gw1.example.com:4000") is True
    # Different host
    assert is_gateway_server("http://gw2.example.com:4000") is False
    # Different port on first URL
    assert is_gateway_server("http://gw1.example.com:8000") is False
    # No port on target matches URL with port
    assert is_gateway_server("http://gw1.example.com") is True
    # Unknown URL
    assert is_gateway_server("http://unknown.example.com:4000") is False

    # Provider is gateway with api_base_url
    config(ai={"provider": "gateway", "api_base_url": "http://api-base-gw.example.com:4000/v1"})
    assert is_gateway_server("http://api-base-gw.example.com:4000/v1") is True

    # is_local when provider is None but server or served_by is a gateway
    gw_server = "llm-gateway.llm.svc.cluster.local:4000"
    gw_url = "http://llm-gateway.llm.svc.cluster.local:4000/v1"
    assert is_local(server=gw_server, provider=None, model="deepseek-v4.1-flash-1214") is False
    assert is_local(served_by=gw_url, provider=None, model="deepseek-v4.1-flash-1214") is False
    assert is_local(server=gw_server, provider=None, model="local/devops-chat") is True
    assert is_local(served_by="http://ollama-fast.ollama.svc.cluster.local:11434") is True


@pytest.mark.parametrize(
    ("model", "served_model", "source"),
    [
        ("claude-haiku-5-5", "anthropic/claude-haiku-5-5", "genai_prices:anthropic"),
        ("claude-sonnet-5-5", "anthropic/claude-sonnet-5-5", "genai_prices:anthropic"),
        ("gemini-3.8-flash", "gemini/gemini-3.8-flash", "genai_prices:google"),
    ],
)
def test_a_hosted_group_behind_a_loopback_gateway_is_priced_by_genai_prices(
    tmp_path: Path, model: str, served_model: str, source: str
) -> None:
    """Verify the Claude and Gemini groups of the gateway cost money: the reply names the
    deployment model and no backend, and genai-prices prices the model."""
    registry = PricingRegistry(data_dir=tmp_path)

    cost = registry.calculate_request_cost(
        model,
        1_000_000,
        100_000,
        server="127.0.0.1:4200",
        provider="gateway",
        served_model=served_model,
    )

    assert (cost.pricing_source, cost.cost_usd > 0) == (source, True)


def test_a_hosted_group_that_nothing_prices_warns_with_the_command_that_sets_a_price(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Verify a hosted group whose deployment model nothing prices is hosted at $0 with the
    source `unknown`, and that its one warning names the command that sets a price, and a price
    override of the deployment model prices it."""
    unpriced = "openrouter/example-provider/unpriced-model:floor"
    registry = PricingRegistry(data_dir=tmp_path)
    call = {
        "model": "unpriced-group",
        "server": "127.0.0.1:4200",
        "provider": "gateway",
        "served_model": unpriced,
    }

    with caplog.at_level(logging.WARNING, logger="devops_cli.ai.spend.pricing"):
        unpriced = [registry.calculate_request_cost(**call, prompt_tokens=10, completion_tokens=1)]
        unpriced.append(
            registry.calculate_request_cost(**call, prompt_tokens=10, completion_tokens=1)
        )
    registry.set_custom_pricing("unpriced-model:floor", 0.05, 0.192)
    priced = registry.calculate_request_cost(
        **call, prompt_tokens=1_000_000, completion_tokens=1_000_000
    )

    assert (
        [(c.cost_usd, c.pricing_source) for c in unpriced],
        [r.getMessage().count("devops ai cost set-price") for r in caplog.records],
        (priced.cost_usd, priced.pricing_source),
    ) == ([(0.0, "unknown")] * 2, [1], (0.242, "custom_override"))


def _settings_loads_of(call: Callable[[], object]) -> int:
    """The number of times `call` runs `load_settings`, counted by a profile hook, so the test
    patches no devops-cli name (#1420). Under mutmut, the trampoline wrapper shares one code
    object across every wrapped function, so read the underlying original and mutant code
    objects from `x_load_settings__mutmut_mutants` (#6476)."""
    import sys
    import threading

    from devops_cli.config import settings as settings_module

    mutants = getattr(settings_module, "mutants_x_load_settings__mutmut", None) or getattr(
        settings_module, "x_load_settings__mutmut_mutants", None
    )
    codes = (
        {fn.__code__ for fn in mutants.values()}
        if isinstance(mutants, dict)
        else {settings_module.load_settings.__code__}
    )
    loads = 0

    def count(frame: object, event: str, _arg: object) -> None:
        nonlocal loads
        if event == "call" and getattr(frame, "f_code", None) in codes:
            loads += 1

    previous = sys.getprofile()
    sys.setprofile(count)
    threading.setprofile(count)
    try:
        call()
    finally:
        sys.setprofile(previous)
        threading.setprofile(None)  # type: ignore[arg-type]
    return loads


def test_a_priced_request_loads_the_settings_at_most_once(
    config: Callable[..., Path], spend_ledger: object
) -> None:
    """Verify the spend path of one request loads the settings at most once, whichever host
    decides locality, and not at all when the provider or the address decides it (#1420)."""
    from devops_cli.ai.spend.ledger import track_request_spend
    from devops_cli.ai.spend.pricing import get_pricing_registry, reset_pricing_registry

    config(k8s={"domain": "cluster.example.com"}, ai={"gateway_url": "https://gw.example.com/v1"})
    reset_pricing_registry()
    get_pricing_registry()
    # The first request also builds the process's tracer, which reads the settings once.
    track_request_spend(provider="ollama", model="qwen", server="http://127.0.0.1:1")
    requests: dict[str, dict[str, str]] = {
        "hosted": {"provider": "openai", "model": "gpt-4o", "server": "https://api.openai.com/v1"},
        "served by a hosted backend": {
            "provider": "gateway",
            "model": "route",
            "server": "https://gw.example.com/v1",
            "served_by": "https://api.openai.com/v1",
            "served_model": "openai/gpt-4o",
        },
        "gateway with no server": {"provider": "gateway", "model": "route", "server": ""},
        "two hosted servers": {
            "provider": "openai",
            "model": "gpt-4o",
            "server": "https://a.example.org,https://b.example.org",
        },
        "local provider": {"provider": "ollama", "model": "qwen", "server": "http://127.0.0.1:1"},
    }

    loads = {
        name: _settings_loads_of(
            lambda fields=fields: track_request_spend(
                prompt_tokens=10, completion_tokens=5, **fields
            )
        )
        for name, fields in requests.items()
    }

    assert loads == {
        "hosted": 1,
        "served by a hosted backend": 1,
        "gateway with no server": 1,
        "two hosted servers": 1,
        "local provider": 0,
    }


def test_settings_loads_of_ignores_shared_mutmut_stats_trampoline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Under `MUTANT_UNDER_TEST=stats`, mutmut wraps functions with one shared trampoline
    wrapper; `_settings_loads_of` still counts only `load_settings` calls (#6476)."""
    from mutmut.mutation import trampoline as mutmut_trampoline

    from devops_cli.config import settings as settings_module

    orig_load = settings_module.load_settings

    def x_load_settings__mutmut_orig() -> object:
        return orig_load()

    x_load_settings__mutmut_orig.__module__ = settings_module.__name__
    load_mutants = {"_mutmut_orig": x_load_settings__mutmut_orig}
    wrapped_load = mutmut_trampoline.wrap_in_trampoline(load_mutants)(x_load_settings__mutmut_orig)

    def x__helper__mutmut_orig() -> None:
        return None

    helper_mutants = {"_mutmut_orig": x__helper__mutmut_orig}
    wrapped_helper = mutmut_trampoline.wrap_in_trampoline(helper_mutants)(x__helper__mutmut_orig)

    monkeypatch.setenv("MUTANT_UNDER_TEST", "stats")
    monkeypatch.setattr(mutmut_trampoline, "record_trampoline_hit", lambda *_a, **_k: None)
    monkeypatch.setattr(settings_module, "load_settings", wrapped_load)
    monkeypatch.setattr(
        settings_module, "x_load_settings__mutmut_mutants", load_mutants, raising=False
    )

    def _invoke() -> None:
        wrapped_helper()
        wrapped_helper()
        settings_module.load_settings()

    assert _settings_loads_of(_invoke) == 1


def test_no_configured_host_is_local_when_the_settings_cannot_load(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify a public host and a gateway call with no server are hosted when the settings
    cannot load, while a local address stays local (#1420)."""
    from devops_cli.ai.spend.pricing import is_local
    from devops_cli.config.settings import reset_settings_cache

    unreadable = tmp_path / "list.yaml"
    unreadable.write_text("- not a mapping\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(unreadable))
    reset_settings_cache()

    assert (
        is_local("https://example.com/v1", "openai"),
        is_local(None, "gateway"),
        is_local("http://127.0.0.1:4000", "gateway"),
    ) == (False, False, True)


def test_pricing_local_vs_remote_and_configured_domain_table(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify pricing counts non-public and malformed hosts as local, and matches k8s.domain on DNS labels (#887)."""
    from devops_cli.ai.spend.pricing import _is_local_host, is_local
    from devops_cli.config.settings import reset_settings_cache

    empty_cfg = tmp_path / "empty.yaml"
    empty_cfg.write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(empty_cfg))
    reset_settings_cache()

    empty_results = (
        is_local("grafana.corp"),
        is_local("x.test"),
        is_local("ollama"),
        is_local("x.onion"),
        _is_local_host("a..b.example.com"),
        is_local("8.8.8.8"),
        is_local("example.com"),
    )

    domain_cfg = tmp_path / "domain.yaml"
    domain_cfg.write_text("k8s:\n  domain: example.com\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(domain_cfg))
    reset_settings_cache()

    domain_results = (
        is_local("ai.example.com"),
        is_local("ai.evilexample.com"),
    )

    assert (empty_results, domain_results) == (
        (True, True, True, True, True, False, False),
        (True, False),
    )


def test_an_unknown_hosted_model_is_priced_unknown_and_warns_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """genai-prices raises LookupError for a model it does not know. A hosted request for such a
    model costs $0 with the pricing source `unknown`, and the registry logs one warning that names
    the model, however many requests ask for it (#1672). A known model names the genai-prices
    provider that priced it, and a local call is `local`."""
    registry = PricingRegistry(data_dir=tmp_path)
    peak_ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    caplog.set_level(logging.WARNING, logger="devops_cli.ai.spend.pricing")

    def price(model: str, server: str, provider: str) -> RequestCost:
        return registry.calculate_request_cost(
            model, 1_000_000, 0, server=server, provider=provider, request_timestamp=peak_ts
        )

    unknown = [price("gpt-9-preview", "example.com", "openai") for _ in range(2)]
    known = price("gpt-4o", "example.com", "openai")
    local = price("qwen3:8b", "localhost:11434", "ollama")

    assert (
        unknown,
        known,
        local,
        [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING],
    ) == (
        [RequestCost(0.0, "unknown")] * 2,
        RequestCost(2.5, "genai_prices:openai"),
        RequestCost(0.0, "local"),
        [
            "genai-prices and the price overrides hold no price for model gpt-9-preview under provider openai. Its requests are recorded at $0 with the pricing source unknown. To set a price, run 'devops ai cost set-price gpt-9-preview <prompt_rate> <completion_rate>'."
        ],
    )


def test_a_gateway_call_is_priced_at_the_litellm_reference_of_its_deployment_model(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The LiteLLM gateway names the deployment model of a call as a LiteLLM model reference,
    such as `openai/gpt-4o`, and genai-prices takes the provider from its prefix. So each hosted
    deployment is priced at the price of its provider, not at the route name `devops-chat` that
    genai-prices does not know. A local backend stays local, and a deployment with no price
    warns once with its own name (#2031)."""
    registry = PricingRegistry(data_dir=tmp_path)
    peak_ts = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    caplog.set_level(logging.WARNING, logger="devops_cli.ai.spend.pricing")

    def price(served_model: str | None, served_by: str = "https://api.openai.com") -> RequestCost:
        return registry.calculate_request_cost(
            "devops-chat",
            1_000_000,
            0,
            server="example.com:4000",
            provider="gateway",
            request_timestamp=peak_ts,
            served_by=served_by,
            served_model=served_model,
        )

    hosted = [
        price(model)
        for model in (
            "openai/gpt-4o",
            "openai/text-embedding-3-small",
            "bedrock/anthropic.claude-3-5-sonnet-20240620-v1:0",
            "openrouter/anthropic/claude-3.5-sonnet",
            "openai/gpt-9-preview",
            "openai/gpt-9-preview",
        )
    ]
    local = price("ollama_chat/qwen3.8:27b", "http://ollama-16gib.ollama.svc.cluster.local:11434")

    assert (
        hosted,
        local,
        [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING],
    ) == (
        [
            RequestCost(2.5, "genai_prices:openai"),
            RequestCost(0.02, "genai_prices:openai"),
            RequestCost(3.0, "genai_prices:aws"),
            RequestCost(3.0, "genai_prices:openrouter"),
            RequestCost(0.0, "unknown"),
            RequestCost(0.0, "unknown"),
        ],
        RequestCost(0.0, "local"),
        [
            "genai-prices and the price overrides hold no price for model openai/gpt-9-preview under provider litellm. Its requests are recorded at $0 with the pricing source unknown. To set a price, run 'devops ai cost set-price openai/gpt-9-preview <prompt_rate> <completion_rate>'."
        ],
    )


def test_a_price_override_of_the_deployment_model_prices_a_gateway_call(tmp_path: Path) -> None:
    """When a gateway reply names its deployment model, that model is the target of a price
    override, not the route name. A reply that names none takes the price of the route name, as
    the help of `devops ai cost set-price` says (#2031)."""
    registry = PricingRegistry(data_dir=tmp_path)
    registry.set_custom_pricing("gpt-4o", prompt_rate=1.0, completion_rate=2.0)
    registry.set_custom_pricing("devops-chat", prompt_rate=9.0, completion_rate=9.0)

    def price(served_model: str | None) -> RequestCost:
        return registry.calculate_request_cost(
            "devops-chat",
            1_000_000,
            1_000_000,
            server="example.com:4000",
            provider="gateway",
            served_by="https://api.openai.com",
            served_model=served_model,
        )

    assert (price("openai/gpt-4o"), price(None)) == (
        RequestCost(3.0, "custom_override"),
        RequestCost(18.0, "custom_override"),
    )


def _names_the_reference_model(tree: ast.Module, model: str) -> list[int]:
    """The lines of `tree` where a string names `model` as a reference model: the string, or
    the call, keyword, assignment or parameter list that holds it, mentions a reference. A longer
    name such as `<model>-mini`, or a LiteLLM reference such as `openai/<model>`, is another
    model, and another use of the same model, such as a tokenizer default, is no reference."""
    whole_name = re.compile(rf"(?<![\w./:-]){re.escape(model)}(?![\w./:-])")
    holders = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and whole_name.search(node.value)
        and "reference" in ast.unparse(holders[node]).lower()
    ]


@pytest.mark.parametrize(
    ("source", "lines"),
    [
        ('help="Reference model for counterfactual pricing (default: gpt-4o)."', [1]),
        ('reference_model: str = "gpt-4o"', [1]),
        ('typer.Option("gpt-4o", help="The reference model.")', [1]),
        ('primary_model: str = "gpt-4o"', []),
        ('help="A model reference such as openai/gpt-4o, or gpt-4o-mini."', []),
    ],
)
def test_the_reference_model_check_finds_the_model_only_as_a_reference(
    source: str, lines: list[int]
) -> None:
    """Verify the check below finds a literal reference model, such as the help text that named
    the default before #1672, and not another use of the same model name (#2194)."""
    assert _names_the_reference_model(ast.parse(source), "gpt-4o") == lines


def test_only_the_defaults_name_the_default_reference_model() -> None:
    """The default reference model is named in `config/defaults.py` alone, and other code reads
    `DEFAULT_AI_REFERENCE_MODEL`, so a changed default changes every use (#1672). gpt-4o, the
    default since #2194, is also the model of other settings, which are no reference."""
    source = REPO_ROOT / "src" / "devops_cli"
    defaults = source / "config" / "defaults.py"

    assert [
        f"{path.relative_to(source)}:{line}"
        for path in sorted(source.rglob("*.py"))
        if path != defaults
        if DEFAULT_AI_REFERENCE_MODEL in path.read_text(encoding="utf-8")
        for line in _names_the_reference_model(parse_python_file(path), DEFAULT_AI_REFERENCE_MODEL)
    ] == []
