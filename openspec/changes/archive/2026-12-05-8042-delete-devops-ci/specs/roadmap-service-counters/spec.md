## MODIFIED Requirements

### Requirement: Prometheus scrapes the Service on its metrics port
The Service pod SHALL carry the annotation `prometheus.io/port` with the value of `CONST_SERVICE_METRICS_PORT` and a container port `metrics` on that port. The NetworkPolicy of the pod SHALL admit that port, and not port 8000, from namespace `monitoring`.

#### Scenario: The manifests of the scrape
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the check passes with the annotation `prometheus.io/port: "8001"`, the container port `metrics` and the ingress rule for TCP 8001 from `monitoring`
