# Proposal: #10866

## Why
The public tunnel moved from Traefik to `agentgateway` (`ingress-public/public`). In live Prometheus on 2026-12-23, `traefik_service_requests_total{service=~".*roadmap.*"}` returns 0 series while `agentgateway_requests_total{route="devops/roadmap-service"}` returns 10 active series with label `status` instead of `code`. SLO 5 and the project review catalog query therefore see no data.

## What Changes
Update `src/devops_cli/k8s/dashboard_queries/devops-roadmap-service.yaml`, `src/devops_cli/roadmap/project_review/catalog.yaml` (`prometheus.ingress_codes`), and the SLO 5 row in `k8s/README.md` to use `agentgateway_requests_total{route="devops/roadmap-service"}` with label `status`.

## Capabilities
- `slo5-agentgateway-metric`: SLO 5 queries and review catalog read agentgateway request metrics.

## Impact
Project review and dashboard query tests track live roadmap Service ingress traffic again. The `dan-petty/homelab` `services.toml` entry and regenerated dashboard/rules remain in the homelab repository.

## Feasibility
Confirmed against live Prometheus (`agentgateway_requests_total{route="devops/roadmap-service"}` has 10 active series; `traefik_service_requests_total` has 0).

## Existing Tool Considered
Uses existing Prometheus query catalog and dashboard query tests. No new tool is needed.
