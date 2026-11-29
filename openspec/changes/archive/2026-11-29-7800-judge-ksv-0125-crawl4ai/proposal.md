# Proposal: #7800

## Why
Trivy reports `KSV-0125` (untrusted container registry) on `k8s/devops/crawl4ai/deployment.yaml` because `unclecode/crawl4ai:0.9.6@sha256:4603d7c4d69769673dfa1214fa9abbcac2a874d4d9af07d784782af528b65c68` pulls from Docker Hub rather than `ghcr.io` or `registry.k8s.io`. Alert 1259 has no built-in fix in the chart or manifest without mirroring an upstream image.

## What Changes
Add one 3-day `KSV-0125` misconfiguration entry in `.trivyignore.yaml` scoped to `k8s/devops/crawl4ai/deployment.yaml` with `expired_at: 2026-12-02` and tracking issue `#7800`.

## Capabilities
- No CLI or runtime capability changes.

## Impact
- `trivy config` skips `KSV-0125` only on `k8s/devops/crawl4ai/deployment.yaml` through `2026-12-02`.

## Feasibility
Verified locally: `trivy config --ignorefile .trivyignore.yaml --severity MEDIUM,HIGH,CRITICAL --skip-check-update --skip-dirs .venv --skip-dirs "**/node_modules" --skip-dirs tests/fixtures --format json k8s/devops/crawl4ai/deployment.yaml` reported `KSV-0125`, and `k8s/devops/crawl4ai/deployment.yaml` pins tag plus SHA-256 digest managed by Renovate.

## Existing Tool Considered
Reused `.trivyignore.yaml` (`trivy config --ignorefile .trivyignore.yaml`) per `SECURITY.md`.
