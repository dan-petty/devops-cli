# Proposal: #7814 Move SearXNG and Crawl4AI to research stack

## Why
SearXNG and Crawl4AI templates currently live in `k8s/devops/` and deploy into namespace `devops` (#7814). They now live as shared bases in `dan-petty/infra` and deploy in namespace `research` via `dan-petty/homelab`, so `devops-cli` should manage `research` as its own stack, retain only `devops` cross-namespace egress rules, and point health checks, secrets, configuration defaults, alerts, and documentation to namespace `research`.

## What Changes
- Delete `k8s/devops/searxng/`, `k8s/devops/crawl4ai/`, `.github/workflows/third-party-image-scan.yml`, and `tests/gate/k8s_checks/searxng_render.py`.
- Add `k8s/devops/networkpolicy-research.yaml` allowing `roadmap-service` and `stage` Job pods egress to namespace `research`.
- Add `"research"` before `"devops"` in `CONST_K8S_STACKS` and `APPLICATIONS_BY_STACK` (`stack_lifecycle.py`), remove `devops/crawl4ai`, `devops/searxng`, and `devops/searxng-metrics-auth` from `cluster_secrets.py`, update `adopt_from` to `research/crawl4ai`, and point `searxng_check.py`, `crawl4ai_check.py`, `env.py`, `settings.py`, `help.py`, `configmap.example.yaml`, `cronjob-stage.yaml`, Prometheus rules, docs, and tests to namespace `research`.

## Capabilities
### New Capabilities
None.

### Modified Capabilities
- `k8s-searxng-check`: Forward to Service `searxng` in namespace `research` and run throwaway probe pods in namespace `research`.
- `k8s-crawl4ai-check`: Forward to Service `crawl4ai` in namespace `research` and run throwaway probe pods in namespace `research`.

## Impact
Consumers using `devops k8s deploy-stack --stack all` or `--stack research`, `devops k8s push-secrets --stack research`, `devops k8s searxng-check`, and `devops k8s crawl4ai-check` target the dedicated `research` stack/namespace. Merge after `dan-petty/infra` v0.28.0 and `dan-petty/homelab` deploy `research` so Argo CD does not prune live `devops/searxng` and `devops/crawl4ai` prematurely. The change fits one pull request.

## Feasibility
Confirmed against `uv run devops docs check`, `uv run devops k8s image-pins`, `uv run pytest -q tests/k8s/ tests/commands/k8s/ tests/invariants/ tests/prometheus/ tests/docs/ tests/ai/mcp/` (`2843 passed`), and `uv run devops ci --check --only k8s,kube-linter,docs,lint,format,actionlint,zizmor,domain`.

## Existing Tool Considered
Reuses `argoproj/argo-cd` application orchestration, `kubernetes-sigs/kustomize`, and `devops k8s` probe/secret tooling. Deletes internal workload manifests `k8s/devops/searxng/`, `k8s/devops/crawl4ai/`, workflow `.github/workflows/third-party-image-scan.yml`, and gate check `tests/gate/k8s_checks/searxng_render.py`.
