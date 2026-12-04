# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the three `PriorityClass` manifests, workload priority classes, `build_job` preservation, and `roadmap-service-jobs` `priorityClassName == "batch"` rule
  - Verification: `$ uv run pytest tests/k8s/test_k8s_priority_classes.py`
- [x] 1.2 Add `k8s/devops/priorityclasses.yaml`, update `k8s/devops/kustomization.yaml`, update `roadmap-service-jobs`, and set priority classes on the CronJobs, WorkflowTemplate, and Deployment
  - Verification: `$ uv run pytest tests/k8s/test_k8s_priority_classes.py tests/k8s/test_k8s_cluster_job.py && kubectl kustomize k8s/devops | kubeconform -strict -summary -schema-location default -schema-location "https://raw.githubusercontent.com/datreeio/CRDs-catalog/b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" - && uv run devops k8s lint k8s/devops`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` with the `PriorityClass` order and mandatory `batch` class rule
  - Verification: `$ uv run devops ci --check --only docs`
