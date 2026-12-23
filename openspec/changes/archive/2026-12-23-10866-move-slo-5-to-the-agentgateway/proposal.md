# Proposal: #10866

## Why
SLO 5 (roadmap Service) and the dashboard `devops-roadmap-service` read Traefik series (#10866). Gateway `public` serves the route `devops/roadmap-service`, so the Traefik series get no new requests, and SLO 5 reads no data.

## What Changes
The dashboard query cases of `devops-roadmap-service`, the review fact `prometheus.ingress_codes` and the SLO 5 row of `k8s/README.md` read `agentgateway_requests_total` of the route, with the label `status`. The change `10735-agentgateway-service-queries` of the same pull request holds the spec deltas for these files, so this change has none.

## Capabilities
The capabilities of `10735-agentgateway-service-queries`. This change adds no delta.

## Impact
SLO 5 shows the real failures of the webhook route. The homelab part, dan-petty/homelab#2100, is merged. The change fits one pull request with #10735, because both change the same files.

## Feasibility
- `count(traefik_service_requests_total{service=~"devops-roadmap-service-.*"})` gives no sample.
- `agentgateway_requests_total{route="devops/roadmap-service"}` has the label `status` and counts the requests of the route.

## Existing Tool Considered
The dashboard generator and promtool of the project cover the change. It adds no code.
