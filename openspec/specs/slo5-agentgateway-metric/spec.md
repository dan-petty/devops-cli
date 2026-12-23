# slo5-agentgateway-metric Specification

## Purpose

Ensure SLO 5 and the project review catalog read live `agentgateway` request metrics for the roadmap Service.

## Requirements

### Requirement: SLO 5 queries agentgateway_requests_total
The product dashboard query cases (`devops-roadmap-service.yaml`), project review catalog metric `prometheus.ingress_codes`, and SLO 5 row of `k8s/README.md` SHALL query `agentgateway_requests_total{route="devops/roadmap-service"}` using label `status`.

#### Scenario: Review catalog counts status classes from agentgateway
- **WHEN** `prometheus.ingress_codes` executes against Prometheus
- **THEN** it groups `agentgateway_requests_total{route="devops/roadmap-service"}` by `code_class` derived from `status`
