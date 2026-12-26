# Design

## Context

See `proposal.md` for the motivation. `k8s/devops/monitoring/slos/llm-gateway-requests.yaml:16-17`
defines the `error_query` and `total_query` of SLO 3. Both select series with
`api_key_alias!="litellm-internal-health-check"` and no `exception_class` or `exception_status`
matcher. `src/devops_cli/prometheus/slo_render.py:56-75` renders the groups with Sloth v0.16.0,
and the manual hook `sloth-render` in `.pre-commit-config.yaml:439-447` splices them into
`k8s/devops/monitoring/prometheus-rules-values.yaml`. The promtool worker in
`tests/prometheus/test_k8s_monitoring_alerting.py:818-850` runs the cases of
`tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml` against those groups.

Issue #11787 reports the live label values: a gateway key-limit refusal has
`exception_class="HTTPException"` and `exception_status="429"`, while a provider error has a
provider-prefixed class such as `Ollama.APIConnectionError`; all 217 failed requests in the
2026-12-26 incident window have the gateway class and status 429. Promtool 3.17.0 on the committed
rules confirms that a `litellm_proxy_failed_requests_metric_total` series with those two labels
rising `0+1x90` among `0+10x90` total requests fires both `LlmGatewayRequests` alerts.

## Goals / Non-Goals

**Goals:**

- Remove only failed requests with `exception_class="HTTPException"` and
  `exception_status="429"` from the error count and the total count of SLO 3.
- Keep a provider 429, a 5xx and a 499 in the error count.
- Keep the committed rules equal to the Sloth render and state the exclusion in `k8s/README.md`.

**Non-Goals:**

- Change SLO 4 `llm-gateway-latency` or the project review catalog fact
  `prometheus.gateway_availability` (`src/devops_cli/roadmap/project_review/catalog.yaml:514`).
  The issue names only the requests SLO `llm-gateway-requests`, its rendered rules and its
  README rows.
- Add a guard for a window in which every request is a key-limit refusal. Such a window has no
  valid event and a 0/0 ratio; it fires no alert, as an idle window with no events does.

## Decisions

### Subtract the refusal count from both event queries

The error query is the existing failed-request sum minus the failed-request sum with the two
refusal matchers. The total query is the existing total-request sum minus the same refusal sum,
because `litellm_proxy_total_requests_metric_total` has no `exception_class` or `exception_status`
labels. Both queries keep `api_key_alias!="litellm-internal-health-check"` on every selector.

Every `sum(...)` that takes part in the subtraction carries `or vector(0)`, for example:

```promql
(sum(increase(litellm_proxy_failed_requests_metric_total{api_key_alias!="litellm-internal-health-check"}[{{.window}}])) or vector(0))
-
(sum(increase(litellm_proxy_failed_requests_metric_total{api_key_alias!="litellm-internal-health-check", exception_class="HTTPException", exception_status="429", route!="/v1/systemone"}[{{.window}}])) or vector(0))
```

A PromQL binary subtraction with an absent side gives no sample. Without the guard, a normal
window with provider failures and no key-limit refusal has no refusal series, so the error count
becomes absent and no alert fires. A scratch render without the guards failed the provider 429 and
5xx/499 promtool cases with `got:[]`; the same cases with the guards passed. Sloth v0.16.0 renders
the guarded form without error, and the guards also keep the `sloth.dev/core/sli_rules/v1` period
record a number in a window with no refusals.

### Keep the pass-through route in the error count

LiteLLM 1.115.0 raises an error of the provider behind a pass-through endpoint as `HTTPException`
with the status of the provider. A provider 429 of the route `/v1/systemone` so has the labels of a
key-limit refusal. The refusal selectors have the matcher `route!="/v1/systemone"`, so this error
counts. A key-limit refusal on this route counts too, because no label separates the two.

### Test the queries through the existing promtool case file

`tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml` gains six cases: only
key-limit refusals (no alert), 1 provider 429 error per minute (page and ticket alerts), the same
error on the pass-through route (page and ticket alerts), a 500 and a 499 in a case each, with
`exception_class="HTTPException"` (page and ticket alerts), and 5 refusals
plus 1 provider 429 per minute among 10 requests per minute (`slo:sli_error:ratio_rate1h` equals
0.2). The last case fails if the total query leaves out the refusal count from only one side:
without the total subtraction the ratio is 0.1, and the same ratio fails if the error subtraction
drops the provider error.

### State the exclusion in the SLO text and the README rows

The SLO description states that a request refused with HTTP 429 because of a key limit is not an
error event and not a valid event. The SLO 3 row and the two `LlmGatewayRequests` rows in
`k8s/README.md:287,359-360` state the same exclusion and name `HTTPException` and `429`.

## Rejected alternatives

- **Exclude every `exception_class="HTTPException"` failure with one negative matcher.** Evidence:
  the issue acceptance criteria require a 5xx and a 499 to count as before, and the planned case
  with `exception_class="HTTPException"` and `exception_status` `500` or `499` expects the
  `LlmGatewayRequests` alert. A class-wide matcher drops those gateway failures with the 429
  refusal.
- **Exclude every status `429` failure.** Evidence: issue #11787 states that a provider error has a
  provider-prefixed class such as `Ollama.APIConnectionError`, and the required provider 429 case
  expects the page and ticket alerts. A status-only matcher drops provider rate limits.
- **Subtract the refusal count from the error query only.** Evidence: the issue acceptance requires
  the total to leave out the same requests and the 1-hour ratio to stay below 1; with 5 refusals
  and 1 provider 429 among 10 requests per minute the ratio reads 0.1 instead of 0.2 and a refused
  request stays a valid event.
- **Add a Prometheus recording rule that subtracts the refusals.** Evidence: the two Sloth event
  queries already accept PromQL and `src/devops_cli/prometheus/slo_render.py:56-75` renders them;
  a recording rule adds a group and a metric for the same subtraction that the query does.

## Risks / Trade-offs

- A window whose only requests are key-limit refusals has zero valid events and a 0/0 ratio. It
  fires no alert, as an idle window does; this change does not add a denominator guard.
- A future LiteLLM change to the label value of its own refusal (`HTTPException` or `429`) makes
  the two matchers miss. The refusals then count as errors again, and the alert fires as before this
  change. The promtool fixtures hold fixed labels, so they do not show such a change.
