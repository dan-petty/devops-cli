# Design

## Decisions

### The tf child environment passes the API server variables

`kube_backend_env` builds the backend settings of a root with `backend "kubernetes"`. When the passed `KUBE_IN_CLUSTER_CONFIG` is `true` or `1`, it also adds `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment. A placeholder or an empty value counts as unset, as for the other settings (`real_value`). The values go to `run_subprocess` as caller keys (`env=`), which `build_subprocess_env` puts on top of the filtered environment. The filter does not change, and no second filter comes in.

The table `_IN_CLUSTER_API_SERVER` holds the two names, beside `_KUBE_PASSED`. The name of the host uses `CONST_K8S_SERVICE_HOST_ENV`. The table `_CTY_TRUE` holds `"true"` and `"1"`: the closed set of strings that go-cty converts to the bool true. With another value, such as `false`, the backend does not read the in-cluster configuration, so the child gets neither variable.

### One error for a failed OpenTofu child

`tofu_failure(result, cmd)` in `src/devops_cli/tf/analysis.py` returns a `SubprocessError`. Its message is `ERRORS.tf.child_failed`: the command (`tofu init`), the exit code and the error lines. The error lines are the stderr of the child, else its stdout, through the existing `_subprocess_error_text`. The error carries `command`, `stderr` and `exit_code=result.returncode`, so the exit seam prints the message in one error line and exits with the exit code of the child. `DevOpsCLIError` masks secrets in the message.

`_run_tofu(cmd, target, env)` in `src/devops_cli/commands/tf.py` calls `run_subprocess` with `check=True`. Thus the process runner keeps the error flag and the masked error sample on the span of a failed child. `_run_tofu` changes the `CalledProcessError` into `tofu_failure`, and a `FileNotFoundError` into `DependencyError`. Each OpenTofu call of these `devops tf` commands uses it: `init`, `plan`, `apply`, `destroy`, `output`, `validate`, `fmt`, the mirror verbs and `deploy-cloud`. They all showed only `UNEXPECTED_ERROR` for a failed child, so one helper fixes the cause for each. `devops tf graph`, `devops tf drift` and `devops tf converge` keep their own error paths.

`read_state` raises `tofu_failure` when `tofu show -json` exits non-zero. A failed read is not an absent state: `devops tf drift` used to exit 0 ("no drift") for it. `devops tf drift` catches the error and exits 1, not with the exit code of the child, because its exit code 2 means drift. With JSON output, it writes an `IaCDriftReport` with `state_present` false and the error lines in the new field `state_error`, as it writes `plan_error` for a failed plan.

## Rejected alternatives

- Add the two names to `DEFAULT_ALLOWED_ENV_VARS`. Rejected: each child of devops-cli then gets the API server address, also when it uses no Kubernetes backend. `openspec/specs/subprocess-environment/spec.md` keeps the allowlist to keys that every child needs, and `src/devops_cli/tf/env.py:1-13` gives an OpenTofu child only what its root needs.
- Pass the two names with `extra_allowed_env` of `run_subprocess`. Rejected: each of the 16 `run_subprocess` calls of `src/devops_cli/commands/tf.py` (10) and `src/devops_cli/tf/analysis.py` (6) would need the key. `git grep -c "run_subprocess("` counted them. `tf_child_env` is already the one place that knows the root and the backend.
- Show the stderr of each `CalledProcessError` at the exit seam (`_failure_of` in `src/devops_cli/main.py:136`). Rejected: the seam logs such an error as a fault of devops-cli, at ERROR with a traceback. A failed OpenTofu child is a domain failure, and CONTRIBUTING.md ("Strongly Typed Domain Exceptions") asks for a `DevOpsCLIError` subclass.
- Change the default of `run_subprocess` to put stderr in the error. Rejected: it changes the error contract of each caller, and callers catch `CalledProcessError`.
- Stream the OpenTofu output to the terminal (`capture_output=False`). Rejected for this change: the issue design and the test of the issue read the error lines from the raised error. The capture of the output of a command that succeeds is a separate fault, #9327.
