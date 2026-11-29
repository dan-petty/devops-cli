# Tasks

## 1. Behavior

- [x] 1.1 Register `llm-gateway` alert group test fixture and `Do this` verification requirement
  - Verification: `pytest tests/prometheus/test_k8s_monitoring_alerting.py` and `devops ci --only k8s` fail before rules are added
- [x] 1.2 Add `llm-gateway` rule group in `k8s/devops/monitoring/prometheus-rules-values.yaml` and fixture `tests/fixtures/prometheus_rules/llm_gateway_tests.yaml`
  - Verification: `promtool check rules`, `promtool test rules`, `pytest -q tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. Documents

- [x] 2.1 Add `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow` rows with `Do this` steps to `k8s/README.md`
  - Verification: `uv run --no-sync devops ci --only k8s,docs,lint,format,openspec`
