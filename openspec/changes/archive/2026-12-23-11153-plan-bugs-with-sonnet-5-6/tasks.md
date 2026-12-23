# Tasks

## 1. Behavior

- [x] 1.1 Write the promtool cases of Sonnet 5.6 and see them fail, then change the alert
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 1.2 Write the test of a Sonnet 5.6 call with no server name and see it fail, then add the two names
  - Verification: `$ uv run pytest tests/ai/spend/test_ai_spend_pricing.py tests/ai/test_pydantic_ai_profiles_and_providers.py -q`

## 2. Service config

- [x] 2.1 Change the filters and the stage task in both ConfigMaps
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py tests/roadmap/implement/test_roadmap_implement_selection.py tests/github/test_github_metrics.py -q`

## 3. Documents

- [x] 3.1 Update SECURITY.md, `docs/CLUSTER.md`, the stage page, the implement page and the alert table
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the first Sonnet plan, read the `models` count of its result line and the served model in the spend ledger, and record the cost and the model that answered on #11153.
