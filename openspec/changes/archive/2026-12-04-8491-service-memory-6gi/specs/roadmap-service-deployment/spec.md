## MODIFIED Requirements

### Requirement: The Service container has memory for the observed growth
Container `service` of `deployment/roadmap-service` SHALL request `1536Mi` of memory and limit it to `6Gi`, and SHALL keep the CPU request `100m` with a CPU limit of `2`. The memory limit SHALL be at least 460 MiB plus 10 hours of growth at 150 MiB each hour, so the alert `RoadmapServiceMemoryNearLimit` fires before a kill. A cut of the limit SHALL wait for a quiet period with no OOM kill. The comment above `resources` SHALL say that the raise is a stopgap and SHALL link #4116, #4125 and #8491.

#### Scenario: The manifest is read
- **WHEN** `k8s/devops/roadmap-service/deployment.yaml` is read
- **THEN** the resources of container `service` are a memory request of `1536Mi`, a memory limit of `6Gi`, a CPU request of `100m` and a CPU limit of `2`

#### Scenario: The limit is cut
- **WHEN** the memory limit of container `service` is below 460 MiB plus 10 times 150 MiB
- **THEN** the test fails and its message names #4116
