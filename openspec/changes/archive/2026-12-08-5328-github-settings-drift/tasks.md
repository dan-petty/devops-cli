# Tasks

## 1. Red tests

- [x] 1.1 Write failing tests covering `TFStackConfig.repo` (optional + JSON serialization), `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` token propagation for `tofu` plans/drift, `github-settings-drift` WorkflowTemplate/CronWorkflow manifests + `kustomization.yaml`, and `promtool` alert cases for `GitHubSettingsDriftFailed`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/k8s/test_github_settings_drift.py tests/tf/test_access.py tests/tf/test_env.py -q`

## 2. Implementation

- [x] 2.1 Add optional `repo` to `TFStackConfig`, Pydantic JSON serialization to `devops config get --json`, and `service.github_app.drift_check` token propagation to `src/devops_cli/tf/access.py`, `src/devops_cli/tf/env.py`, and `src/devops_cli/commands/tf.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/tf/ tests/commands/test_config.py -q`
- [x] 2.2 Add `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/cronworkflow-github-settings-drift.yaml`, `k8s/devops/kustomization.yaml` entries, and `GitHubSettingsDriftFailed` rule + promtool cases
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pre-commit run kubeconform --hook-stage manual --all-files && UV_COMPILE_BYTECODE=0 uv run pre-commit run kube-linter --hook-stage manual --all-files && UV_COMPILE_BYTECODE=0 uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 3. Documents and OpenSpec

- [x] 3.1 Update `k8s/README.md`, regenerate configuration docs (`devops docs generate`), archive this OpenSpec change, and verify `devops docs check` and `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 make lint`

## Workflow follow-up

- Pending a person after the merge: add the `tf/github/dan-petty` (`dan-petty/infra`) entry to `tf.stacks` in the `devops` Application overrides in `dan-petty/homelab`, verify exit 2 on an out-of-band setting change and exit 0 on restore, and confirm 7 clean nights.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
