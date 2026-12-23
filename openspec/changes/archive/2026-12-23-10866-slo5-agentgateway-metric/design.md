# Design

## Decisions
Replace `traefik_service_requests_total{service=~"devops-roadmap-service.*"}` and label `code` with `agentgateway_requests_total{route="devops/roadmap-service"}` and label `status` in the product repo files (`devops-roadmap-service.yaml`, `catalog.yaml`, and `k8s/README.md`).

## Rejected alternatives
Keeping the Traefik metric returns 0 series and leaves SLO 5 blind after the ingress-public gateway migration.
