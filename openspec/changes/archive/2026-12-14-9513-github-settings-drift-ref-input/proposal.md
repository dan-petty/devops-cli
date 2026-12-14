# Proposal: #9513

## Why

WorkflowTemplate `github-settings-drift` always clones the default branch of each GitHub settings repository. Operators and verification runs need to plan a settings change on a branch or tag before merging it.

## What Changes

- Add an optional `ref` parameter (default empty) to `k8s/devops/workflowtemplate-github-settings-drift.yaml` and forward it through `clone_argv` / `clone_repository` in `src/devops_cli/git/operations.py`.
- Pass `--branch <ref>` to `git clone --depth 1` when `ref` is non-empty, while keeping default-branch behavior when `ref` is empty.
- Add unit tests in `tests/git/test_git_operations.py` and `tests/k8s/test_github_settings_drift.py`.

## Capabilities

- `github-settings-drift`: allow selecting a branch or tag `ref` when running WorkflowTemplate `github-settings-drift`.

## Impact

- `src/devops_cli/git/operations.py`, `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `tests/git/test_git_operations.py`, and `tests/k8s/test_github_settings_drift.py`.

## Feasibility

Confirmed in source: `clone_repository` already shells out to `git clone --depth 1`, and the Argo WorkflowTemplate accepts optional parameters cleanly.

## Existing Tool Considered

`git clone --branch <ref>` natively supports cloning a specific branch or tag without extra dependencies.
