# Proposal: #9323

## Why

In a pod, `devops tf init` of a root with `backend "kubernetes"` cannot read the state (#9323). `tf_child_env` gives the OpenTofu child `KUBE_IN_CLUSTER_CONFIG=true`, but `run_subprocess` removes `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from each child: the two names are not in `DEFAULT_ALLOWED_ENV_VARS` and match no prefix of `DEFAULT_ALLOWED_ENV_PREFIXES` (`src/devops_cli/core/process.py:93-151`). The in-cluster configuration of the backend needs both. Thus `tofu init` exits 1, and node `plan-stack` of WorkflowTemplate `devops/github-settings-drift` fails at each run.

A second fault hid the cause. `devops tf init` and `devops tf plan` call `run_subprocess` with `check=True` and the default `capture_output=True` (`src/devops_cli/commands/tf.py:164-171`). A failed child raises `CalledProcessError`, and the exit seam shows only `UNEXPECTED_ERROR: Command ['tofu', 'init'] returned non-zero exit status 1.`. The error lines of OpenTofu are lost. `devops tf drift` loses them too: when `tofu show -json` fails, `read_state` returns None, and the command reports "State unavailable" with exit 0 (`src/devops_cli/tf/analysis.py:451-453`).

## What Changes

- `kube_backend_env` (`src/devops_cli/tf/env.py`) adds `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment when `KUBE_IN_CLUSTER_CONFIG` is `true` or `1`, the two strings that go-cty converts to true. Only a root with `backend "kubernetes"` calls this function, so another root gets neither variable. `DEFAULT_ALLOWED_ENV_VARS` does not change.
- A failed OpenTofu child of a `devops tf` command that uses `_run_tofu` raises `SubprocessError`. The error holds the command, the exit code of the child and its error lines (its stderr, else its stdout). The command exits with the exit code of the child. `tofu plan -detailed-exitcode` with changes thus exits 2 and shows the plan.
- `devops tf drift` exits 1 with the error lines of `tofu show -json` when that child fails in an initialized directory. With JSON output, it writes a drift report with the error lines in `state_error`. A directory with no `.terraform` still reports "State unavailable".
- `SECURITY.md` names the two new variables of the child environment.
- The change alters observable command behavior and output, so it carries spec deltas for `subprocess-environment`, `tf-passthrough` and `tf-drift`.

## Capabilities

- `subprocess-environment`: ADDED requirement for the API server variables of an in-cluster OpenTofu child.
- `tf-passthrough`: ADDED requirement for the error lines of a failed OpenTofu child.
- `tf-drift`: ADDED requirement for a failed state read.

## Impact

- `src/devops_cli/tf/env.py`, `src/devops_cli/tf/analysis.py`, `src/devops_cli/commands/tf.py`, `src/devops_cli/lang/en/errors.py`.
- Tests: `tests/tf/test_env.py`, `tests/commands/test_tf.py`, `tests/tf/test_tf_analysis.py`.
- `SECURITY.md`.
- The pod of `github-settings-drift` gets the API server address of its own cluster in the OpenTofu child. The two variables hold no credential: Kubernetes sets them in each container. The ServiceAccount token stays a file that the backend reads.
- The change fits one pull request.

## Feasibility

- OpenTofu `internal/backend/remote-state/kubernetes/backend.go` (main): `in_cluster_config` is `schema.TypeBool` with `schema.EnvDefaultFunc("KUBE_IN_CLUSTER_CONFIG", false)`, and `getInitialConfig` calls `restclient.InClusterConfig()` of `k8s.io/client-go/rest` when it is true. That function returns `ErrNotInCluster` ("unable to load in-cluster configuration, KUBERNETES_SERVICE_HOST and KUBERNETES_SERVICE_PORT must be defined") when either variable is empty.
- go-cty `cty/convert/conversion_primitive.go`: a string converts to the bool true only for `"true"` and `"1"`.
- Local probe on origin/main 996dcc4fd: `_is_env_override_refused` returns False for both names, so a caller value passes through `build_subprocess_env`.
- Local repro on origin/main 996dcc4fd with a fake `tofu` that writes `Error: unable to load in-cluster configuration, ...` to stderr and exits 1: `devops tf init <dir>` prints only `✗ UNEXPECTED_ERROR: Command ['tofu', 'init'] returned non-zero exit status 1.`.

## Existing Tool Considered

Alternatives check verdict: `none` (issue body). No open, maintained tool or library covers a scoped pass of two variables through the child-environment filter of devops-cli. No tool covers the error output of its `devops tf` commands. The change edits the child environment and the error path of the project. It adds no filter and no error type: it uses `kube_backend_env`, `run_subprocess` and `SubprocessError`. Build cost: about 3,000 tokens to build and 1,000 tokens to keep and fix, under 1 hour elapsed.

Internal code that the change deletes: the 10 `run_subprocess` calls with `check=True` and the redundant `if result.returncode == 0` tests of `src/devops_cli/commands/tf.py`. One `_run_tofu` replaces them. The change also deletes the `return None` of `read_state` for a failed `tofu show -json`.
