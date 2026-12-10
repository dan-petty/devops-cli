# Tasks

## 1. In-cluster tofu gets the API server variables

- [ ] 1.1 Write the failing tests in `tests/tf/test_env.py`, after `test_the_in_cluster_setting_passes_and_no_kube_credential_does` (line 119), as the scenarios of `tf-child-process` write them: `test_the_in_cluster_setting_passes_the_api_server_variables` calls `tf_child_env(_root(tmp_path, KUBE_BACKEND), environ={"KUBE_IN_CLUSTER_CONFIG": "true", "KUBERNETES_SERVICE_HOST": "192.0.2.1", "KUBERNETES_SERVICE_PORT": "443"})` and asserts the whole mapping `{"KUBE_IN_CLUSTER_CONFIG": "true", "KUBERNETES_SERVICE_HOST": "192.0.2.1", "KUBERNETES_SERVICE_PORT": "443"}`; `test_the_other_true_spelling_of_the_in_cluster_setting_passes_them` repeats it with `"1"`; `test_a_false_in_cluster_setting_keeps_the_api_server_variables_out` asserts `{"KUBE_IN_CLUSTER_CONFIG": "false"}` for `"false"`, `{"KUBE_IN_CLUSTER_CONFIG": "0"}` for `"0"` and `{"KUBE_IN_CLUSTER_CONFIG": "yes"}` for `"yes"`, each with the two API server names in `environ`; `test_a_root_with_no_kubernetes_backend_keeps_the_api_server_variables_out` calls `tf_child_env(_root(tmp_path, LOCAL_BACKEND), environ=<the same environment>)` and asserts that the result is `None`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_env.py -k in_cluster`

- [ ] 1.2 Add the two tables and the gate to `src/devops_cli/tf/env.py` as decision D1 of design.md writes them, and name the two variables in the first bullet of the module docstring (lines 7-9): `_KUBE_IN_CLUSTER_TRUE` beside `_KUBE_PASSED` (line 39), `_KUBE_IN_CLUSTER_API_SERVER` below it, and the `if real_value(environ.get("KUBE_IN_CLUSTER_CONFIG")) in _KUBE_IN_CLUSTER_TRUE:` block in `kube_backend_env` after the `_KUBE_PASSED` comprehension (line 84).
  Verification: `$ uv run pytest -n 4 tests/tf/test_env.py`

- [ ] 1.3 Prove the boundary of the decision: add `test_an_isolated_child_gets_no_api_server_key_from_the_environment` to `tests/core/test_subprocess_env_boundary.py` beside `test_an_isolated_child_gets_no_refused_key_from_the_environment` (line 304). It sets `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` with `monkeypatch.setenv`, calls `build_subprocess_env(env={"EXAMPLE_FLAG": "on"})`, and asserts `sorted({"KUBERNETES_SERVICE_HOST", "KUBERNETES_SERVICE_PORT"} & set(env)) == []`. The test passes before and after the change, and it holds the pair out of `DEFAULT_ALLOWED_ENV_VARS`.
  Verification: `$ uv run pytest -n 4 tests/core/test_subprocess_env_boundary.py -k api_server`

## 2. A failed tofu child of init and plan shows its error lines

- [ ] 2.1 Write the failing tests in `tests/commands/test_tf.py`, after `test_tf_plan_command` (line 166), as the scenarios of `tf-child-process` write them: `test_a_failed_tofu_child_shows_its_error_lines` is parametrized over `["init", "plan"]`, answers `tofu` with `ProcessAnswer(returncode=1, stderr="Error: unable to load in-cluster configuration\n")`, invokes `app` with `[verb, str(temp_tf_dir)]`, and asserts `result.exit_code == 1` and `"Error: unable to load in-cluster configuration" in result.output`; `test_a_plan_that_reports_changes_keeps_the_status_of_tofu` answers `tofu` with `ProcessAnswer(returncode=2, stdout="Plan: 1 to add, 0 to change, 0 to destroy.\n")`, invokes `app` with `["plan", str(temp_tf_dir), "-detailed-exitcode"]`, and asserts `result.exit_code == 2` and the plan line in `result.output`. Both use the `temp_tf_dir`, `fake_tf_binaries` and `process_fake` fixtures of the module, and the first fails on the base tree, where the output holds only `UNEXPECTED_ERROR: Command ['tofu', 'init'] returned non-zero exit status 1.`
  Verification: `$ uv run pytest -n 4 tests/commands/test_tf.py -k "failed_tofu_child or reports_changes"`

- [ ] 2.2 Add `_run_tofu_child` to `src/devops_cli/commands/tf.py` above `tf_init`, and the two message fields `child_failed` and `child_no_output` to `TfMessages` in `src/devops_cli/lang/en/messages.py` beside `init_success` (line 1742), as decision D2 of design.md writes them. Replace the `result = run_subprocess(...)` call and the `if result.returncode == 0` guard of `tf_init` (`:165-173`) and of `tf_plan` (`:215-223`) with `_run_tofu_child(cmd, cwd=target, env=tf_child_env(target))` and `_run_tofu_child(cmd, cwd=target, env=tf_child_env(target, extra=child_env))` before their `print_success` line.
  Verification: `$ uv run pytest -n 4 tests/commands/test_tf.py`

- [ ] 2.3 Check the census of the decision: 8 of the 10 `check=True` sites of `src/devops_cli/commands/tf.py` stay, and the two that go are the ones of `tf_init` and `tf_plan`.
  Verification: `$ test "$(grep -c 'check=True' src/devops_cli/commands/tf.py)" = 8`

## 3. A failed state read of drift shows its error lines and exits 1

- [ ] 3.1 Write the failing test in `tests/tf/test_tf_analysis.py`, after `test_cli_drift_warns_when_state_absent` (line 613), as the scenario of `tf-drift` writes it: `test_cli_drift_shows_the_error_lines_of_a_failed_state_read` makes a `.terraform` directory in `tmp_path`, answers `tofu show -json` (the call with `len(call.argv) == 3`) with `ProcessAnswer(returncode=1, stderr="Error: unable to load in-cluster configuration\n")`, invokes `cli("tf", "drift", str(tmp_path))`, and asserts `result.exit_code == 1` and the error line in `result.output`. Change the last case of `test_cli_graph_and_drift_uninitialized_and_state_error` (`:1050-1052`) to the new expectation: `cli("tf", "drift", str(tmp_path), "--json")` exits 1, and the payload holds `state_present` false and `plan_error` `no state`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_tf_analysis.py -k "failed_state_read or state_error"`

- [ ] 3.2 Add `StateReadResult` to `src/devops_cli/models/tf.py` beside `PlanDriftResult` (line 180), return it from `read_state` (`src/devops_cli/tf/analysis.py:433-459`) with the five cases of decision D3 of design.md, add `_emit_state_error` to `src/devops_cli/commands/tf.py` beside `_emit_state_unavailable` (line 680), and read the result in `tf_drift` (`:788-794`) before the plan. Change the exit-1 line of the `tf_drift` docstring (`:771`) to `1: Plan or state error, failed check, or unknown check result.`
  Verification: `$ uv run pytest -n 4 tests/tf/`

- [ ] 3.3 Prove the two cases that keep exit 0: add `test_cli_drift_with_no_output_keeps_the_state_unavailable_message` beside the test of task 3.1, which makes a `.terraform` directory, answers `tofu show -json` with `ProcessAnswer(stdout="")`, and asserts exit 0 with the state-unavailable message; `test_cli_drift_warns_when_state_absent` (`:609`) keeps the same result for a directory with no `.terraform`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_tf_analysis.py -k "no_output or state_absent"`

## 4. The documents name the change

- [ ] 4.1 Name `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` in the list of what an OpenTofu child of `devops tf` gets for a root with `backend "kubernetes"` in `SECURITY.md:90`, as decision D1 of design.md writes it, and regenerate the documentation of the command tree, which carries the new exit-1 line of `devops tf drift` in `docs/commands/tf.md:313`.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 5. The whole change passes the checks of the repository

- [ ] 5.1 Run the lint target of the repository and the tests of the packages that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/tf/test_env.py tests/core/test_subprocess_env_boundary.py tests/commands/test_tf.py tests/tf/test_tf_analysis.py tests/k8s/test_github_settings_drift.py`

- [ ] 5.2 Check the census of the two API server names: they reach a tofu child only through the caller key of `tf_child_env`, so `src/devops_cli/tf/env.py` is the one file of `src/` that names them, and no value of either enters the repository.
  Verification: `$ test "$(git grep -l KUBERNETES_SERVICE_ src/)" = "src/devops_cli/tf/env.py" && ! git grep -n '192.0.2' src/`

## Workflow follow-up

- Pending a person: merge the pull request and its release, so that the image with the fix reaches the cluster of the homelab (SECURITY.md Agent Steps leaves the release steps with a person).
- Pending an agent: after the release and the update of the homelab tag, run `kubectl -n devops get workflow -l workflows.argoproj.io/workflow-template=github-settings-drift --sort-by=.metadata.creationTimestamp -o json | jq -r '.items[-1] | .metadata.name, (.status.nodes[] | select(.displayName | startswith("plan-stack")) | "\(.displayName) \(.phase)")'` and post in one comment on #9323 the name of the latest workflow and the phase of each `plan-stack(...)` node: `Succeeded`, or `Failed` with a real plan diff in the log that `devops argo workflows logs <name> -n devops` reads.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
