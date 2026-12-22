## ADDED Requirements

### Requirement: Stateless multi-replica webhook router
`deployment/roadmap-service` SHALL run 2 replicas with `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), a `PodDisruptionBudget` with `minAvailable: 1` and `unhealthyPodEvictionPolicy: AlwaysAllow`, `topologySpreadConstraints` and `podAntiAffinity` on `kubernetes.io/hostname`, `terminationGracePeriodSeconds` of `85`, and an `emptyDir` volume at `/home/devops` without mounting `roadmap-service-home`.

#### Scenario: Validate stateless router manifests
- **WHEN** `kubectl kustomize k8s/devops`, `kubeconform -strict -ignore-missing-schemas`, and `kube-linter lint` run on the manifests
- **THEN** all checks pass with no errors, `deployment/roadmap-service` has 2 replicas and no `roadmap-service-home` claim, and `pdb.yaml` enforces `minAvailable: 1`

### Requirement: Immediate stateless router shutdown
`ServiceManager.drain_and_stop` MUST close shared window state and cancel background tasks without waiting to join workers or releasing a Lease, and `CONST_SERVICE_STOP_GRACE_SECONDS` SHALL be `85`.

#### Scenario: Stop the router while a worker is active
- **WHEN** `drain_and_stop` runs with an active worker and a Lease attached
- **THEN** it stops the worker without calling `join`, does not call `release` on the Lease, and returns `True`

#### Scenario: Two router instances share one Valkey store
- **WHEN** two router instances sharing one Valkey store receive the same signed GitHub webhook delivery
- **THEN** both answer with a 2xx status code and the consumer executes exactly once
