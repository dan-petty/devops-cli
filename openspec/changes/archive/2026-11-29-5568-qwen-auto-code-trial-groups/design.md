# Design

## Decisions
- Register both short group names (`qwen3.8-flash`, `qwen3.8-max-0902`, `auto-code`) and OpenRouter deployment names (`openrouter/qwen/qwen3.8-flash`, `openrouter/qwen/qwen3.8-max-0902`, `openrouter/openrouter/auto-code`) in `CONST_AI_GATEWAY_HOSTED_MODELS` so local-vs-hosted detection in `pricing.py` and `ledger.py` stays consistent with existing DeepSeek entries.
- Add built-in OpenRouter list prices for `qwen3.8-flash` and `qwen3.8-max-0902` in `_HOSTED_GROUP_PRICES` under both group name and `openrouter/qwen/...` deployment name.
- Keep `auto-code` out of `_HOSTED_GROUP_PRICES` so spend tracking does not mask billed router costs with an invented or zero fixed price.

## Rejected alternatives
- **Fixed upper-bound or zero price for `auto-code`**: rejected because OpenRouter gives no fixed bound and a fixed price hides real billed cost.
- **Adding LiteLLM `model_list` config in `devops-cli`**: rejected because gateway configuration moved to `dan-petty/homelab#303`.
