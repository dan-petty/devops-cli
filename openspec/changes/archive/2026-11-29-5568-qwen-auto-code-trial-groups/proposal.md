# Proposal: #5568

## Why
The gateway in `dan-petty/homelab` adds three hosted OpenRouter trial groups (`qwen3.8-flash`, `qwen3.8-max-0902`, `auto-code`), so `devops-cli` must recognize them as hosted groups, carry list prices for both Qwen groups, leave `auto-code` without a fixed price so LiteLLM records billed cost, and document the rules in `SECURITY.md` and `k8s/README.md`.

## What Changes
- Add `qwen3.8-flash`, `qwen3.8-max-0902`, `auto-code`, and their `openrouter/...` route forms to `CONST_AI_GATEWAY_HOSTED_MODELS` in `src/devops_cli/config/constants.py`.
- Add list pricing constants for `qwen3.8-flash` (`0.15 / 0.47 / 0.016` USD per million) and `qwen3.8-max-0902` (`2.0 / 6.0 / 0.25` USD per million) to `_HOSTED_GROUP_PRICES` in `src/devops_cli/ai/spend/pricing.py`, leaving `auto-code` without a fixed price.
- Document the three trial groups, `data_collection: deny`, `auto-code` Claude exclusion (`anthropic/*`, `*/claude-*`), and no-fixed-price billing in `SECURITY.md` item 13 and `k8s/README.md`.
- Add unit tests in `tests/ai/spend/test_hosted_group_prices.py` and `tests/config/test_settings.py`.

## Capabilities

### New Capabilities
- `gateway-trial-groups`: Registers `qwen3.8-flash`, `qwen3.8-max-0902`, and `auto-code` in hosted-model constants, spend pricing, and cluster security documentation (`dan-petty/homelab#303` owns gateway config).

### Modified Capabilities
- None.

## Impact
- `src/devops_cli/config/constants.py`: `CONST_AI_GATEWAY_HOSTED_MODELS` extended.
- `src/devops_cli/ai/spend/pricing.py`: `_HOSTED_GROUP_PRICES` extended for Qwen groups only.
- `SECURITY.md` and `k8s/README.md`: hosted model rules updated.
- `tests/ai/spend/test_hosted_group_prices.py` and `tests/config/test_settings.py`: tests added.

## Feasibility
Confirmed against `src/devops_cli/ai/spend/pricing.py:84-93`, `src/devops_cli/config/constants.py:3416-3427`, `SECURITY.md:40`, `k8s/README.md:297-300`, `tests/ai/spend/test_hosted_group_prices.py`, and `tests/config/test_settings.py`.

## Existing Tool Considered
Reuses BerriAI LiteLLM (`in-use`) and existing `PricingRegistry` / `CONST_AI_GATEWAY_HOSTED_MODELS` tables; no gateway code built in `devops-cli`.
