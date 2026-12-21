# Proposal: #10862

## Why
The Cloudflare tunnel sends the webhook traffic to the public Gateway of agentgateway (ADR 0078, #10850). Traefik public receives no request. The Ingress, the Middlewares and the Traefik rule of the network policy have no use now.

## What Changes
- Delete `k8s/devops/roadmap-service/ingress.yaml` and `middleware.yaml`.
- `roadmap-service-ingress` admits only the pods of the public Gateway.
- `docs/CLUSTER.md` describes the Gateway route and counts its answers with `agentgateway_requests_total`.
- The spec drops the three Traefik requirements and counts the answers with the Gateway series.

## Capabilities
- `roadmap-service-webhooks`: the Traefik requirements go, the runbook query and the route requirement change.

## Impact
The route has no Traefik object. The Argo CD Application `devops` prunes the Ingress and the Middlewares. The homelab host patch of the Ingress goes in a later change of that repository.

## Feasibility
The query `sum by (status) (increase(agentgateway_requests_total{route="devops/roadmap-service"}[15m]))` returns the series 202, 200, 401 and 413 on the live Prometheus. Traefik public counts 0 requests.

## Existing Tool Considered
Nothing new is built. The change deletes files.
