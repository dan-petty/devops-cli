# Proposal: #4566

## Why

The roadmap jobs move onto Argo Workflows in namespace `devops` (ADR 0008, #4566). #5289 moved the controller to `devops` and gave the Workflow pods the executor account `argo-executor`. Three gaps stay. The `images` entry of Application `devops` does not set the digest of a WorkflowTemplate image, because kustomize does not know that field, so WorkflowTemplates `rag-ingest` and `infra-drift` run the untagged image. No no-op template exists to measure the item mutex `item-<repo>-<n>` on the live controller. The alert `RagIngestBehind` cannot fire when its freshness series is missing, because its expression then gives no result.

## What Changes

- `k8s/devops/kustomization.yaml` gets a `configurations` entry. Its file `k8s/devops/kustomizeconfig.yaml` names the field `spec/templates[]/container/image` of kind `WorkflowTemplate` for the `images` transformer. So the release digest reaches each template image.
- WorkflowTemplate `devops-cli-noop` in `devops` runs `devops --version` in the Service image, then waits `hold` seconds with no pod. It sets `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor`, and it holds the mutex `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}`. It is a resource of the kustomization.
- `RagIngestBehind` gets the branch `or absent(devops_cli_rag_ingest_last_success_timestamp_seconds)`. Its annotations name the repository when the alert has a `repo` label, and say that the series is missing when it has none.
- The `k8s` row checks the digest of each template image and the identity of the no-op template. A promtool case checks the alert with no series.
- `k8s/README.md` gets the section Measurement under Argo Workflows. It names `devops-cli-noop` as the no-op check and lists the results that a person records after the merge.
- This change does not remove `devops-cli-version`. #7141 and its follow-up in dan-petty/homelab own that template. The Argo CD orphan glob is dan-petty/homelab#269. The removed-field test, the `argo lint` wiring and the kustomization coverage test are #7585.

## Capabilities

### New Capabilities

- `argo-workflow-templates`: The release digest reaches each template image, and the no-op template mounts no token and holds the item mutex

### Modified Capabilities

- `rag-ingest`: The lag alert fires on a missing freshness series

## Impact

- Manifests: `k8s/devops/kustomization.yaml`, `k8s/devops/kustomizeconfig.yaml`, `k8s/devops/workflowtemplate-devops-cli-noop.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`
- Gate checks: `tests/gate/k8s_render.py`, `tests/gate/k8s_checks/devops_runtime.py`, `tests/gate/k8s_checks/argo_workflows.py`, `tests/gate/k8s_checks/telemetry_resource.py`
- Tests: `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`
- Documents: `k8s/README.md`
- The set of the template images: `kubectl kustomize k8s/devops` renders 2 WorkflowTemplates before the change, `rag-ingest` and `infra-drift`, each with 1 container template. With the change it renders 3, and each of the 3 container templates gets the digest.

## Feasibility

- kubectl v1.37.3 with kustomize v5.8.1 renders an overlay of `k8s/devops` with an `images` entry for the service image and the runner image. Before the change, the render prints `infra-drift ['ghcr.io/dan-petty/devops-cli/runner']` and `rag-ingest ['ghcr.io/dan-petty/devops-cli/service']`, with no digest.
- With the `configurations` entry in the base, the same overlay prints `rag-ingest ['ghcr.io/dan-petty/devops-cli/service:latest@sha256:0000000000000000000000000000000000000000000000000000000000000000']`. kustomize merges the transformer configuration of a base into the overlay. `kustomize edit set image` in the base folder, as Argo CD runs it, gives the same digest. The CronJob and Deployment images keep their digest.
- Before the fix, the `k8s` row fails 3 of 208 cases: the digest check on the untagged image of `infra-drift`, the identity check with no `devops-cli-noop`, and the telemetry check with no no-op container. After the fix, it passes 208 of 208, and `argo lint --offline` accepts `devops-cli-noop`.
- Before the fix, `promtool test rules` of `rag_ingest_tests.yaml` fails the case with no series: `alertname: RagIngestBehind, time: 5m` with `got:[]`. After the fix, it passes.
- The controller, the mutex with a parameter name and the 401 or 403 answer need the live cluster. A person records them after the merge, as the section Measurement of `k8s/README.md` says.

## Existing Tool Considered

The `configurations` field of kustomize (Apache-2.0, maintained, in kubectl) covers the image digest: a fieldSpec tells the built-in `images` transformer of a field that it does not know. Image Updater acts on the Application, not on the fields of a template, and a hand-written digest leaves the template off the release. Argo Workflows covers the no-op unit and the lock with its own fields: `synchronization.mutexes` with a parameter name, `automountServiceAccountToken`, `executor.serviceAccountName` and a `suspend` template. Prometheus covers the missing series with `absent()`. The change writes no engine code and deletes no internal code.
