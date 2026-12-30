# roadmap-stage-settings Specification

## Purpose

Ensure that a config file that still holds the old key `step_tokens` loads, and that the stage settings then have their defaults.

## Requirements

### Requirement: Pending live ConfigMap verification after merge
After the next apply of `k8s/devops/configmap.yaml`, an operator SHALL confirm `kubectl get configmap devops-cli-config -n devops -o yaml` holds no `step_tokens` key.

#### Scenario: Live ConfigMap post-merge verification
- **WHEN** `k8s/devops/configmap.yaml` is applied after merge
- **THEN** the live `devops-cli-config` ConfigMap holds zero occurrences of `step_tokens`

### Requirement: A stale step_tokens key does not stop the load
The settings SHALL load when a config file still holds `roadmap.stage.step_tokens`, and SHALL ignore that key.

#### Scenario: A config file with a stale key
- **WHEN** a config file holds `roadmap.stage.step_tokens`
- **THEN** the settings load without error
