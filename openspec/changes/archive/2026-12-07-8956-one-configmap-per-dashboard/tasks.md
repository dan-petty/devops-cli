# Tasks

## 1. Behavior

- [x] 1.1 Verify the two-ConfigMap render exceeds 245,760 bytes before the change (`275533` bytes measured)
  - Verification: `$ kubectl kustomize k8s/devops/dashboards | yq -o=json -I=0 '.' | LC_ALL=C awk '{print length($0)}'`
- [x] 1.2 Split `k8s/devops/dashboards/kustomization.yaml` into one `configMapGenerator` entry (`grafana-devops-cli-<file stem>`) per dashboard JSON file and verify all rendered ConfigMaps stay below 245,760 bytes
  - Verification: `$ kubectl kustomize k8s/devops/dashboards | yq -o=json -I=0 '.' | LC_ALL=C awk '{print length($0)}'`

## 2. Documents

- [x] 2.1 Update `k8s/README.md` and OpenSpec deltas (`product-monitoring-content`, `roadmap-pipeline-dashboard`, `ci-freshness`) and remove old `grafana-devops-cli-dashboards` references
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pre-commit run openspec-validate --all-files && UV_COMPILE_BYTECODE=0 uv run devops grafana dashboards lint k8s/devops/dashboards`
