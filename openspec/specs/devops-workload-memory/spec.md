# devops-workload-memory Specification

## Purpose

The memory requests and limits of the `devops` workloads follow their 7-day maximum use, with room above the Valkey `maxmemory`.

## Requirements

### Requirement: Valkey limit keeps room above maxmemory
The memory limit of the `valkey` container of `valkey-roadmap` SHALL be at least 4/3 of `maxmemory`.

#### Scenario: The rendered limit
- **WHEN** `kubectl kustomize k8s/devops/valkey-roadmap` renders the Deployment
- **THEN** the `valkey` container limit is at least 171Mi, for `maxmemory 128mb`.

### Requirement: Pending an agent after the release
7 days after the merge, no container of `browser-relay`, `mcp-server` or `valkey-roadmap` SHALL have a new OOMKilled termination.

#### Scenario: Live check of OOMKilled terminations after 7 days
- **WHEN** Earliest start: 7 days after the merge; latest start: 30 days after the merge. An agent runs `uv run devops prometheus query-range 'kube_pod_container_status_last_terminated_reason{namespace="devops",reason="OOMKilled"}' --start <time of the Argo CD sync> --end <7 days after the merge> --step 60s`.
- **THEN** The command returns no series for these workloads.

### Requirement: Roadmap service keeps its memory
The container `service` of `roadmap-service` SHALL keep its memory request and limit while an OOM kill of the last 30 days shows that its 7-day maximum is too low.

#### Scenario: The rendered Deployment
- **WHEN** `kubectl kustomize k8s/devops/roadmap-service` renders the Deployment
- **THEN** the `service` container requests `1536Mi` and is limited to `6Gi`.
