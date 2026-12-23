# scratch-disk-limit Specification

## Purpose

Ensure every container in namespace `devops` receives an `ephemeral-storage` limit even when its pod spec omits one.

## Requirements

### Requirement: Default scratch disk limit in namespace devops
`k8s/devops/limitrange.yaml` SHALL define `LimitRange` `scratch-disk` setting `defaultRequest.ephemeral-storage: 256Mi` and `default.ephemeral-storage: 10Gi` on `Container`, with no `max` cap.

#### Scenario: Manifests include LimitRange scratch-disk
- **WHEN** `k8s/devops` is built with kustomize
- **THEN** the rendered output contains `LimitRange/scratch-disk` with `defaultRequest: 256Mi` and `default: 10Gi` for `ephemeral-storage`
