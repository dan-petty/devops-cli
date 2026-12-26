"""The setting `ai.price_overrides` prices a model that genai-prices does not know (#4242).

The file `pricing_overrides.json` in the data directory wins over the setting for one model. The
setting and the file merge, and `devops ai cost set-price` never copies a price of the setting
into the file. The setting holds the price of both reference models, so a new data volume needs
no hand-written file (#4244).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Generator
from pathlib import Path

import pytest
from genai_prices.data_snapshot import set_custom_snapshot
from pydantic import ValidationError

from devops_cli.ai.spend.models import ModelPricing
from devops_cli.ai.spend.pricing import PricingRegistry
from devops_cli.config.settings import AIConfig, AIPriceOverride, Settings

CHAT_MODEL = "qwen3.8:27b"
EMBEDDING_MODEL = "qwen/qwen3-embedding-8b"


@pytest.fixture(autouse=True)
def _reset_process_snapshot() -> Generator[None]:
    """Reset the genai-prices snapshot of the process before and after each test."""
    set_custom_snapshot(None)
    yield
    set_custom_snapshot(None)


def _settings(**prices: tuple[float, float]) -> Settings:
    """Settings whose `ai.price_overrides` hold `prices`, as (prompt, completion) USD per million."""
    return Settings(
        ai=AIConfig(
            price_overrides={
                model: AIPriceOverride(
                    prompt_usd_per_million=prompt, completion_usd_per_million=completion
                )
                for model, (prompt, completion) in prices.items()
            }
        )
    )


def _write_file(data_dir: Path, content: dict[str, ModelPricing]) -> None:
    """Write `pricing_overrides.json` as `devops ai cost set-price` writes it."""
    ai_dir = data_dir / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    (ai_dir / "pricing_overrides.json").write_text(
        json.dumps({name: pricing.model_dump() for name, pricing in content.items()}),
        encoding="utf-8",
    )


def test_a_setting_prices_a_model_with_an_empty_data_directory(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A model that genai-prices does not know takes the price of the setting, with no warning."""
    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{CHAT_MODEL: (0.035, 1.5)}))

    with caplog.at_level(logging.WARNING):
        pricing = registry.get_pricing(CHAT_MODEL, provider="openai")
        reference = registry.price_reference(
            CHAT_MODEL, setting="ai.reference_model", kind="chat", provider="openai"
        )

    assert (
        pricing.prompt_usd_per_million,
        pricing.completion_usd_per_million,
        reference == pricing,
        caplog.text,
    ) == (0.035, 1.5, True, "")


def test_the_cost_of_a_request_uses_the_price_of_the_setting(tmp_path: Path) -> None:
    """A request of 1 million tokens each way costs the two prices of the setting together."""
    registry = PricingRegistry(
        data_dir=tmp_path, settings=_settings(**{EMBEDDING_MODEL: (0.01, 0.0)})
    )

    cost = registry.calculate_request_cost(
        EMBEDDING_MODEL, 1_000_000, 0, server="https://api.example.com", provider="openai"
    )

    assert cost.cost_usd == 0.01


def test_a_name_in_the_setting_matches_without_regard_to_case(tmp_path: Path) -> None:
    """The registry lower-cases the name of the setting, as it does for the file."""
    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{"Qwen3.8:27B": (1.0, 2.0)}))

    assert registry.get_pricing(CHAT_MODEL, provider="openai").prompt_usd_per_million == 1.0


def test_the_file_wins_over_the_setting_for_the_same_model(tmp_path: Path) -> None:
    """A price that `set-price` saved on the volume stays in force over the price of the setting."""
    _write_file(
        tmp_path,
        {CHAT_MODEL: ModelPricing(prompt_usd_per_million=9.0, completion_usd_per_million=8.0)},
    )

    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{CHAT_MODEL: (0.035, 1.5)}))

    pricing = registry.get_pricing(CHAT_MODEL, provider="openai")
    assert (pricing.prompt_usd_per_million, pricing.completion_usd_per_million) == (9.0, 8.0)


def test_the_file_and_the_setting_merge_for_different_models(tmp_path: Path) -> None:
    """A model that only the setting names and a model that only the file names are both priced."""
    _write_file(
        tmp_path,
        {"other-model": ModelPricing(prompt_usd_per_million=3.0, completion_usd_per_million=4.0)},
    )

    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{CHAT_MODEL: (0.035, 1.5)}))

    assert (
        registry.get_pricing(CHAT_MODEL, provider="openai").prompt_usd_per_million,
        registry.get_pricing("other-model", provider="openai").prompt_usd_per_million,
        {CHAT_MODEL, "other-model"} <= set(registry.list_all_pricing()),
    ) == (0.035, 3.0, True)


def test_set_price_for_another_model_does_not_copy_the_setting_into_the_file(
    tmp_path: Path,
) -> None:
    """`set-price` saves only the prices that a person set, so the repository keeps its prices."""
    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{CHAT_MODEL: (0.035, 1.5)}))

    registry.set_custom_pricing("other-model", 3.0, 4.0)

    saved = json.loads((tmp_path / "ai" / "pricing_overrides.json").read_text(encoding="utf-8"))
    assert list(saved) == ["other-model"]


def test_set_price_for_a_model_of_the_setting_wins(tmp_path: Path) -> None:
    """A price set by hand beats the setting."""
    registry = PricingRegistry(data_dir=tmp_path, settings=_settings(**{CHAT_MODEL: (0.035, 1.5)}))
    from_setting = registry.get_pricing(CHAT_MODEL, provider="openai").prompt_usd_per_million

    registry.set_custom_pricing(CHAT_MODEL, 9.0, 8.0)
    by_hand = registry.get_pricing(CHAT_MODEL, provider="openai").prompt_usd_per_million

    assert (from_setting, by_hand) == (0.035, 9.0)


def test_a_registry_with_a_data_directory_and_no_settings_reads_no_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registry that a test builds on a temporary directory does not read the user's settings."""
    monkeypatch.setattr(
        "devops_cli.ai.spend.pricing.load_settings",
        lambda: pytest.fail("the registry must not load settings when it has a data directory"),
    )

    registry = PricingRegistry(data_dir=tmp_path)

    assert CHAT_MODEL not in registry.list_all_pricing()


def test_a_price_below_zero_is_refused() -> None:
    """A negative price is no price: the setting refuses it at load time."""
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        AIPriceOverride(prompt_usd_per_million=-1.0, completion_usd_per_million=0.0)


def test_the_setting_loads_from_a_mapping_of_the_config_file() -> None:
    """The shape of the template: a name maps to a prompt and a completion price."""
    settings = Settings.model_validate(
        {
            "ai": {
                "price_overrides": {
                    CHAT_MODEL: {"prompt_usd_per_million": 0.035, "completion_usd_per_million": 1.5}
                }
            }
        }
    )

    assert settings.ai.price_overrides[CHAT_MODEL] == AIPriceOverride(
        prompt_usd_per_million=0.035, completion_usd_per_million=1.5
    )


def test_the_setting_prices_both_reference_models_with_no_override_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The setting `ai.price_overrides` prices both reference models, so the reports show the
    savings of a new data volume that holds no `pricing_overrides.json` (#4244)."""
    settings = Settings(
        ai=AIConfig(
            reference_model=CHAT_MODEL,
            reference_embedding_model=EMBEDDING_MODEL,
            price_overrides={
                CHAT_MODEL: AIPriceOverride(
                    prompt_usd_per_million=0.035, completion_usd_per_million=1.5
                ),
                EMBEDDING_MODEL: AIPriceOverride(
                    prompt_usd_per_million=0.01, completion_usd_per_million=0.0
                ),
            },
        )
    )
    monkeypatch.setattr(
        "devops_cli.ai.spend.pricing._query_genai_prices",
        lambda *args, **kwargs: pytest.fail("the setting must price the reference models"),
    )
    registry = PricingRegistry(data_dir=tmp_path, settings=settings)

    with caplog.at_level(logging.WARNING):
        chat = registry.price_reference(
            settings.ai.reference_model,
            setting="ai.reference_model",
            kind="chat",
            provider=settings.ai.reference_provider,
        )
        embedding = registry.price_reference(
            settings.ai.reference_embedding_model,
            setting="ai.reference_embedding_model",
            kind="embedding",
            provider=settings.ai.reference_provider,
        )

    assert chat is not None, "the setting must price the chat reference model"
    assert embedding is not None, "the setting must price the embedding reference model"
    assert not (tmp_path / "ai" / "pricing_overrides.json").exists()
    assert (
        (settings.ai.reference_model, settings.ai.reference_embedding_model),
        (chat.prompt_usd_per_million, chat.completion_usd_per_million, chat.source),
        (embedding.prompt_usd_per_million, embedding.completion_usd_per_million, embedding.source),
        caplog.text,
    ) == (
        (CHAT_MODEL, EMBEDDING_MODEL),
        (0.035, 1.5, "settings:ai.price_overrides"),
        (0.01, 0.0, "settings:ai.price_overrides"),
        "",
    )


def _write_raw_overrides(data_dir: Path, content: str | bytes) -> Path:
    """Write raw bytes or text to `pricing_overrides.json` and return the path."""
    ai_dir = data_dir / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    path = ai_dir / "pricing_overrides.json"
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_a_bad_override_entry_keeps_the_valid_entries_and_warns(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A bad entry warns and names itself; the valid entries still price their models."""
    _write_raw_overrides(
        tmp_path,
        json.dumps(
            {
                "bad-model": {
                    "prompt_usd_per_million": "not-a-number",
                    "completion_usd_per_million": 1.0,
                },
                "bad-shape": "1.0",
                "good-model": {"prompt_usd_per_million": 2.0, "completion_usd_per_million": 3.0},
            }
        ),
    )

    with caplog.at_level(logging.WARNING):
        registry = PricingRegistry(data_dir=tmp_path)
        pricing = registry.get_pricing("good-model", provider="openai")

    warnings = [record.getMessage() for record in caplog.records if record.levelname == "WARNING"]
    assert pricing.prompt_usd_per_million == 2.0
    assert len(warnings) == 2
    assert "bad-model" in warnings[0]
    assert "bad-shape" in warnings[1]


@pytest.mark.parametrize("content", ["{", "[]", b"\xff"])
def test_an_unreadable_override_file_gets_a_warning_that_names_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, content: str | bytes
) -> None:
    """A file that cannot be read or holds no JSON object warns and names the file."""
    path = _write_raw_overrides(tmp_path, content)

    with caplog.at_level(logging.WARNING):
        PricingRegistry(data_dir=tmp_path)

    assert str(path) in caplog.text
