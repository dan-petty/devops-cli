# Proposal: #8956

## Why
`k8s/devops/dashboards/kustomization.yaml` packs six Grafana dashboard JSON files into two ConfigMaps (`grafana-devops-cli-dashboards` and `grafana-devops-cli-dashboards-2`). On current `main`, `grafana-devops-cli-dashboards` renders to 275,533 bytes, which already exceeds the Kubernetes 256 KiB (262,144-byte) `kubectl.kubernetes.io/last-applied-configuration` annotation limit for client-side apply.

## What Changes
- Give each dashboard JSON file in `k8s/devops/dashboards/kustomization.yaml` its own `configMapGenerator` entry named `grafana-devops-cli-<file stem>`, keeping the shared `generatorOptions` (no hash suffix, `grafana_dashboard: "1"`, `grafana_folder: "dan-petty/devops-cli"`).
- Document the one-entry-per-file rule in `k8s/devops/dashboards/kustomization.yaml` and update the tree comment in `k8s/README.md`.
- Update OpenSpec specs `product-monitoring-content`, `roadmap-pipeline-dashboard`, and `ci-freshness` to replace references to `grafana-devops-cli-dashboards` and `two ConfigMaps` with the per-file rule and ConfigMap names.

## Capabilities
- `product-monitoring-content`: One ConfigMap `grafana-devops-cli-<file stem>` per dashboard JSON file.
- `roadmap-pipeline-dashboard`: Renders `roadmap-pipeline.json` into ConfigMap `grafana-devops-cli-roadmap-pipeline`.
- `ci-freshness`: References rendered `grafana-devops-cli-devops-cli` ConfigMap for `devops-cli.json`.

## Impact
- `k8s/devops/dashboards/kustomization.yaml`
- `k8s/README.md`
- `openspec/specs/product-monitoring-content/spec.md`
- `openspec/specs/roadmap-pipeline-dashboard/spec.md`
- `openspec/specs/ci-freshness/spec.md`

## Feasibility
Confirmed on `main`: `kubectl kustomize k8s/devops/dashboards | yq -o=json -I=0 '.' | LC_ALL=C awk '{print length($0)}'` measured `275533` and `176011` bytes before the change.

## Existing Tool Considered
kustomize `configMapGenerator` and the Grafana dashboard sidecar (`k8s-sidecar`) are already in use and support one ConfigMap per dashboard file (`kube-prometheus-stack` convention) with no new code or tool. Cost: ~15k tokens and 30 minutes for one pull request.
