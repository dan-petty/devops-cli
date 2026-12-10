# Proposal

## Why

In a pod, `devops tf init` of a root with `backend "kubernetes"` cannot read the state, so step `plan-stack` of WorkflowTemplate `devops/github-settings-drift` fails at `tofu init` (#9323 records workflow `github-settings-drift-vhhdp` of 2026-12-10 08:42 UTC, whose node `plan-stack(0:path:tf/github/dan-petty,repo:dan-petty/homelab)` is `Failed`). `tf_child_env` gives the tofu child `KUBE_IN_CLUSTER_CONFIG` (`src/devops_cli/tf/env.py:39`), but the process runner drops `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`: neither name is in `DEFAULT_ALLOWED_ENV_VARS` (`src/devops_cli/core/process.py:93-139`) and neither matches a prefix of `DEFAULT_ALLOWED_ENV_PREFIXES` (`src/devops_cli/core/process.py:146-152`). The in-cluster configuration of the backend needs both names, so `tofu init` stops with `Error: unable to load in-cluster configuration, KUBERNETES_SERVICE_HOST and KUBERNETES_SERVICE_PORT must be defined`. A second fault hides the cause: `devops tf init` runs its child with `check=True` (`src/devops_cli/commands/tf.py:165-171`), so the CLI reports only `UNEXPECTED_ERROR: Command ['tofu', 'init'] returned non-zero exit status 1.` and no error line of tofu. While the two faults hold, the issue records that no stack gets a plan, so a repository setting that a person changed outside OpenTofu stays unseen, and that the live check of #9284 cannot pass.

## What Changes

1. `src/devops_cli/tf/env.py`: `kube_backend_env` adds `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`, each with the value that the environment of the process holds, when `KUBE_IN_CLUSTER_CONFIG` holds a value that OpenTofu reads as true (`true` or `1`). `tf_child_env` calls that function only for a root that declares `backend "kubernetes"` (`src/devops_cli/tf/env.py:114`), so a root with another backend gets neither name. The generic allowlist does not change: the ambient filter of `build_subprocess_env` still drops both names, as the probe of Feasibility prints, and only the caller key that `tf_child_env` returns carries them. Rejected: add the two names to `DEFAULT_ALLOWED_ENV_VARS`, because that gives the address and the port of the API server of the pod to each child, also to each child of a root that reads no Kubernetes backend.
2. `src/devops_cli/commands/tf.py`: one helper runs a tofu child and raises `SubprocessError` with the error lines of the child, or its stdout when it writes no stderr, and with the status of the child. `devops tf init` and `devops tf plan` use it, so a failed `tofu init` or `tofu plan` prints the lines that tofu wrote in place of `UNEXPECTED_ERROR` and exits with the status of tofu, so `devops tf plan -detailed-exitcode` keeps the status 2 of a plan that holds changes and prints that plan.
3. `devops tf drift`: `read_state` (`src/devops_cli/tf/analysis.py:433`) returns the error lines of a failed `tofu show -json` beside the state, and the command prints them and exits 1. A directory with no `.terraform` keeps the message `State unavailable (run tofu init).` and exit 0, and so does a child that succeeds with no output.
4. `src/devops_cli/lang/en/messages.py` holds the message of a failed child. `SECURITY.md` names the two variables in the list of what an OpenTofu child gets for a root with `backend "kubernetes"`.

The change carries a spec delta because a consumer observes both effects: the environment of the tofu child of `devops tf init`, `devops tf plan` and `devops tf drift` changes, and the output and the exit status of a failed command change. The change fits one pull request: 5 files under `src/devops_cli/`, 4 test files, `SECURITY.md` and the generated page of the `tf` command tree.

## Capabilities

### New Capabilities

- `tf-child-process`: the OpenTofu child that `devops tf` starts: the environment that its root needs, and the error lines that a command shows when the child fails.

### Modified Capabilities

- `tf-drift`: `devops tf drift` shows the error lines of `tofu show -json` and exits 1 when that child fails, where it printed `State unavailable (run tofu init).` and exited 0.

## Impact

- `src/devops_cli/tf/env.py`: `kube_backend_env` adds the two API server variables, gated by `KUBE_IN_CLUSTER_CONFIG`; the module docstring names them.
- `src/devops_cli/tf/converge.py:529`: `kube_env` reads the same function, so the tofu child of `devops tf converge` gets the two variables in a pod as well. No line of `converge.py` changes.
- `src/devops_cli/commands/tf.py`: the new helper, its two callers, `_emit_state_error`, and the exit-1 line of the `tf_drift` docstring.
- `src/devops_cli/tf/analysis.py`: `read_state` returns the error lines of the child.
- `src/devops_cli/models/tf.py`: `StateReadResult`, beside `PlanDriftResult`.
- `src/devops_cli/lang/en/messages.py`: the message of a failed child.
- `SECURITY.md`: the list of the variables of an OpenTofu child.
- `tests/tf/test_env.py`, `tests/core/test_subprocess_env_boundary.py`, `tests/commands/test_tf.py`, `tests/tf/test_tf_analysis.py`: the tests of the three effects, and the guard that the ambient filter keeps both names out.
- No new dependency, no new command, no new option, and no new error code: the helper raises the existing `SubprocessError` (`SUBPROCESS_FAILED`, `src/devops_cli/exceptions/tools.py:53`).
- Out of scope: the other 8 sites that start a tofu child with `check=True` in `src/devops_cli/commands/tf.py` keep that call and the `UNEXPECTED_ERROR` report: `tf_apply` (`:275`), `tf_destroy` (`:325`), `tf_output` (`:380`), `tf_validate` (`:418`), `tf_fmt` (`:455`), `_run_tf_mirror_verb` (`:488`) and `deploy_cloud` (`:966` and `:974`), counted by `git grep -n 'check=True' src/devops_cli/commands/tf.py`, which prints 10 lines. The acceptance criteria of #9323 name `init`, `plan` and `drift` only.

## Feasibility

- **The cause, against OpenTofu v1.13.11** (`tofu version` prints `OpenTofu v1.13.11`). A probe of this plan built a root with `backend "kubernetes"` and ran the steps of the reproduction of #9323 under `env -i PATH=... HOME=... KUBE_IN_CLUSTER_CONFIG=true KUBERNETES_SERVICE_HOST=192.0.2.1 KUBERNETES_SERVICE_PORT=443`: `tf_child_env(root)` printed `tf_child_env keys: ['KUBE_IN_CLUSTER_CONFIG']`, and `run_subprocess(["tofu", "init", "-no-color", "-input=false"], cwd=root, env=<that>, check=False)` exited 1 with `Error: unable to load in-cluster configuration, KUBERNETES_SERVICE_HOST and KUBERNETES_SERVICE_PORT must be defined`. The same `tofu init` with the two variables in its environment reached the in-cluster configuration and stopped only on the file of the ServiceAccount, which no test host holds: `Error: open /var/run/secrets/kubernetes.io/serviceaccount/token: no such file or directory`.
- **The filter, against this tree.** A probe ran `build_subprocess_env()` under that environment and printed `filtered host: False port: False`. The same probe passed the two names as the caller override of `run_subprocess`, and the child printed `192.0.2.1|443`, so a key that `tf_child_env` returns reaches the tofu child without a change to the allowlist.
- **The true values of `KUBE_IN_CLUSTER_CONFIG`, against OpenTofu v1.13.11.** A probe ran `tofu init` once per value, 15 runs: the empty value, `true`, `TRUE`, `True`, `1`, `t`, `T`, `false`, `FALSE`, `0`, `01`, `yes`, `on`, ` 1` and `2`. Two values pass the pair: `true` and `1` read the in-cluster configuration. Four values keep it out as false: the empty value, `false`, `FALSE` and `0` read the kubeconfig and stop with `Failed to initialize kubernetes configuration: invalid configuration: no configuration has been provided`. Nine values keep it out as refused: `TRUE`, `True`, `t`, `T`, `01`, `yes`, `on`, ` 1` and `2` stop with `error setting default for "in_cluster_config": a bool is required`.
- **The second fault, against this tree.** `devops tf init` on that root printed `Initializing OpenTofu in ...` and `✗ UNEXPECTED_ERROR: Command ['tofu', 'init'] returned non-zero exit status 1.`, with no line of tofu. `devops tf plan` printed the same form for `['tofu', 'plan']`. `devops tf drift` on the same root, with `.terraform` present, printed `! State unavailable (run tofu init).` and exited 0.
- **The plan of a `-detailed-exitcode` run, against OpenTofu v1.13.11.** A probe of this plan initialized a root with one `local_file` resource and ran `tofu plan -detailed-exitcode -no-color -input=false`: it exited 2, wrote 28 lines of plan to stdout and 0 lines to stderr. So the stdout fallback of the helper is what puts the plan of a step `plan-stack` run into the log of that step, the result that the live check of #9323 reads.

## Existing Tool Considered

Alternatives check of 2026-12-10 in the issue body: verdict `none`. No open, maintained tool or library covers a scoped pass of `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` to a child, and no tool covers the error output of the child. OpenTofu itself is the tool, and it reads the two variables (the probe of Feasibility); the change adds no tool. Cost to build the same in this repository instead: about 3,000 tokens to build and 1,000 tokens to keep and fix, under 1 hour elapsed. Internal code that the change deletes: the `check=True` call and its `UNEXPECTED_ERROR` report in `tf_init` and `tf_plan`, and the `IaCState | None` return of `read_state` with the debug-only log of the child's stderr.
