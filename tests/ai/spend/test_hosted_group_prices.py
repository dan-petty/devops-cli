"""Each hosted gateway group has a price, and cached prompt tokens cost the cached input rate.

The Service sends every chat slot to a hosted gateway group. A group that nothing prices records
its calls at $0, so the spend counters, `devops ai cost` and the spend alerts cannot see them
(#4403). The price must not depend on a hand-set ConfigMap or file, so these tests build the
registry with no settings and no file.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from genai_prices.data_snapshot import set_custom_snapshot

from devops_cli.ai.spend.pricing import PricingRegistry
from devops_cli.config.settings import AIConfig, AIPriceOverride, Settings

# A call to the gateway in the cluster: the host is local, so only the reply names make it hosted.
_GATEWAY_CALL: dict[str, Any] = {
    "server": "llm-gateway.llm.svc.cluster.local:4000",
    "provider": "gateway",
}
# Below the 100,000-token tier of Claude Haiku 5.5, which the gateway does not price. Of the
# prompt tokens, 6,000 are cache reads and 2,000 are cache writes (#3658).
_PROMPT, _CACHED, _WRITTEN, _COMPLETION = 10_000, 6_000, 2_000, 1_000


@pytest.fixture(autouse=True)
def _reset_process_snapshot() -> Generator[None]:
    """Reset the genai-prices snapshot of the process before and after each test."""
    set_custom_snapshot(None)
    yield
    set_custom_snapshot(None)


def test_a_price_with_a_cached_input_rate_prices_cached_prompt_tokens_at_that_rate(
    tmp_path: Path,
) -> None:
    """Of 1,000,000 prompt tokens, 400,000 are new at 1.00 USD per million and 600,000 come from
    the cache of the provider at 0.10 USD per million."""
    settings = Settings(
        ai=AIConfig(
            price_overrides={
                "cached-model": AIPriceOverride(
                    prompt_usd_per_million=1.0,
                    completion_usd_per_million=2.0,
                    cache_read_usd_per_million=0.1,
                )
            }
        )
    )
    registry = PricingRegistry(data_dir=tmp_path, settings=settings)

    cost = registry.calculate_request_cost(
        "cached-model",
        1_000_000,
        0,
        cache_read_tokens=600_000,
        server="https://api.example.com",
        provider="openai",
    )

    assert cost.cost_usd == 0.46


def test_a_price_with_no_cached_input_rate_prices_cached_prompt_tokens_at_the_prompt_rate(
    tmp_path: Path,
) -> None:
    """A price that names no cached input rate keeps the prompt rate for every prompt token."""
    settings = Settings(
        ai=AIConfig(
            price_overrides={
                "plain-model": AIPriceOverride(
                    prompt_usd_per_million=1.0, completion_usd_per_million=2.0
                )
            }
        )
    )
    registry = PricingRegistry(data_dir=tmp_path, settings=settings)

    cost = registry.calculate_request_cost(
        "plain-model",
        1_000_000,
        0,
        cache_read_tokens=600_000,
        server="https://api.example.com",
        provider="openai",
    )

    assert cost.cost_usd == 1.0


def test_a_setting_for_a_hosted_group_wins_over_the_built_in_price(tmp_path: Path) -> None:
    """A person can set another price for a group in `ai.price_overrides`, as for any model."""
    settings = Settings(
        ai=AIConfig(
            price_overrides={
                "deepseek-v4.1-flash-1214": AIPriceOverride(
                    prompt_usd_per_million=1.0, completion_usd_per_million=1.0
                )
            }
        )
    )
    registry = PricingRegistry(data_dir=tmp_path, settings=settings)

    cost = registry.calculate_request_cost(
        "deepseek-v4.1-flash-1214",
        1_000_000,
        0,
        served_model="deepseek-v4.1-flash-1214",
        **_GATEWAY_CALL,
    )

    assert (cost.cost_usd, cost.pricing_source) == (1.0, "settings:ai.price_overrides")


@pytest.mark.parametrize(
    ("model", "served_model", "expected_usd"),
    [
        (
            "qwen3.8-flash",
            "openrouter/qwen/qwen3.8-flash",
            round(0.4 * 0.15 + 0.6 * 0.016 + 0.47, 8),
        ),
        (
            "qwen3.8-max-0902",
            "openrouter/qwen/qwen3.8-max-0902",
            round(0.4 * 2.0 + 0.6 * 0.25 + 6.0, 8),
        ),
    ],
)
def test_qwen_trial_groups_use_built_in_list_prices(
    tmp_path: Path, model: str, served_model: str, expected_usd: float
) -> None:
    """Both Qwen trial groups resolve built-in OpenRouter list rates with cached input (#5568)."""
    registry = PricingRegistry(data_dir=tmp_path)

    cost = registry.calculate_request_cost(
        model,
        1_000_000,
        1_000_000,
        cache_read_tokens=600_000,
        served_model=served_model,
        **_GATEWAY_CALL,
    )

    assert (round(cost.cost_usd, 8), cost.pricing_source) == (
        expected_usd,
        "builtin:hosted_group_prices",
    )


def test_auto_code_trial_group_has_no_fixed_price(tmp_path: Path) -> None:
    """`auto-code` omits a fixed price so LiteLLM records billed cost per call (#5568)."""
    registry = PricingRegistry(data_dir=tmp_path)

    cost = registry.calculate_request_cost(
        "auto-code",
        1_000_000,
        1_000_000,
        served_model="openrouter/openrouter/auto-code",
        **_GATEWAY_CALL,
    )

    assert (cost.cost_usd, cost.pricing_source) == (0.0, "unknown")


@pytest.mark.parametrize(
    ("model", "upper_bound"),
    [
        ("deepseek-v4.1-flash", True),
        ("deepseek/deepseek-v4.1-flash", True),
        ("openrouter/deepseek/deepseek-v4.1-flash", True),
        ("deepseek-v4.1-flash-1214", True),
        ("openrouter/deepseek/deepseek-v4.1-flash-1214", True),
        ("openrouter/deepseek/deepseek-v4.1-flash-1214:floor", False),
        ("qwen3.8-flash", False),
    ],
)
def test_the_flash_group_prices_record_an_upper_bound_where_their_rates_are_a_ceiling(
    tmp_path: Path, model: str, upper_bound: bool
) -> None:
    """The rates of `deepseek-v4.1-flash` are its list price, above the rates of the endpoints
    that served the group (#9244). The rates of the dated group are the `provider.max_price` of
    its gateway deployment (#10043). The retired route `:floor` keeps the exact rates of one
    endpoint, and a Qwen group records list rates that name no ceiling."""
    registry = PricingRegistry(data_dir=tmp_path)

    pricing = registry.get_pricing(model)

    assert (pricing.upper_bound, pricing.source) == (upper_bound, "builtin:hosted_group_prices")


@pytest.mark.parametrize(
    "model", ["deepseek-v4.1-flash-1214", "openrouter/deepseek/deepseek-v4.1-flash-1214"]
)
def test_the_dated_group_price_is_the_bound_that_the_gateway_enforces(
    tmp_path: Path, model: str
) -> None:
    """The order-1 deployment sets `provider.max_price` to 0.1 USD for prompt tokens and 0.5 USD
    for completion tokens. The cache-read rate is the highest one of the endpoints inside the
    bound, because `max_price` has no cache-read field (#10043)."""
    registry = PricingRegistry(data_dir=tmp_path)

    pricing = registry.get_pricing(model)

    assert (
        pricing.prompt_usd_per_million,
        pricing.completion_usd_per_million,
        pricing.cache_read_usd_per_million,
    ) == (0.1, 0.5, 0.007)


def test_the_retired_floor_route_keeps_the_exact_rates_of_its_endpoint(tmp_path: Path) -> None:
    """The route `:floor` ran on `deepinfra/fp8/flex` until 2026-11-16, so its records keep
    the rates of that endpoint (#5978)."""
    registry = PricingRegistry(data_dir=tmp_path)

    pricing = registry.get_pricing("openrouter/deepseek/deepseek-v4.1-flash-1214:floor")

    assert (
        pricing.prompt_usd_per_million,
        pricing.completion_usd_per_million,
        pricing.cache_read_usd_per_million,
    ) == (0.0784, 0.2352, 0.002352)
