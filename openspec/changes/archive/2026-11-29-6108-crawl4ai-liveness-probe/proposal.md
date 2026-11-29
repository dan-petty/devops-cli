# Proposal: #6108

## Why
`k8s/devops/crawl4ai/deployment.yaml` defines startup and readiness probes on `/health` (port 11235), but has no liveness probe and suppresses `kube-linter`'s `no-liveness-probe` check with `ignore-check.kube-linter.io/no-liveness-probe`. Without a liveness probe, Kubernetes does not restart the `crawl4ai` container if Chromium or gunicorn stops answering after startup.

## What Changes
- Add a `livenessProbe` on `/health` port `11235` (`periodSeconds: 20`, `timeoutSeconds: 10`, `failureThreshold: 3`) to container `crawl4ai` in `k8s/devops/crawl4ai/deployment.yaml`.
- Remove the `ignore-check.kube-linter.io/no-liveness-probe` exception annotation from `k8s/devops/crawl4ai/deployment.yaml`.

## Capabilities

### Modified Capabilities
- `crawl4ai-service`: Add HTTP `/health` liveness probe and drop the `no-liveness-probe` kube-linter exception on the `crawl4ai` Deployment.

## Impact
`k8s/devops/crawl4ai/deployment.yaml` only.

## Feasibility
Confirmed against `k8s/devops/crawl4ai/deployment.yaml` and `kube-linter` / `k8s` CI gates.

## Existing Tool Considered
`prometheus/blackbox_exporter` (verdict `partly` in `#6108` alternatives check) probes `/health` externally for latency measurement (#6320) but does not define Kubernetes Deployment probes; this change adds the 6-line Kubernetes `livenessProbe` directly to `k8s/devops/crawl4ai/deployment.yaml`.
