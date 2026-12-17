# Proposal: #10464

## Why

SLO 3 and SLO 4 count the background health checks of the LLM gateway as requests. No caller makes
these requests, and they do not fail. So the error budget reads better than what a caller gets.

## What Changes

The Sloth specs of SLO 3 and SLO 4 leave out the series of the health checks, and the rendered rules
follow.

## Capabilities

- `product-monitoring-content`: the two gateway SLOs count caller requests only.

## Impact

The error budget left of SLO 3 and SLO 4 goes down to the value of caller requests. A burn rate
alert can fire where the health checks hid it.

## Feasibility

Prometheus of one cluster, 2026-12-17, 7 days: `litellm_proxy_total_requests_metric_total` holds
about 79,600 requests, and about 28,800 of them have the alias of the health check.
`litellm_request_total_latency_metric_bucket` holds the same alias. No series of the failed requests
holds it.

## Existing Tool Considered

The specs are Sloth specs and Sloth renders the rules. A PromQL label matcher covers the need. No
new code.
