# Tasks

## 1. Split the dashboards into two ConfigMaps

Kind: other. Reads: `k8s/devops/dashboards/kustomization.yaml`, `openspec/specs/product-monitoring-content/spec.md`, `tests/k8s/test_k8s_catalog.py`. Changes: `k8s/devops/dashboards/kustomization.yaml`, `tests/k8s/test_k8s_catalog.py`, `tests/k8s/test_empty_environment_tree.py`.

- [ ] 1.1 Give `k8s/devops/dashboards/kustomization.yaml` a second `configMapGenerator` entry, so that `grafana-devops-cli-dashboards` holds `devops-cli.json`, `roadmap-pipeline.json` and `roadmap-service-telemetry.json` and `grafana-devops-cli-dashboards-2` holds `ai-spend.json`, `devops-ai-rag.json` and `project-metrics.json`, with the `generatorOptions` of the file unchanged
  - Verification: `$ uv run devops kustomize build k8s/devops/dashboards` passes
- [ ] 1.2 Read `tests/k8s/test_k8s_catalog.py` and `tests/k8s/test_empty_environment_tree.py`, which name `kustomization.yaml` and the folder `dashboards`, and change a case of theirs only if it names the one ConfigMap of the folder
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_catalog.py tests/k8s/test_empty_environment_tree.py` passes

## 2. Name both ConfigMaps in the tree of the folder

Kind: other. Reads: `k8s/README.md`, `k8s/devops/dashboards/kustomization.yaml`. Changes: `k8s/README.md`.

- [ ] 2.1 Edit `k8s/README.md` so the line of `kustomization.yaml` in the tree of `dashboards/` names ConfigMaps `grafana-devops-cli-dashboards` and `grafana-devops-cli-dashboards-2` in namespace `monitoring`
  - Verification: `$ uv run devops ci docs` passes

## Workflow follow-up

- #8336: a check that fails when a generated ConfigMap passes the limit of 262,144 bytes of annotations, once a standard tool measures the encoded object offline.
