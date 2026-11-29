# Proposal: #5999

## Why
On 2026-11-16 `deepseek-v4.1-flash-1017` median time to first token rose from 2 s to 150 s and then stopped emitting tokens altogether for over 5 hours (202 calls, 27 failures, 156 first-token samples) without triggering any alert because LiteLLM failure counters miss in-stream stalls.

## What Changes
- Add rule group `llm-gateway` in `k8s/devops/monitoring/prometheus-rules-values.yaml` with `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow` (`severity: warning`).
- Add promtool rule unit tests in `tests/fixtures/prometheus_rules/llm_gateway_tests.yaml` covering partial/full no-first-token stalls, slow median TTFT (> 30 s for 15m), under-threshold calls, and a healthy hour.
- Register the group, fixture, and served series in `tests/prometheus/test_k8s_monitoring_alerting.py` and add runbook `Do this` rows in `k8s/README.md`.

## Capabilities
- `gateway-no-first-token-alert`: Alerting rules and promtool verification for stalled or slow gateway first-token responses per model group.

## Impact
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `k8s/README.md`
- `tests/fixtures/prometheus_rules/llm_gateway_tests.yaml`
- `tests/prometheus/test_k8s_monitoring_alerting.py`

## Feasibility
Confirmed against `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md`, `tests/prometheus/test_k8s_monitoring_alerting.py`, and live `promtool` binary in the environment.

## Existing Tool Considered
Alternatives check of 2026-11-24 returned `none`: no open tool provides LiteLLM first-token stall alert rules and promtool cases on the recorded incident series. Building in repository config costs about 15k output tokens and 3 hours elapsed.
