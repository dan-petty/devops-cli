# Proposal: #8462

## Why
WorkflowTemplate `devops-cli-noop` in `k8s/devops` (#7871) runs `devops --version` in the Service image, so the environment template `devops-cli-version` (`argo-workflows/workflowtemplate-version.yaml`) has no use and `dan-petty/homelab#315` deletes it. Leaving the entry in `POST_HELM_BY_STACK["infra"]` makes `deploy-stack --stack infra` and `teardown-stack --stack infra` fail with `ConfigurationError` once `dan-petty/homelab#315` removes the file.

## What Changes
- Remove `Path("argo-workflows", "workflowtemplate-version.yaml")` from `POST_HELM_BY_STACK["infra"]` in `src/devops_cli/commands/k8s/stack_lifecycle.py`, keeping `Path("object-store")`.
- Update `tests/commands/k8s/test_k8s.py` to test post-Helm missing-CRD handling against `llm`'s `servicemonitor.yaml`, test `infra` post-Helm ordering against `object-store`, and assert `deploy-stack --stack infra --dry-run` succeeds without the removed template.
- Add dated `Status History` lines to ADR 0008 and ADR 0040 recording that `devops-cli-version` is removed (not moved) and `devops-cli-noop` (#7871) is the probe.

## Capabilities
- `k8s-helm-deploy`: `POST_HELM_BY_STACK["infra"]` holds only `Path("object-store")` and `deploy-stack --stack infra --dry-run` passes without `argo-workflows/workflowtemplate-version.yaml`.

## Impact
Unblocks deleting `argo-workflows/workflowtemplate-version.yaml` in `dan-petty/homelab#315` after release.

## Feasibility
Confirmed in `src/devops_cli/commands/k8s/stack_lifecycle.py:381-385`, `tests/commands/k8s/test_k8s.py`, `docs/adr/0008`, and `docs/adr/0040`.

## Existing Tool Considered
Removes an obsolete entry in the existing `POST_HELM_BY_STACK` table; no external tool replaces it.
