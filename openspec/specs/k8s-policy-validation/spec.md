# k8s-policy-validation Specification

## Purpose

Kubernetes admission policy validation (`devops k8s validate-policy`) fails closed when its configured policy engine binary (`kyverno` or `opa`) is missing or fails without emitting rule results, preventing false passes.

## Requirements

### Requirement: Missing policy engine binary fails validate-policy
`validate_k8s_policy` SHALL raise `KubernetesError` naming the missing engine executable when `kyverno` or `opa` is not found on PATH (`returncode == 127`), so `devops k8s validate-policy` exits non-zero and never reports a pass.

#### Scenario: Missing kyverno or opa binary
- **WHEN** `devops k8s validate-policy` runs with `--engine kyverno` or `--engine opa` and the binary is missing (`returncode == 127`)
- **THEN** the command exits non-zero, names the missing binary, and prints no passing message

### Requirement: Policy engine error with no parsed rules fails validate-policy
`validate_k8s_policy` SHALL raise `KubernetesError` carrying the engine error output when the engine exits non-zero and produces no parsed rule results, while preserving normal pass/fail reporting when rule results are parsed.

#### Scenario: Engine exits non-zero without rule results
- **WHEN** `kyverno` exits 1 with stderr `error: failed to load policy` and empty stdout
- **THEN** `devops k8s validate-policy` exits non-zero and includes `error: failed to load policy` in its output
