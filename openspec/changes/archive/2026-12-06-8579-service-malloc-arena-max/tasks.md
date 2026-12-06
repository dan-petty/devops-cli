# Tasks

## 1. Set the arena cap and update the references

Kind: other. Manifest and documents.

Changes: `k8s/devops/roadmap-service/deployment.yaml`, `docs/CLUSTER.md`.

- [x] 1.1 Set `MALLOC_ARENA_MAX=2` in the `env` of container `service`, with the cause, #8579 and #8211 in the comment, and name #8579 in place of #4125 in the comment above `resources` and in `docs/CLUSTER.md`
  - Verification: `$ ! git grep -n -F -e "#4125" -- k8s/devops/roadmap-service/deployment.yaml docs/CLUSTER.md`

## 2. Validate the manifest and the documents

Kind: other. Validators.

Changes: `k8s/devops/roadmap-service/deployment.yaml`, `docs/CLUSTER.md`.

- [x] 2.1 Validate the form of the Deployment and the documents
  - Verification: `$ uv run devops k8s validate k8s/devops/roadmap-service/deployment.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run devops docs check`

## Pending after the release

- Pending an agent: after the merge, the release and the Argo CD sync of Application `devops`, run `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.containers[?(@.name=="service")].env[?(@.name=="MALLOC_ARENA_MAX")].value}'` and confirm that it prints `2`. Do not run `kubectl exec` or an exec of `devops k8s` into the Service pod: it runs near the memory limit.
- Pending an agent: when the pod of the merged image is 1 hour old and again at 3 hours (and at 6 hours if it runs that long), run `uv run devops prometheus query 'max(container_memory_working_set_bytes{namespace="devops", container="service"})'` and `uv run devops prometheus query 'max(kube_pod_container_status_restarts_total{namespace="devops", container="service"})'`. Post the values in one comment on #8579: the working set at hour 3 is within 100 MiB of hour 1 (the pod of v0.285.5 grew from 1,709 MiB to 2,315 MiB) and the restart count is 0. If the working set still grows, the next steps are, in order, a fixed `MALLOC_MMAP_THRESHOLD_`, then jemalloc through `LD_PRELOAD`.
