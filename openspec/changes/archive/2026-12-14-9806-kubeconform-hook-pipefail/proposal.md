# Fail the kubeconform pre-commit hook when kustomize fails or renders 0 resources

## Why

The `kubeconform` pre-commit hook in `.pre-commit-config.yaml` ran `sh -c` (`dash`), where a pipeline's exit code is only the last command's exit code. When `kubectl kustomize k8s/devops` failed, `kubeconform` read an empty stdin, printed `Summary: 0 resource found parsing stdin`, and exited 0, causing a false pass in `make lint` and CI (#9806).

## What Changes

- Switch the `kubeconform` hook entry in `.pre-commit-config.yaml` from `sh -c` to `bash -c` with `set -o pipefail`.
- Capture `kubeconform` output, propagate non-zero pipeline exit codes, and exit 1 if the summary reports `0 resource` or `0 resources`.

## Existing Tool Considered

Uses `bash -c` with `set -o pipefail` and `kubeconform -summary` already present in the devcontainer and CI runners; no new tool is needed.

## Impact

- `.pre-commit-config.yaml`
- `openspec/specs/kubeconform-hook/spec.md`
