# Tasks

## 1. Behavior: the gateway requests SLO excludes key-limit refusals

Kind: behavior. Changes: `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml`.

- [x] 1.1 Add six promtool cases to `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml`: 5 key-limit refusals per minute among 10 requests per minute give no `LlmGatewayRequests` alert; 1 provider error per minute with `exception_class="Ollama.APIConnectionError"` and `exception_status="429"` among 10 requests per minute gives the page and ticket alerts; 1 failed request per minute on the route `/v1/systemone` with `exception_class="HTTPException"` and `exception_status="429"` gives both alerts and `slo:sli_error:ratio_rate1h` the value 0.1; 1 failed request per minute with `exception_class="HTTPException"` and `exception_status="500"` gives both alerts; the same with `exception_status="499"` gives both alerts; and 5 key-limit refusals plus 1 provider 429 per minute among 10 requests per minute gives `slo:sli_error:ratio_rate1h` the value 0.2. Run the cases before task 1.2 and confirm the refusal and ratio cases fail while the provider 429 and 5xx/499 cases pass.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
- [x] 1.2 Edit `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`: state in `description` that a request that the gateway refuses with HTTP 429 because a key reached its request limit is no error event and no valid event; change `error_query` and `total_query` to subtract the increase of `litellm_proxy_failed_requests_metric_total{api_key_alias!="litellm-internal-health-check", exception_class="HTTPException", exception_status="429", route!="/v1/systemone"}` over `[{{.window}}]` from the existing sum, keeping the health-check matcher on the existing metric selectors. Put `or vector(0)` inside parentheses on every `sum(...)` on both sides of each subtraction, so an absent refusal series leaves the other side unchanged.
  - Verification: `$ uv run --no-sync python -m devops_cli.prometheus.slo_render --write`
- [x] 1.3 Render the rules and run the gateway SLO cases and the Sloth hook.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`

## 2. Checks

Kind: checks. Reads: the changed files. Changes: none.

- [x] 2.1 Run the monitoring alert tests and the repository lint target together.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ make lint`

## 3. Documents

Kind: docs. Changes: `k8s/README.md`.

- [x] 3.1 Update the SLO 3 row and both `LlmGatewayRequests` rows of `k8s/README.md`: the SLO leaves out requests that the gateway refuses with HTTP 429 because a key reached its request limit (`exception_class="HTTPException"` and `exception_status="429"`), and a provider 429, a 5xx and a 499 still count.
  - Verification: `$ rg -n 'LlmGatewayRequests.*HTTPException.*429' k8s/README.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request after every task is ticked and the checks pass: `uv run devops openspec archive 11787-the-gateway-slo-counts-its-own`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` on `origin/main` and post in one comment on #11787 that the gateway SLO promtool cases pass: only key-limit refusals fire no alert, provider 429 and 5xx/499 fire the alert, and the refusal plus provider-error case reads 0.2.
- Pending an agent: after the merge, read the rendered gateway SLO rules with `rg -n 'exception_class="HTTPException"' k8s/devops/monitoring/prometheus-rules-values.yaml` and post in one comment on #11787 that each `slo:sli_error:ratio_rate*` expression of `llm-gateway-requests` subtracts the `HTTPException` status `429` refusal count from both the error and total sides.
