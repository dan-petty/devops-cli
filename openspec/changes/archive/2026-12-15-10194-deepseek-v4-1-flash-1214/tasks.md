# Tasks

## 1. Behavior

- [x] 1.1 Update tests and fixtures to expect `deepseek-v4.1-flash-1214`
  - Verification: `$ uv run pytest -q tests/ai/spend/test_hosted_group_prices.py tests/ai/spend/test_openrouter_reconcile.py tests/k8s/test_k8s_configmap.py`
- [x] 1.2 Replace `deepseek-v4.1-flash-1017` with `deepseek-v4.1-flash-1214` in source constants, defaults, pricing, Jev routing tiers, and cluster ConfigMaps
  - Verification: `$ uv run pytest -q tests/ai/spend/ tests/ai/client/test_agent_factory.py tests/ai/client/test_roadmap_agent_run.py tests/ai/test_jev.py tests/k8s/test_k8s_configmap.py`

## 2. Documents

- [x] 2.1 Update active documentation and living OpenSpec specifications to reference `deepseek-v4.1-flash-1214`
  - Verification: `$ uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
