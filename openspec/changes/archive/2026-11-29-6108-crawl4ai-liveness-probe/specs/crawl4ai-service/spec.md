## ADDED Requirements

### Requirement: Liveness probe on the crawl4ai health route
Container `crawl4ai` in `k8s/devops/crawl4ai/deployment.yaml` MUST configure `livenessProbe` calling HTTP `/health` on port `11235` with `periodSeconds: 20`, `timeoutSeconds: 10`, and `failureThreshold: 3`, and the Deployment MUST NOT carry `ignore-check.kube-linter.io/no-liveness-probe`.

#### Scenario: kube-linter and k8s checks pass without liveness exception
- **WHEN** `uv run devops ci --check --only kube-linter,k8s` runs
- **THEN** both rows exit 0 with no `no-liveness-probe` finding on `k8s/devops/crawl4ai/deployment.yaml`
