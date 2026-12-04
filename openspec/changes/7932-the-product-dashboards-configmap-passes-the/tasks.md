# Tasks

## 1. Split the dashboards into two ConfigMaps

Kind: other. Reads: `k8s/devops/dashboards/kustomization.yaml`, `openspec/specs/product-monitoring-content/spec.md`. Changes: `k8s/devops/dashboards/kustomization.yaml`.

- [ ] 1.1 Give `k8s/devops/dashboards/kustomization.yaml` a second `configMapGenerator` entry, so that `grafana-devops-cli-dashboards` holds `devops-cli.json`, `roadmap-pipeline.json` and `roadmap-service-telemetry.json` and `grafana-devops-cli-dashboards-2` holds `ai-spend.json`, `devops-ai-rag.json` and `project-metrics.json`, with the `generatorOptions` of the file unchanged
  - Verification: `$ uv run devops kustomize build k8s/devops/dashboards` passes
  - Verification: `$ grep -n grafana-devops-cli-dashboards-2 k8s/devops/dashboards/kustomization.yaml` passes

## 2. Name both ConfigMaps in the tree of the folder

Kind: other. Reads: `k8s/README.md`, `k8s/devops/dashboards/kustomization.yaml`. Changes: `k8s/README.md`.

- [ ] 2.1 Edit `k8s/README.md` so the line of `kustomization.yaml` in the tree of `dashboards/` names ConfigMaps `grafana-devops-cli-dashboards` and `grafana-devops-cli-dashboards-2` in namespace `monitoring`
  - Verification: `$ uv run devops ci docs` passes
  - Verification: `$ grep -n grafana-devops-cli-dashboards-2 k8s/README.md` passes

## Workflow follow-up

- After the release and the bump of the environment repository, a person confirms that Application `monitoring` reports `Synced` and that its event log holds no `metadata.annotations: Too long` error. The pull request of the implementation closes only the split, so it does not close #7932 until that check is done.
- #8336: a check that fails when a generated ConfigMap passes the limit of 262,144 bytes of annotations, once a standard tool measures the encoded object offline.
