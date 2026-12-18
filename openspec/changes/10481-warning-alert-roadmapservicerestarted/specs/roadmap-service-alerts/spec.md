## MODIFIED Requirements

### Requirement: Restarts and an unavailable replica warn

`RoadmapServiceRestarted` SHALL fire when the `service` container of the Service restarted in the last hour and SHALL set a `reason` label and annotation from `kube_pod_container_status_last_terminated_reason` of the same namespace, pod and container, or to `Unknown` when that series is absent. `RoadmapServiceUnavailable` SHALL fire when the deployment had an unavailable replica for 10 minutes.

#### Scenario: A restart
- **WHEN** `promtool test rules` evaluates a restart count of the `service` container that increased in the hour
- **THEN** `RoadmapServiceRestarted` fires with the pod and the termination reason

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
