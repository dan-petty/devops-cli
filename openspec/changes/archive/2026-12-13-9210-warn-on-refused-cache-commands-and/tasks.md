# Tasks

## 1. Warn once for each refused Valkey command

- [x] 1.1 Add tests to `tests/valkey/test_valkey_cache_tier.py` that send a reply error with label `reply` and text NOPERM on op `get`: one asserts one WARNING record that names `get`, `reply` and NOPERM, one asserts the second reply error of the op logs no new WARNING and one debug record, and one asserts the breaker stays closed and `devops_cli_valkey_cache_errors_total` increases by one. Run the command and confirm the new tests fail.
  Verification: `$ uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py -k reply_error`
- [x] 1.2 Add `self._logged_failures: set[tuple[str, str]] = set()` to `ValkeyCacheTier.__init__` in `src/devops_cli/valkey/cache.py`, compute `error = _error_of(exc)` once in the failure path of `_send`, log the first failure of each `(op, error.value)` pair at WARNING with the op, the error label and the reply text, and log each later failure of that pair at debug. Keep `_count_error(op, error)` and the breaker unchanged.
  Verification: `$ uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py -k reply_error`
- [x] 1.3 Run the Valkey test folder to confirm the existing breaker, counter and shared-tier behavior still passes.
  Verification: `$ uv run pytest -n 4 tests/valkey`

## 2. Wait for each restarted workload in push-secrets

- [x] 2.1 Extend `FakeCluster` in `tests/support/cluster_secret_fakes.py` to answer `kubectl rollout status` with exit 0 by default and with a non-zero exit when a test asks for it, and add tests to `tests/k8s/test_cluster_secret_push.py` that assert a non-zero `rollout status` raises `ClusterSecretWriteError` with the workload and the steps already done in the output, exit 0 passes, the wait passes `--timeout=180s` for the workload and namespace, and `--plan` and `--no-restart` make no `rollout status` call. Run the command and confirm the new tests fail.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py -k rollout_status`
- [x] 2.1a Add a dry-run test to `tests/k8s/test_cluster_secret_plan.py`: the fake cluster holds the workload of a `restarts` row (for example `deployment/valkey-devops`), and the test asserts that the `argv` list of `dry_run_push` equals the `kubectl` calls of the real push, so the dry run lists `rollout status <workload> -n <namespace> --timeout=180s` after each `rollout restart`. Add a second assertion that a push with `--no-restart` lists no `rollout restart` and no `rollout status`. Run the command and confirm the new test fails.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py -k rollout_status`
- [x] 2.2 Add `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS: int = 180` to `src/devops_cli/config/defaults.py` beside the other `DEFAULT_K8S_` constants and import it in `src/devops_cli/k8s/secret_push.py`.
  Verification: `$ uv run python -c "from devops_cli.config.defaults import DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS as value; assert value == 180"`
- [x] 2.3 In `_restart` of `src/devops_cli/k8s/secret_push.py`, run `kubectl rollout status <workload> -n <namespace> --timeout=<constant>s` after each `kubectl rollout restart` in the branch that restarts, and raise a `ClusterSecretPushError` that names the workload and namespace when the wait exits non-zero. Run the wait only under `if not preview:` after the restart call and only when `options.wait` is set, so the `--plan` run (`preview=True`) runs no restart and no wait, and the `not options.restart` branch continues before any restart or wait.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py -k rollout_status`
- [x] 2.3a In `src/devops_cli/k8s/secret_push.py`, add `_rollout_status_args(workload, namespace)` beside `_rollout_args`, use it in `_restart`, and make `_plan_writes` list that request after each `kubectl rollout restart`, under the same conditions (`options.restart` and `options.wait` are set and `<workload> exists`).
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py`
- [x] 2.3b Add tests to `tests/k8s/test_cluster_secret_push.py` that call `push_for_stacks` with a fake cluster that holds the workload of a `restarts` row: one asserts the calls hold `rollout restart` and no `rollout status`, and one asserts that a failing `rollout status` does not stop the push. Run the command and confirm the new tests fail. Then add `wait: bool = True` to `PushOptions` in `src/devops_cli/k8s/secret_push.py`, make `_restart` and `_plan_writes` read it, and make `push_for_stacks` in `src/devops_cli/commands/k8s/cluster_secret_push.py` pass `PushOptions(context=context, wait=False)`.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py -k "deploy_stack or push_for_stacks"`
- [x] 2.4 Update the existing `cluster.commands("kubectl", "rollout")` assertions in `tests/k8s/test_cluster_secret_push.py` so each restart is followed by its `rollout status` call, and keep the `--no-restart` assertion at no call.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py`

## 3. Keep the key replacement and the docs true

- [x] 3.0 Add tests to `tests/commands/k8s/test_bootstrap_roadmap_key.py`: the order test lists `kubectl rollout status` after `kubectl rollout restart` and before the first `POST /key/delete` (add `kubectl rollout status` to `WRITES`), and a second test makes `rollout status` fail during `--force` and asserts that the run exits non-zero, the error names the step `push the Secret`, and the gateway received no `POST /key/delete` and no `POST /key/update`. Run the command and confirm the new tests fail.
  Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_bootstrap_roadmap_key.py -k "rollout or old_key"`
- [x] 3.0a Change the comment at `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py:234` so that it says the delete comes after the rollout of the Service passes, and change the help text of `--force` (line 356) to "restart the Service and wait for the rollout, then delete the old key on the gateway". Run `uv run devops docs generate` so that `docs/commands/k8s.md` follows.
  Verification: `$ uv run devops docs check`
- [x] 3.0b Replace the sentence at `k8s/README.md:376` ("The command does not wait for the new pod, so a pod that still runs with the old key gets HTTP 401 ...") with one that says the command waits for the rollout of the Deployment before it deletes the old key, and that a failed rollout stops the run before the delete and names the step.
  Verification: `$ git grep -n "does not wait for the new pod" -- k8s docs src` prints nothing

- [x] 3.0c Add one sentence to `HELP.k8s.deploy_stack` in `src/devops_cli/lang/en/help.py` that says its push restarts the workloads of a changed Secret and does not wait for their rollout, then run `uv run devops docs generate` so that `docs/commands/k8s.md` follows. In `k8s/README.md`, make the sentence at the start of the Cluster Secrets section that says `deploy-stack` "runs the same push" say that it does not wait.
  Verification: `$ uv run devops docs check`
- [x] 3.1 Add one sentence to the Cluster Secrets section of `k8s/README.md` that states that `devops k8s push-secrets` waits for each restarted workload with `kubectl rollout status` under the timeout, and that `--plan`, `--no-restart` and the push of `deploy-stack` run no wait. Change the bullet "A created or changed Secret has its workloads restarted" so that it names the wait.
  Verification: `$ uv run devops docs check`

## 4. Run the repository checks

- [x] 4.1 Run the test files that the change touches together and confirm every test passes.
  Verification: `$ uv run pytest -n 4 tests/valkey tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py tests/commands/k8s/test_bootstrap_roadmap_key.py`
- [x] 4.2 Run the lint target and correct each finding.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py tests/k8s/test_cluster_secret_push.py -k "reply_error or rollout_status"` on the merged `main` and post the passed count in one comment on #9210.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
