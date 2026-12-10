# Tasks

## Criteria

- A test calls the child environment of `devops tf init` with `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` in the environment. It proves that the tofu child gets the two variables. A root with no `backend "kubernetes"` does not get them.
- When the tofu child of `devops tf init`, `devops tf plan` or `devops tf drift` fails, the command shows the error lines of tofu. A test proves it with a fake tofu that writes an error line to stderr and exits 1.
- Live check after the release and the homelab tag update: node `plan-stack(...)` of the next `github-settings-drift` run is Succeeded, or Failed with a real plan diff in its log.

## 1. The in-cluster OpenTofu child gets the API server variables

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/tf/test_env.py`. The environment holds `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1`, `KUBERNETES_SERVICE_PORT=443`, `KUBE_TOKEN` and `KUBE_HOST`. For a root with `backend "kubernetes"`, `build_subprocess_env(tf_child_env(root))` holds the two API server variables and neither `KUBE_TOKEN` nor `KUBE_HOST`. For a root with `backend "local"`, the same call holds neither API server variable. `KUBE_IN_CLUSTER_CONFIG=false` gives neither.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_env.py`
- [x] 1.2 In `src/devops_cli/tf/env.py`, add the tables `_IN_CLUSTER_API_SERVER` (`CONST_K8S_SERVICE_HOST_ENV`, `KUBERNETES_SERVICE_PORT`) and `_CTY_TRUE` (`true`, `1`) beside `_KUBE_PASSED`. Make `kube_backend_env` add each API server variable with a real value when the passed `KUBE_IN_CLUSTER_CONFIG` is in `_CTY_TRUE`. Update the module docstring.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_env.py tests/k8s/test_github_settings_drift.py`

## 2. A failed OpenTofu child shows its error lines

Kind: behavior.

- [x] 2.1 Add the failing tests to `tests/commands/test_tf.py`. A fake `tofu` writes `Error: unable to load in-cluster configuration` to stderr and exits 1: `devops tf init` and `devops tf plan` exit 1 with that line in the output. A fake `tofu` writes a plan line to stdout and exits 2: `devops tf plan <dir> -detailed-exitcode` exits 2 with that line in the output. A `tofu` that PATH no longer holds when the child starts makes `devops tf init` show the missing dependency error.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_tf.py`
- [x] 2.2 Add the failing test to `tests/tf/test_tf_analysis.py`. A fake `tofu` writes the same error line to stderr and exits 1 or 2. `devops tf drift` in a directory with `.terraform` then exits 1 with that line in the output. Change the drift part of `test_cli_graph_and_drift_uninitialized_and_state_error`. For a failed `tofu show -json`, it expected exit 0 and `state_present: false`. It now expects exit 1 and a JSON report with the error lines in `state_error`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 2.3 Add `child_failed` to `TfErrorMessages` of `src/devops_cli/lang/en/errors.py`. Add `tofu_failure(result, cmd)` to `src/devops_cli/tf/analysis.py`: a `SubprocessError` with the message, `command`, `stderr` and `exit_code` of the child, and the error lines from `_subprocess_error_text`. Make `read_state` raise it when `tofu show -json` exits non-zero. In `devops tf drift`, catch it, show the error and exit 1. In JSON, the error goes to `state_error`, a new field of `IaCDriftReport`. Name the state read error under exit code 1 in the help of `devops tf drift`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 2.4 Add `_run_tofu(cmd, target, env)` to `src/devops_cli/commands/tf.py`. It calls `run_subprocess` with `check=True`, so the span of a failed child keeps its error sample. It raises `tofu_failure` for a `CalledProcessError` and `DependencyError` for a `FileNotFoundError`. Use it at each OpenTofu call of the file (`init`, `plan`, `apply`, `destroy`, `output`, `validate`, `fmt`, the mirror verbs and `deploy-cloud`). Remove the `if result.returncode == 0` tests.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf`
  - Verification: `$ test "$(git grep -h -c "check=True," src/devops_cli/commands/tf.py)" -eq 1`
- [x] 2.5 Regenerate the documents, because the change adds a message under `src/devops_cli/lang/`.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 3. The security document names the new child variables

Kind: documents.

- [x] 3.1 In the `devops tf` paragraph of `SECURITY.md`, name `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` as variables of the OpenTofu child of a root with `backend "kubernetes"` when `KUBE_IN_CLUSTER_CONFIG` is `true` or `1`.
  - Verification: `$ git grep -n -F "KUBERNETES_SERVICE_PORT" SECURITY.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up (after the merge)

These checks run after the merge, the release and the homelab tag update.

- Pending an agent: after the release and the homelab tag update of the runner image, read the newest `github-settings-drift` run. Read it no earlier than the first scheduled run and no later than the end of the workflow log retention window. Run `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift --sort-by=.metadata.creationTimestamp`. Read node `plan-stack(...)` of the newest run with `kubectl -n devops get workflow <name> -o jsonpath='{.status.nodes}'` and its log with `kubectl -n devops logs <pod> -c main`. The check passes only when the node is `Succeeded`, or `Failed` with a real plan diff in its log. If the node fails with another OpenTofu error, the check does not pass. Then file an issue, or comment on an open issue, with the error lines. Post the phase and the log lines in one comment on #9323 and on #9284.
- The capture of the output of a `devops tf` command that succeeds (for example `devops tf plan`, `devops tf show` and `devops tf state list` print no OpenTofu output) is no part of this change: #9327.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
