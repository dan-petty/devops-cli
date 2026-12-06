# Proposal: #8594

## Why
`openspec/specs/repos-drift-alerts/spec.md:12` names `uv run devops ci --check --only k8s`, a command deleted in #8578. Readers and operators cannot run the named Kubernetes check against `k8s/devops/`.

## What Changes
- Replace `uv run devops ci --check --only k8s` in `openspec/specs/repos-drift-alerts/spec.md` with `uv run pre-commit run kube-linter --hook-stage manual --all-files`.

## Capabilities
- `repos-drift-alerts`: Update the manifest check command to `uv run pre-commit run kube-linter --hook-stage manual --all-files`.

## Impact
- `openspec/specs/repos-drift-alerts/spec.md`

## Feasibility
Confirmed against `openspec/specs/repos-drift-alerts/spec.md:12` on `origin/main` (`78bb16ddd`) and the existing `kube-linter` hook configuration.

## Existing Tool Considered
The alternatives check returned `not-applicable` because this is a documentation-only spec command rename.
