# Tasks

## 1. Hosted Group Constants and Pricing

- [x] 1.1 Write failing tests for trial group names and Qwen/`auto-code` pricing in `tests/config/test_settings.py` and `tests/ai/spend/test_hosted_group_prices.py`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/ai/spend/test_hosted_group_prices.py tests/config/test_settings.py`
- [x] 1.2 Update `CONST_AI_GATEWAY_HOSTED_MODELS` and `_HOSTED_GROUP_PRICES`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/ai/spend/test_hosted_group_prices.py tests/config/test_settings.py`

## 2. Documents

- [x] 2.1 Document the trial groups and rules in `SECURITY.md` item 13 and `k8s/README.md`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`
