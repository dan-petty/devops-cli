# Proposal

## Why

Issue #11787: the SLO `llm-gateway-requests` counts each request that the LLM gateway refuses on
purpose with HTTP 429 because a key reached its request limit as a failure. The alert
`LlmGatewayRequests` then fires when an index pass sends too many embedding requests, although the
gateway works as it should, and a person reads an incident with no fault. A provider 429, a 5xx
and a 499 are failures and must stay in the SLO.

## What Changes

- The `error_query` in `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` subtracts the failed
  requests with `exception_class="HTTPException"` and `exception_status="429"` from its error
  count. A provider 429, a 5xx and a 499 stay in the count, and so does each failed request of the
  pass-through route `/v1/systemone`.
- The `total_query` in the same spec subtracts the same key-limit refusal count from the total
  requests, so a refused request is no valid event and the ratio stays below 1.
- The description of the SLO states that a request that the gateway refuses because of a key limit
  is no error event and no valid event.
- `k8s/devops/monitoring/prometheus-rules-values.yaml` is rendered again with `sloth generate`
  from the edited spec.
- `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml` adds promtool cases: only
  key-limit refusals give no alert, 1 provider 429 error per minute gives the page and ticket
  alerts, also on the pass-through route, 5xx and 499 errors give the alert, and key-limit refusals plus provider errors
  give a 1-hour error ratio of 0.2.
- The SLO 3 row and the two `LlmGatewayRequests` rows of `k8s/README.md` name the key-limit
  refusals that the SLO leaves out.
- `src/devops_cli/k8s/catalog.py` puts each query in parentheses in the SLI text of the service
  catalog, because the two queries are now differences.
- The change alters a manifest (the SLO spec and its rendered alert rules) whose alert behavior a
  consumer observes, so it carries a spec delta for `product-monitoring-content`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `product-monitoring-content`: the gateway requests SLO error and total counts leave out key-limit
  refusals, the rendered rules match Sloth, and the README rows name the exclusion.

## Impact

The error and total events of SLO 3 `llm-gateway-requests` leave out key-limit 429 refusals. The
alert `LlmGatewayRequests` no longer fires from those refusals, and the SLO ratio counts only
caller requests that the gateway did not refuse for a key limit. The change edits the SLO spec,
the generated Prometheus values file, one promtool case file, `k8s/README.md`, and the SLI text in
`src/devops_cli/k8s/catalog.py` with its test.

## Feasibility

**Premise verdict:** holds

The repository confirms the premise. `k8s/devops/monitoring/slos/llm-gateway-requests.yaml:16-17`
counts every `litellm_proxy_failed_requests_metric_total` and
`litellm_proxy_total_requests_metric_total` series with only the health-check matcher and has no
filter on `exception_class` or `exception_status`. Issue #11787 gives the live Prometheus query
result of 2026-12-26: all 217 failed requests from 07:09 to 10:09 UTC have
`exception_class="HTTPException"` and `exception_status="429"` on the embedding model, and provider
errors carry a provider-prefixed class such as `Ollama.APIConnectionError`. With promtool 3.17.0, a
scratch case where `litellm_proxy_failed_requests_metric_total{job="llm-gateway",
exception_class="HTTPException", exception_status="429"}` rises `0+1x90` against
`litellm_proxy_total_requests_metric_total` rising `0+10x90` fires both `LlmGatewayRequests` alerts
on the committed rules (`promtool test rules` exits 0). Sloth v0.16.0 renders the committed groups
through `src/devops_cli/prometheus/slo_render.py:56-75`. The wanted result is therefore a manifest,
promtool case and document change that the checkout verifies with promtool and Sloth, with no
cluster, metric store or provider account.

## Existing Tool Considered

Sloth v0.16.0 is the SLO generator in `src/devops_cli/prometheus/slo_render.py` and renders the
alert rules from `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`. PromQL in the two Sloth
event queries covers the exclusion, so the change builds no new tool or library. It deletes no
internal code. The alternatives check recorded in issue #11787 found no new tool.
