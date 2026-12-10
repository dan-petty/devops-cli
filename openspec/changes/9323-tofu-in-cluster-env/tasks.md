# Tasks

## Criteria

- A test calls the child environment of `devops tf init` with `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` in the environment. It proves that the tofu child gets the two variables. A root with no `backend "kubernetes"` does not get them.
- When the tofu child of `devops tf init`, `devops tf plan` or `devops tf drift` fails, the command shows the error lines of tofu. A test proves it with a fake tofu that writes an error line to stderr and exits 1.
- Live check after the release and the homelab tag update: node `plan-stack(...)` of the next `github-settings-drift` run is Succeeded, or Failed with a real plan diff in its log.

## 1. The in-cluster OpenTofu child gets the API server variables

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/tf/test_env.py`: with `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1`, `KUBERNETES_SERVICE_PORT=443`, `KUBE_TOKEN` and `KUBE_HOST` in the environment, `build_subprocess_env(tf_child_env(root))` of a root with `backend "kubernetes"` holds the two API server variables and neither `KUBE_TOKEN` nor `KUBE_HOST`; the same call for a root with `backend "local"` holds neither API server variable; `KUBE_IN_CLUSTER_CONFIG=false` gives neither.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_env.py`
- [x] 1.2 In `src/devops_cli/tf/env.py`, add the tables `_IN_CLUSTER_API_SERVER` (`CONST_K8S_SERVICE_HOST_ENV`, `KUBERNETES_SERVICE_PORT`) and `_CTY_TRUE` (`true`, `1`) beside `_KUBE_PASSED`. Make `kube_backend_env` add each API server variable with a real value when the passed `KUBE_IN_CLUSTER_CONFIG` is in `_CTY_TRUE`. Update the module docstring.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_env.py tests/k8s/test_github_settings_drift.py`

## 2. A failed OpenTofu child shows its error lines

Kind: behavior.

- [x] 2.1 Add the failing tests to `tests/commands/test_tf.py`: `devops tf init` and `devops tf plan` with a fake `tofu` that writes `Error: unable to load in-cluster configuration` to stderr and exits 1 exit 1 with that line in the output; `devops tf plan <dir> -detailed-exitcode` with a fake `tofu` that writes a plan line to stdout and exits 2 exits 2 with that line in the output.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_tf.py`
- [x] 2.2 Add the failing test to `tests/tf/test_tf_analysis.py`: `devops tf drift` in a directory with `.terraform`, with a fake `tofu` that writes the same error line to stderr and exits 1, exits 1 with that line in the output. Change the drift part of `test_cli_graph_and_drift_uninitialized_and_state_error`, which expects exit 0 and `state_present: false` for a failed `tofu show -json`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 2.3 Add `child_failed` to `TfErrorMessages` of `src/devops_cli/lang/en/errors.py`. Add `tofu_failure(result, cmd)` to `src/devops_cli/tf/analysis.py`: a `SubprocessError` with the message, `command`, `stderr` and `exit_code` of the child, and the error lines from `_subprocess_error_text`. Make `read_state` raise it when `tofu show -json` exits non-zero, and name the state read error under exit code 1 in the help of `devops tf drift`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 2.4 Add `_run_tofu(cmd, target, env)` to `src/devops_cli/commands/tf.py`: it calls `run_subprocess` with `check=False` and raises `tofu_failure` on a non-zero exit code. Use it at each OpenTofu call of the file (`init`, `plan`, `apply`, `destroy`, `output`, `validate`, `fmt`, the mirror verbs and `deploy-cloud`), and remove `check=True` and the `if result.returncode == 0` tests.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf`
  - Verification: `$ ! git grep -n "check=True" src/devops_cli/commands/tf.py`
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

- Pending an agent: after the release and the homelab tag update of the runner image, run `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift --sort-by=.metadata.creationTimestamp` and read node `plan-stack(...)` of the newest run with `kubectl -n devops get workflow <name> -o jsonpath='{.status.nodes}'`. Confirm that the node is `Succeeded`, or `Failed` with a real plan diff or an OpenTofu error line that names the real cause in its log (`kubectl -n devops logs <pod> -c main`). Post the phase and the log lines in one comment on #9323 and on #9284.
- The capture of the output of a `devops tf` command that succeeds (for example `devops tf plan`, `devops tf show` and `devops tf state list` print no OpenTofu output) is no part of this change: #9327.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
