## ADDED Requirements

### Requirement: Gateway SLO error count leaves out key-limit refusals

The `error_query` of the Sloth spec `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` SHALL
subtract the failed requests with `exception_class="HTTPException"` and `exception_status="429"`
from its error count. Every other failed request SHALL stay in the count, including a 429 with a
provider class, a 5xx and a 499.

#### Scenario: Only key-limit refusals fire no alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case of `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml`
  with `litellm_proxy_failed_requests_metric_total` series that have only
  `exception_class="HTTPException"` and `exception_status="429"`
- **THEN** the command exits 0 and the case has no `LlmGatewayRequests` alert

#### Scenario: A provider 429 fires the alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with the same number of failed requests with
  `exception_class="Ollama.APIConnectionError"` and `exception_status="429"`
- **THEN** the command exits 0 and the case has the page and ticket `LlmGatewayRequests` alerts

#### Scenario: 5xx and 499 failures fire the alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with failed requests that have `exception_status` `500` or `499`
- **THEN** the command exits 0 and the case has the `LlmGatewayRequests` alert

### Requirement: Gateway SLO total count leaves out key-limit refusals

The `total_query` of the Sloth spec `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` SHALL
subtract the same key-limit refusal count from its total of requests, so that a refused request is
no valid event and the error ratio does not exceed 1 when valid events exist.

#### Scenario: Key-limit refusals do not count in the ratio denominator

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with 5 key-limit refusals and 1 provider 429 error per minute among 10
  requests per minute
- **THEN** the command exits 0 and `slo:sli_error:ratio_rate1h` has the value 0.2, below 1, which
  leaves out the 5 refusals from both the error and total counts

### Requirement: The gateway SLO rules match the Sloth render

The `sloth-slo-*` groups of `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL match the
output of `sloth generate` for the edited spec, and the manual hook `sloth-render` SHALL report no
drift.

#### Scenario: The Sloth render hook reports no drift

- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and `k8s/devops/monitoring/prometheus-rules-values.yaml` has no diff

### Requirement: The LlmGatewayRequests rows name the excluded key-limit refusals

The `LlmGatewayRequests` rows of the Alerting table and the SLO 3 row of the Service levels table
in `k8s/README.md` SHALL name the excluded key-limit refusals with
`exception_class="HTTPException"` and `exception_status="429"`.

#### Scenario: The README alert table states what the SLO leaves out

- **WHEN** `rg -n 'LlmGatewayRequests' k8s/README.md` runs
- **THEN** the output holds rows that name `HTTPException` and `429` as excluded from the SLO
