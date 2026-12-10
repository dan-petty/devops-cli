# Design

## Context

`tf_child_env` (`src/devops_cli/tf/env.py:104-127`) returns the variables that a tofu child needs on top of the filtered environment, and `run_subprocess` merges them over that environment as the caller override (`src/devops_cli/core/process.py:240-248`), so a key of the result reaches the child whatever the allowlist holds. `kube_backend_env` (`src/devops_cli/tf/env.py:78-101`) is the one place that finds the settings of a Kubernetes backend, and 2 callers read it (`grep -rn kube_backend_env src/` prints `src/devops_cli/tf/env.py:115` and `src/devops_cli/tf/converge.py:529`): `tf_child_env` for a root that declares the backend, and `kube_env` of `devops tf converge` (`src/devops_cli/tf/converge.py:526-529`).

The three commands of the issue report a failed child in three different ways. `tf_init` and `tf_plan` call `run_subprocess(check=True)` (`src/devops_cli/commands/tf.py:165-171` and `:215-221`), so the CLI boundary maps `CalledProcessError` to `UNEXPECTED_ERROR` and prints only its `str`. `tf_drift` reads the state through `read_state` (`src/devops_cli/tf/analysis.py:433-459`), its one caller (`grep -rn 'read_state(' src/` prints `src/devops_cli/commands/tf.py:791` and the unrelated `_read_state` helpers of the roadmap and the server), which drops the stderr of a failed `tofu show -json` into a debug log and returns `None`, and the command prints `State unavailable (run tofu init).` and exits 0 (`src/devops_cli/commands/tf.py:791-794`). `read_plan_drift` already keeps the stderr of a failed `tofu plan` in `plan_error` and the command prints it and exits 1 (`analysis.py:583-589`).

## Goals / Non-Goals

**Goals:**

- A tofu child of a root with `backend "kubernetes"` gets `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` when the run reads the in-cluster configuration, so `tofu init` reads the state Secret in a pod.
- A root with no Kubernetes backend gets neither name, and the ambient filter of `build_subprocess_env` still drops both (the probe of the proposal).
- `devops tf init`, `devops tf plan` and `devops tf drift` show the error lines of a failed tofu child and exit with a non-zero status.

**Non-Goals:**

- The other 8 sites of `src/devops_cli/commands/tf.py` that start a tofu child with `check=True` keep that call and the `UNEXPECTED_ERROR` report, as D4 counts them. The acceptance criteria of #9323 name `init`, `plan` and `drift` only.
- No change to `DEFAULT_ALLOWED_ENV_VARS` or to `run_subprocess`.
- No change to the drift report, to the plan flags or to the exit status of a plan that reports changes.

## Decisions

### D1. The two API server variables come from `kube_backend_env`, gated by a true `KUBE_IN_CLUSTER_CONFIG`

`src/devops_cli/tf/env.py` holds two tables beside `_KUBE_PASSED` (line 39), each with the reason it holds its members:

```python
# The values of `KUBE_IN_CLUSTER_CONFIG` that OpenTofu reads as true. OpenTofu converts the
# setting to a bool, so it reads `true` and `1` only (probe of v1.13.11: `TRUE`, `t` and `yes`
# stop with `a bool is required`).
_KUBE_IN_CLUSTER_TRUE: Final[frozenset[str]] = frozenset({"true", "1"})
# The two names of the in-cluster configuration. The backend reads them, and neither holds a
# credential: they name the address and the port of the API server of the pod's own cluster.
_KUBE_IN_CLUSTER_API_SERVER: Final[tuple[str, ...]] = (
    "KUBERNETES_SERVICE_HOST",
    "KUBERNETES_SERVICE_PORT",
)
```

`kube_backend_env` adds them after the `_KUBE_PASSED` comprehension (line 84), with `real_value` for each name, so an empty value and a placeholder count as unset as they do for the other settings:

```python
    if real_value(environ.get("KUBE_IN_CLUSTER_CONFIG")) in _KUBE_IN_CLUSTER_TRUE:
        env.update(
            {
                name: value
                for name in _KUBE_IN_CLUSTER_API_SERVER
                if (value := real_value(environ.get(name)))
            }
        )
```

`real_value` returns `None` for a value that is empty or a placeholder, and `None in _KUBE_IN_CLUSTER_TRUE` is false, so the gate needs no second test. The module docstring of `env.py` (lines 1-14) names the two variables in its first bullet. `tf_child_env` changes in no line: it calls `kube_backend_env` only inside `if declares_kubernetes_backend(directory)` (line 114), so a root with `backend "local"` gets neither name. `kube_env` of `devops tf converge` reads the same function, so its tofu child gets the two names in a pod as well, and no line of `converge.py` changes.

A guard test beside `test_an_isolated_child_gets_no_refused_key_from_the_environment` (`tests/core/test_subprocess_env_boundary.py:304`) keeps the pair out of the ambient environment. It sets both names with `monkeypatch.setenv`, calls `build_subprocess_env(env={"EXAMPLE_FLAG": "on"})`, and asserts that neither name is in the result. That test passes before and after the change, and it holds the decision that the pair does not join `DEFAULT_ALLOWED_ENV_VARS`.

### D2. One helper runs a tofu child and raises `SubprocessError` with the error lines of the child

`src/devops_cli/commands/tf.py` gains a helper above `tf_init`:

```python
def _run_tofu_child(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None,
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
) -> None:
    """Run an OpenTofu child and raise `SubprocessError` with its own error lines when it fails."""
    try:
        run_subprocess(cmd, cwd=cwd, env=env, check=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        error = (exc.stderr or exc.output or "").strip()
        raise SubprocessError(
            MESSAGES.tf.child_failed.format(
                command=" ".join(cmd),
                exit_code=exc.returncode,
                error=error or MESSAGES.tf.child_no_output,
            ),
            command=list(cmd),
            exit_code=exc.returncode,
            stderr=error,
        ) from exc
```

`tf_init` and `tf_plan` replace their `result = run_subprocess(..., check=True)` and their `if result.returncode == 0` guard with one call, and print their success line after it:

```python
    _run_tofu_child(cmd, cwd=target, env=tf_child_env(target))
    print_success(MESSAGES.tf.init_success)
```

`tf_plan` passes `env=tf_child_env(target, extra=child_env)` as it does now. `SubprocessError` is the existing error of a failed external command (`src/devops_cli/exceptions/tools.py:53-74`): it holds the command, the stderr and the status, and the CLI boundary prints its message and exits with its status (`src/devops_cli/core/cli.py:532-538`). Its message is masked by `DevOpsCLIError.__init__` and is not truncated, so the error lines of tofu reach the reader whole.

The status of the child is the status of the command, which is the case that the docstring of `DevOpsCLIError` names for an instance whose error is a subprocess status (`src/devops_cli/exceptions/base.py:36-38`). So `devops tf plan -detailed-exitcode`, the form that step `plan-stack` of the WorkflowTemplate runs (`k8s/devops/workflowtemplate-github-settings-drift.yaml:141`, whose script exits with `plan_rc`), exits 2 when the plan holds changes, where the old code raised `CalledProcessError`, printed `UNEXPECTED_ERROR` and exited 1. The error text falls back to the stdout of the child when its stderr is empty, `error = (exc.stderr or exc.output or "").strip()`, and `run_subprocess` captures that stdout (`src/devops_cli/core/process.py:1327`), so that run prints the plan itself and the step fails with the plan in its log, the result that the live check of #9323 reads. A probe of OpenTofu v1.13.11 confirms where that text is: `tofu plan -detailed-exitcode -no-color -input=false` over a root with one `local_file` exited 2, wrote 28 lines of plan to stdout and 0 lines to stderr.

`TfMessages` (`src/devops_cli/lang/en/messages.py:1742`) gains two fields beside `init_success`:

```python
    child_failed: str = "{command} exited with code {exit_code}: {error}"
    child_no_output: str = "no error line on stderr or stdout"
```

### D3. `read_state` returns the error lines of its child, and `devops tf drift` prints them and exits 1

`src/devops_cli/models/tf.py` gains a model beside `PlanDriftResult` (line 180):

```python
class StateReadResult(BaseModel):
    """The result of `tofu show -json`: the projected state, or the error lines of a failed child."""

    state: IaCState | None = Field(default=None, description="Projected state, None when unreadable")
    error: str = Field(default="", description="Error lines of the failed child, empty on success")
```

`read_state` (`src/devops_cli/tf/analysis.py:433-459`) returns `StateReadResult` and keeps its one caller, `tf_drift`:

| Case | Return |
| --- | --- |
| `.terraform` is absent | `StateReadResult()` |
| the run raises `subprocess.SubprocessError` or `OSError` | `StateReadResult(error=str(exc))` |
| the child exits non-zero | `StateReadResult(error=_subprocess_error_text(res, f"{tf_binary} show exited with code {res.returncode}"))` |
| the child prints nothing | `StateReadResult()` |
| the child prints the state | `StateReadResult(state=parse_show_state(stdout))` |

`tf_drift` (`src/devops_cli/commands/tf.py:788-794`) reads the result before the plan:

```python
    state_read = read_state(target, binary=binary, env=child_env)
    if state_read.error:
        _emit_state_error(target, resolved_format, state_read.error)
        raise typer.Exit(1)
    if state_read.state is None:
        _emit_state_unavailable(target, resolved_format)
        return
```

and passes `state_read.state` to `detect_drift`. A new `_emit_state_error` sits beside `_emit_state_unavailable` (`src/devops_cli/commands/tf.py:680`):

```python
def _emit_state_error(target: Path, resolved_format: str, error: str) -> None:
    """Report a failed `tofu show -json` with the error lines of the child."""
    from devops_cli.models.tf import IaCDriftReport

    if resolved_format != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(
            IaCDriftReport(directory=str(target), state_present=False, plan_error=error).model_dump(),
            resolved_format,
        )
        return
    print_error(error, prefix=False)
```

The serialized payload keeps the field that the command already writes for a failed child, `plan_error`, so `--format json` gains no field. The exit-code lines of the `tf_drift` docstring become `1: Plan or state error, failed check, or unknown check result.`, and `devops docs generate` writes the same line into `docs/commands/tf.md`.

### D4. The change covers `init`, `plan` and `drift` only

The three commands are the ones that the acceptance criteria of #9323 name, and they are the three that step `plan-stack` of `github-settings-drift` runs. `git grep -n 'check=True' src/devops_cli/commands/tf.py` prints 10 lines: 2 take the helper, `tf_init` (`:169`) and `tf_plan` (`:219`), and 8 keep `check=True` with the `UNEXPECTED_ERROR` report, each because the acceptance criteria do not name its command: `tf_apply` (`:275`), `tf_destroy` (`:325`), `tf_output` (`:380`), `tf_validate` (`:418`), `tf_fmt` (`:455`), `_run_tf_mirror_verb` (`:488`), which serves `state`, `show`, `import`, `force-unlock` and `graph`, and `deploy_cloud` (`:966` and `:974`). A later item that wants the same output for them calls `_run_tofu_child` in one more line.

## Risks / Trade-offs

- **The two names reach one more caller.** `devops tf converge` reads `kube_backend_env` too, so its tofu child gets the two names when `KUBE_IN_CLUSTER_CONFIG` is true. That is the behavior that an in-cluster converge needs, and no value changes on a workstation, where the setting is unset.
- **The pair is not a credential.** `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` match no denied pattern of `DEFAULT_DENIED_ENV_PATTERNS` (`src/devops_cli/core/process.py:154-169`) and no refused pattern of `CONST_CODE_LOADING_ENV_PATTERNS` (`src/devops_cli/config/constants.py:2065`), and the change writes no value of either into the repository: after the change `git grep -n KUBERNETES_SERVICE_ src/` prints the two names only in the two tables, the docstring and the guard of `src/devops_cli/tf/env.py`, and `git grep -n '192.0.2' src/` prints nothing.
- **A test host that runs in a pod holds the two names.** The pair reaches a child only when the same environment also sets `KUBE_IN_CLUSTER_CONFIG` to `true` or `1`. `git grep -n KUBE_IN_CLUSTER_CONFIG -- src tests k8s docs` prints 10 lines: the setting is set by the WorkflowTemplate (`k8s/devops/workflowtemplate-github-settings-drift.yaml:166`) and by one test (`tests/k8s/test_github_settings_drift.py:90`), and each test that asserts a whole mapping of a child built with the setting true passes its own `environ`, which holds no API server name (`tests/tf/test_env.py:116-119`, `tests/k8s/test_github_settings_drift.py:251-252`). The drift test asserts the single key `call.env["KUBE_IN_CLUSTER_CONFIG"]` (`tests/k8s/test_github_settings_drift.py:141`), so it stays true when the pair joins the child of a pod runner.
- **A drift that cannot read the state now exits 1.** A script that read exit 0 with the message `State unavailable (run tofu init).` as a clean result now gets 1 and the error lines of tofu. That is the acceptance criterion, and the old result hid the fault of #9323 for a month.
- **The true set of the setting comes from one release.** A later OpenTofu that accepts another spelling of `KUBE_IN_CLUSTER_CONFIG` leaves the pair out for that spelling, and the command now shows the error of tofu instead of a bare `UNEXPECTED_ERROR`.

## Rejected alternatives

- **Add `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` to `DEFAULT_ALLOWED_ENV_VARS` (`src/devops_cli/core/process.py:93-139`).** It gives the address and the port of the API server of the pod to each child of the process, also to each child of a root with no Kubernetes backend. A probe of this plan printed `filtered host: False port: False` for `build_subprocess_env()` today, and the caller override of `tf_child_env` already carries a key to the child without the allowlist.
- **Gate the pair inside `tf_child_env` rather than in `kube_backend_env`.** `kube_backend_env` is the one owner of the settings of the Kubernetes backend, and `kube_env` of `devops tf converge` (`src/devops_cli/tf/converge.py:529`) reads the same function. A second guard in `tf_child_env` would leave the converge child without the pair and would put the same rule in two places.
- **Accept any value of `KUBE_IN_CLUSTER_CONFIG` as true.** A root with `KUBE_IN_CLUSTER_CONFIG=false` would then get the address and the port of the API server, and the probe of Feasibility shows that OpenTofu reads `false`, `0` and an unset setting as false.
- **Call `run_subprocess(check=False)` and raise the error from the result.** `_record_outcome` writes `subprocess.error_sample` and `error = true` only when the call is checked (`src/devops_cli/core/process.py:1050-1059`), so a failed tofu child would lose the sample from its span.
- **Change the default of `run_subprocess`, or the text of `CalledProcessError`.** Every caller of the seam changes, and `process.py:1406-1409` raises the error that a caller such as `_lookup_github_token` catches by type.
- **Repeat `check=False` and the stderr handling at each call site.** Three copies of the same rule, and the drift child runs inside `analysis.read_state`, where no command call site exists.
- **Keep the exit 0 of a failed state read and print the error lines only.** The command then reports a failed child as a clean result: the probe printed `! State unavailable (run tofu init).` with exit 0, and the acceptance criterion of #9323 asks for a non-zero status.
- **Make `read_state` raise instead of returning the error lines.** `tf_drift` handles a state that it cannot read as a result with its own output shape, table or serialized, and a raised error would take the serialized shape away from `--format json`.
