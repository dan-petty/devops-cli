## MODIFIED Requirements

### Requirement: The Service container caps the glibc arenas
Container `service` of `deployment/roadmap-service` SHALL set `MALLOC_ARENA_MAX` to `2` in its `env`, because the free memory of the glibc arenas of the threads caused the growth of the working set. The comment above the value SHALL link #8579 and #8211.

#### Scenario: The arena cap is live
- **WHEN** a pod of the merged image has run 3 hours, `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.containers[?(@.name=="service")].env[?(@.name=="MALLOC_ARENA_MAX")].value}'` runs, and `uv run devops prometheus query 'max(container_memory_working_set_bytes{namespace="devops", container="service"})'` runs at hour 1 and hour 3
- **THEN** the jsonpath prints `2`, and the working set at hour 3 is within 100 MiB of its value at hour 1 with restart count 0

### Requirement: Immediate stateless router shutdown
`ServiceManager.drain_and_stop` SHALL close the shared request windows and cancel the background tasks, and SHALL wait for no row, because the router runs none. `CONST_SERVICE_STOP_GRACE_SECONDS` SHALL be `85`.

#### Scenario: Stop the router
- **WHEN** a test starts a `ServiceManager` with shared request windows and calls `drain_and_stop`
- **THEN** the windows are closed, and a request that would wait for room raises the stop error

#### Scenario: Two router instances share one Valkey store
- **WHEN** two router instances sharing one Valkey store receive the same signed GitHub webhook delivery
- **THEN** both answer with a 2xx status code and the consumer executes exactly once

## REMOVED Requirements

### Requirement: One pod of the Service holds the rows
**Reason**: The Service runs no rows, so no pod needs the Lease (#4575, #11135).
**Migration**: The requirement "Stateless multi-replica webhook router" holds the pods of the Service. The sweep takes a lock for each repository.

### Requirement: The Service rolls with a surge release
**Reason**: The Service has 2 replicas and no Lease and no home volume (#4575, #11135).
**Migration**: The requirement "Stateless multi-replica webhook router" holds the rollout.
