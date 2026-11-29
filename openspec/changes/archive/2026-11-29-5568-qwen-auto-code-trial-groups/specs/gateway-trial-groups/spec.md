# Specification: `gateway-trial-groups`

## Purpose

Defines hosted model constants, spend pricing behavior, and cluster documentation for the `qwen3.8-flash`, `qwen3.8-max-0902`, and `auto-code` gateway trial groups.

## ADDED Requirements

### Requirement: Hosted group constants include the three trial groups

`CONST_AI_GATEWAY_HOSTED_MODELS` SHALL include `qwen3.8-flash`, `qwen3.8-max-0902`, `auto-code`, and their OpenRouter route strings so requests and implement ladders classify them as hosted gateway groups.

#### Scenario: Settings validate hosted trial groups

- **WHEN** tests check `CONST_AI_GATEWAY_HOSTED_MODELS` and `RoadmapImplementConfig` in `tests/config/test_settings.py`
- **THEN** all three trial groups are present in `CONST_AI_GATEWAY_HOSTED_MODELS`

### Requirement: Hosted group prices cover Qwen list rates without fixing auto-code

`_HOSTED_GROUP_PRICES` SHALL store the list prices for `qwen3.8-flash` (`0.15/0.47/0.016` USD per million) and `qwen3.8-max-0902` (`2.0/6.0/0.25` USD per million) and SHALL omit any fixed price for `auto-code`.

#### Scenario: Hosted group price tests pass

- **WHEN** `pytest` runs `tests/ai/spend/test_hosted_group_prices.py`
- **THEN** both Qwen groups resolve to their built-in list rates and `auto-code` returns `pricing_source == "unknown"` with no fixed rate

### Requirement: Security and cluster docs state the trial group rules

`SECURITY.md` item 13 and `k8s/README.md` SHALL name `qwen3.8-flash`, `qwen3.8-max-0902`, and `auto-code`, the `data_collection: deny` setting, Qwen's omitted quantization filter, and `auto-code`'s Claude exclusion and billed pricing.

#### Scenario: Docs checks pass

- **WHEN** `devops ci --only docs` runs on the change
- **THEN** the docs gate exits 0
