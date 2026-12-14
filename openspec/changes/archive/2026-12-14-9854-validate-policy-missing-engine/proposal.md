# Fail k8s validate-policy when the policy engine did not run

## Why

`validate_k8s_policy` in `src/devops_cli/k8s/policy.py` ran `kyverno` or `opa` with `check=False` and counted only parsed rule results from stdout, so a missing binary or engine error left `failed_count == 0` and caused `devops k8s validate-policy` to print a false pass and exit 0 (#9854).

## What Changes

- Raise `KubernetesError` in `validate_k8s_policy` when the engine exits 127 (binary not found on PATH), naming the missing tool.
- Raise `KubernetesError` in `validate_k8s_policy` when the engine exits non-zero and emits no parsed rule results, showing the engine's error output.
- Preserve existing pass/fail behavior when the engine runs and reports passing or failing rules.
- Add fail-first CLI tests in `tests/k8s/test_k8s_policy.py` covering missing `kyverno`/`opa`, engine error with no parsed rules, passing policy, and failed rule violations.

## Existing Tool Considered

No external tool changes `devops-cli`'s handling of a missing `kyverno` or `opa` binary; the fix stays in `src/devops_cli/k8s/policy.py` and `tests/k8s/test_k8s_policy.py`.

## Impact

- `src/devops_cli/k8s/policy.py`
- `tests/k8s/test_k8s_policy.py`
- `openspec/specs/k8s-policy-validation/spec.md`
