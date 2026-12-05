# gateway-no-first-token-alert Specification

## Purpose

Defines Prometheus alerting rules and promtool unit tests for stalled or slow time-to-first-token responses on LLM gateway model groups (`#5999`).

## Requirements

### Requirement: Gateway first-token alerts live in rule group `llm-gateway`

`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define rule group `llm-gateway` containing `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow`, each with `severity: warning` and a matching `Do this` row in `k8s/README.md`.

#### Scenario: Promtool and k8s gates accept `llm-gateway`

- **WHEN** running `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and `promtool check rules`
- **THEN** both rules load with zero errors and every alert has a documented `Do this` step

### Requirement: Gateway stalls with missing or slow first tokens warn and healthy hours stay quiet

`LlmGatewayNoFirstToken` SHALL fire when a model group has 3 or more 2xx calls in 30 minutes without matching first-token samples (including zero TTFT series), `LlmGatewayFirstTokenSlow` MUST fire when median TTFT exceeds 30 seconds for 15 minutes, and both SHALL remain silent on healthy traffic.

#### Scenario: Promtool cases verify incident stalls and healthy hour

- **WHEN** evaluating `tests/fixtures/prometheus_rules/llm_gateway_tests.yaml` with `promtool test rules`
- **THEN** incident cases fire `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow` for `deepseek-v4.1-flash-1017` (`severity: warning`) while under-threshold and healthy cases fire nothing
