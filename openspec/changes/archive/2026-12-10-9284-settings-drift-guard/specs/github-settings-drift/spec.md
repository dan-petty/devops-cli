## ADDED Requirements

### Requirement: The drift stack resolver fails when no GitHub stack resolves
`devops tf drift-stacks` SHALL print the `repo` and the `path` of each `tf.stacks` entry that has a `repo` and a `path` under `tf/github/`, as a JSON list with `--json`. It SHALL compare and print the path in the normal form that `TFConfig` uses, so `./tf/github/example/` gives `tf/github/example`. When no entry qualifies, it SHALL exit 1 with a message that names `tf.stacks`, and it SHALL print nothing on standard output.

#### Scenario: No entry has a repo and a tf/github/ path
- **WHEN** `devops tf drift-stacks --json` runs with `tf.stacks` empty, or with only `{path: tf/examples/aws, repo: example/stacks}` and `{path: tf/github/dan-petty}` with no `repo`
- **THEN** the command exits 1, its message names `tf.stacks`, and standard output holds no JSON list

#### Scenario: Two entries qualify
- **WHEN** `devops tf drift-stacks --json` runs with `tf.stacks` set to `[{path: tf/github/dan-petty, repo: dan-petty/homelab}, {path: ./tf/github/example/, repo: example/settings}, {path: tf/examples/aws, repo: example/stacks}]`
- **THEN** the command exits 0 and prints the JSON list `[{"repo": "dan-petty/homelab", "path": "tf/github/dan-petty"}, {"repo": "example/settings", "path": "tf/github/example"}]`

### Requirement: A run with no GitHub stack ends Failed
A run of WorkflowTemplate `github-settings-drift` that resolves no GitHub stack SHALL end Failed, so `GitHubSettingsDriftFailed` fires. An environment with no GitHub root sets `spec.suspend: true` on the CronWorkflow in its own overlay.

#### Scenario: The live run resolves no stack
- **WHEN** the live `tf.stacks` has no entry with a `repo` and a `tf/github/` path, and a run of CronWorkflow `devops/github-settings-drift` ends
- **THEN** `kubectl -n devops get workflow <name> -o jsonpath='{.status.phase}'` prints `Failed`, the log of its `resolve` pod names `tf.stacks`, and `GitHubSettingsDriftFailed` fires

## MODIFIED Requirements

### Requirement: Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift
`k8s/devops/` SHALL provide WorkflowTemplate and CronWorkflow `github-settings-drift`, listed in `k8s/devops/kustomization.yaml`. The WorkflowTemplate SHALL resolve the stacks with `devops tf drift-stacks --json`, run parallel stack checks with `automountServiceAccountToken: true` as ServiceAccount `github-settings-drift`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `KUBE_IN_CLUSTER_CONFIG=true`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only.

#### Scenario: Manifest validation passes and stacks resolve from config
- **WHEN** `kubeconform`, `kube-linter`, and `argo-lint` validate `k8s/devops/`
- **THEN** all validators pass with nested timeouts (`tofu` < step < `activeDeadlineSeconds`) and parallel steps over `tf/github/` stacks
