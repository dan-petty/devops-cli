## MODIFIED Requirements

### Requirement: Restarts and an unavailable replica warn

`RoadmapServiceRestarted` SHALL fire when the `service` container of the Service restarted in the last 10 minutes, keep `for: 0m`, and set a `reason` label and annotation from `kube_pod_container_status_last_terminated_reason` of the same namespace, pod and container, or `Unknown` when that series is absent. Its description SHALL say the restart count increased in the last 10 minutes. `RoadmapServiceUnavailable` SHALL fire when the deployment had an unavailable replica for 10 minutes.

#### Scenario: A restart
- **WHEN** `promtool test rules` evaluates a restart count of the `service` container that increased in the 10 minutes
- **THEN** `RoadmapServiceRestarted` fires with the pod and the termination reason

#### Scenario: A single restart resolves before the incident threshold
- **WHEN** `promtool test rules` evaluates one increment of the `service` container restart count at 1 minute and at 11 minutes after the increment with the `RoadmapServiceRestarted` rule of `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** `RoadmapServiceRestarted` fires at 1 minute and has no alert at 11 minutes

#### Scenario: The description names the 10-minute window
- **WHEN** `promtool test rules` evaluates one increment of the `service` container restart count at 1 minute after the increment
- **THEN** the `description` annotation of `RoadmapServiceRestarted` says `in the last 10 minutes`

#### Scenario: An OOMKilled restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `OOMKilled`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `OOMKilled`

#### Scenario: An Error restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `Error`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `Error`

#### Scenario: A Completed restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `Completed`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `Completed`

#### Scenario: A restart with no last terminated reason series
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with no `kube_pod_container_status_last_terminated_reason` series
- **THEN** `RoadmapServiceRestarted` still fires with the annotation `reason` set to `Unknown`

#### Scenario: A rollout
- **WHEN** the deployment has no available replica for 4 minutes
- **THEN** `RoadmapServiceUnavailable` stays quiet
