# Design: #5999

## Rule Expressions
1. `LlmGatewayNoFirstToken` (`for: 0m`, `severity: warning`):
   Computes 2xx request increase (`litellm_proxy_total_requests_metric_total{status_code=~"2..", model!=""}[30m]`) minus TTFT sample increase (`litellm_llm_api_time_to_first_token_metric_count{model!=""}[30m]`), grouped by `model`, firing when missing samples `>= 3`, plus an `unless` arm catching model groups with `>= 3` 2xx requests and no TTFT `_count` series at all.
2. `LlmGatewayFirstTokenSlow` (`for: 15m`, `severity: warning`):
   Computes `histogram_quantile(0.5, sum by (model, le) (rate(litellm_llm_api_time_to_first_token_metric_bucket{model!=""}[5m]))) > 30` so sustained stalls above 30 s fire while normal ~2 s jitter stays quiet.

## Verification
- Register `llm-gateway` and `llm_gateway_tests.yaml` in `tests/prometheus/test_k8s_monitoring_alerting.py` (`RULE_GROUP_TESTS`, `SERVED_SERIES`).
- Document `LlmGatewayNoFirstToken` and `LlmGatewayFirstTokenSlow` with non-empty `Do this` steps in `k8s/README.md`.
- Run `pytest tests/prometheus/test_k8s_monitoring_alerting.py`, `promtool test rules`, and `devops ci --only k8s`.
