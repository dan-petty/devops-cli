# Proposal: #7932

## Why

`k8s/devops/dashboards` generates one ConfigMap, `grafana-devops-cli-dashboards`, from all six product dashboards. A client-side apply keeps the whole object in the annotation `kubectl.kubernetes.io/last-applied-configuration`, and Kubernetes limits all annotations of one object to 262,144 bytes. At v0.264.1 that annotation encodes to 262,394 bytes, so the API server refuses the ConfigMap: the sync of Argo CD Application `monitoring` ended with `metadata.annotations: Too long: may not be more than 262144 bytes`. `devops k8s deploy-stack --stack infra` applies the folder the same way, so both apply paths are refused (#7932).

## What Changes

- `k8s/devops/dashboards/kustomization.yaml` generates two ConfigMaps from the shared `generatorOptions`: `grafana-devops-cli-dashboards` from `devops-cli.json`, `roadmap-pipeline.json` and `roadmap-service-telemetry.json`, and `grafana-devops-cli-dashboards-2` from `ai-spend.json`, `devops-ai-rag.json` and `project-metrics.json`.
- Each generated ConfigMap keeps the namespace `monitoring`, the label `grafana_dashboard: "1"`, the annotation `grafana_folder: "dan-petty/devops-cli"` and no content hash, so the Grafana sidecar loads every dashboard.
- The requirement "The product dashboards have their own generator" of spec `product-monitoring-content` names both ConfigMaps and the dashboard files of each.
- `k8s/README.md` names both ConfigMaps in the tree of the folder.
- No check measures the encoded size: the project builds no check that no standard tool expresses (#8041), and #8336 holds that check. The change carries a spec delta because the generated ConfigMaps are observable.
- The change fits one pull request. The pull request of the implementation closes only the split. The check of the live sync of Application `monitoring` is a step of a person after the release and the bump of the environment repository, and #8336 holds the size check.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `product-monitoring-content`: The product dashboards have their own generator

## Impact

- Code: `k8s/devops/dashboards/kustomization.yaml`
- Documents: `k8s/README.md`
- Tests: none

## Feasibility

- The premise holds for the release that the issue names, and the cited paths exist in the folder: "The path `k8s/devops/dashboards/kustomization.yaml` is a file of the staging commit." The probe lines of the dashboard files place them in the same folder: "These files of the commit are candidates: `k8s/devops/dashboards/roadmap-service-telemetry.json`. No commit in the history deleted or renamed it."
- The probe lines name `roadmap-pipeline.json`, `devops-cli.json` and `roadmap-service-telemetry.json` only: "The path `roadmap-pipeline.json` is no file at the root of the staging commit. These files of the commit are candidates: `k8s/devops/dashboards/roadmap-pipeline.json`. No commit in the history deleted or renamed it." and "The path `devops-cli.json` is no file at the root of the staging commit. These files of the commit are candidates: `k8s/devops/dashboards/devops-cli.json`."
- The size is measured, not assumed: `kustomize build` of the folder at v0.264.1 (`kustomize version` v5.8.3) encoded as the issue describes gives 262,394 bytes, which is 250 bytes over the limit of 262,144. No apply of that object ran against a cluster. The refusal follows from the size and from the limit in the Kubernetes source.
- The same encoding at the base commit gives about 260.4 KB, so the one ConfigMap fits today by about 1.7 KB, and by about 1.6 KB with the 98 bytes that Argo CD's tracking annotation adds to the live object: commit `136735c84` (#8280, 2026-12-03) removed 2,617 bytes from `k8s/devops/dashboards/roadmap-service-telemetry.json`. The margin is smaller than one panel, because `b749e89c` (#7881) added about 1,300 bytes to that dashboard.
- The split that the issue asks for leaves the margin at 124,950 bytes for `grafana-devops-cli-dashboards` (137,194 bytes encoded) and 138,619 bytes for `grafana-devops-cli-dashboards-2` (123,525 bytes encoded), each with the annotations that Argo CD adds.
- The first checks against the real system are `uv run devops kustomize build k8s/devops/dashboards`, which renders the two ConfigMaps offline, and `kubectl apply -k k8s/devops/dashboards --dry-run=server` on the homelab cluster, which shows that the API server accepts both objects.
- The second expected behavior of the issue, a check that fails when a generated ConfigMap passes the limit, is not in this pull request: no standard tool measures the encoded annotation offline, and the project builds no such check (`docs/TESTING.md:76`, #8041). #8336 holds that check.

## Existing Tool Considered

Kustomize `configMapGenerator` (`https://github.com/kubernetes-sigs/kustomize`), Apache-2.0, maintained, and already in use at `k8s/devops/dashboards/kustomization.yaml:27`. The alternatives check of 2026-12-04 in the issue body gives the verdict `in-use`. The change is two generator entries in one file and no code, and no internal code is deleted.

## Dependencies

None.
