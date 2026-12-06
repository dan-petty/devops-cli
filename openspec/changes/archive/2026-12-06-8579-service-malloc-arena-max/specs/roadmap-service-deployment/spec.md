## MODIFIED Requirements

### Requirement: The Service container has memory for the observed growth
Container `service` of `deployment/roadmap-service` SHALL request `1536Mi` of memory and limit it to `6Gi`, with the CPU request `100m` and the CPU limit `2`. The memory limit SHALL be at least 460 MiB plus 10 hours of growth at 150 MiB each hour, so `RoadmapServiceMemoryNearLimit` fires before a kill. A cut waits for a quiet period with no OOM kill. The comment above `resources` SHALL link #4116, #8491 and the open flat check #8579.

#### Scenario: The manifest is read
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `kubectl -n devops get deployment roadmap-service -o yaml` runs
- **THEN** container `service` sets a memory request of `1536Mi`, a memory limit of `6Gi`, a CPU request of `100m`, and a CPU limit of `2`

#### Scenario: The limit is cut
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/deployment.yaml` and `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** the container memory limit remains at least 460 MiB plus 10 times 150 MiB under #4116

## ADDED Requirements

### Requirement: The Service container caps the glibc arenas
Container `service` of `deployment/roadmap-service` SHALL set `MALLOC_ARENA_MAX` to `2` in its `env`, because the free memory of the glibc arenas of the lane threads caused the growth of the working set. The comment above the value SHALL link #8579 and #8211.

#### Scenario: The arena cap is live
- **WHEN** a pod of the merged image has run 3 hours, `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.containers[?(@.name=="service")].env[?(@.name=="MALLOC_ARENA_MAX")].value}'` runs, and `uv run devops prometheus query 'max(container_memory_working_set_bytes{namespace="devops", container="service"})'` runs at hour 1 and hour 3
- **THEN** the jsonpath prints `2`, and the working set at hour 3 is within 100 MiB of its value at hour 1 with restart count 0
