# k8s-chaos Specification

## Purpose

Reports a failed pod deletion of a Kubernetes chaos resilience experiment as an error with zero affected pods instead of a pass.

## Requirements

### Requirement: chaos delete failure reports zero pods

`devops k8s chaos` SHALL stop when `kubectl delete` exits with a non-zero status, before it waits or checks the rollout. It SHALL report an error with the pod name, the kubectl error and `0 pods affected`, return `pods_affected` 0 and `recovered_successfully` false, and SHALL exit 1 in table and serialized output.

#### Scenario: Delete fails before rollout status

- **WHEN** A process fake returns exit code 1 for `kubectl delete` and exit code 0 for `kubectl rollout status`
- **THEN** the experiment returns a result with `pods_affected` 0, `recovered_successfully` false and details key `error` equal to `pod_delete_failed`, runs no rollout status command, and reports no pass

#### Scenario: The CLI reports the delete failure and exits 1

- **WHEN** The CLI runs `devops k8s chaos` with those process answers in table output, and the kubectl error holds text in square brackets
- **THEN** the command exits 1, its output holds the full kubectl error and `0 pods affected`, does not hold `Resilience experiment passed`, and the command runs no rollout status command

#### Scenario: Serialized output keeps zero pods and exits 1

- **WHEN** The CLI runs `devops k8s chaos --format json` with those process answers
- **THEN** the command exits 1 and the serialized result holds `pods_affected` 0 and `recovered_successfully` false
