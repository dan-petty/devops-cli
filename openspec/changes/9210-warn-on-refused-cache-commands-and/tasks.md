# Tasks

## 1. Warn once for each refused Valkey command

- [ ] 1.1 Add tests to `tests/valkey/test_valkey_cache_tier.py` that send a reply error with label `reply` and text NOPERM on op `get`: one asserts one WARNING record that names `get`, `reply` and NOPERM, one asserts the second reply error of the op logs no new WARNING and one debug record, and one asserts the breaker stays closed and `devops_cli_valkey_cache_errors_total` increases by one. Run the command and confirm the new tests fail.
  Verification: `$ uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py -k reply_error`
- [ ] 1.2 Add `self._logged_failures: set[tuple[str, str]] = set()` to `ValkeyCacheTier.__init__` in `src/devops_cli/valkey/cache.py`, compute `error = _error_of(exc)` once in the failure path of `_send`, log the first failure of each `(op, error.value)` pair at WARNING with the op, the error label and the reply text, and log each later failure of that pair at debug. Keep `_count_error(op, error)` and the breaker unchanged.
  Verification: `$ uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py -k reply_error`
- [ ] 1.3 Run the Valkey test folder to confirm the existing breaker, counter and shared-tier behavior still passes.
  Verification: `$ uv run pytest -n 4 tests/valkey`

## 2. Wait for each restarted workload in push-secrets

- [ ] 2.1 Extend `FakeCluster` in `tests/support/cluster_secret_fakes.py` to answer `kubectl rollout status` with exit 0 by default and with a non-zero exit when a test asks for it, and add tests to `tests/k8s/test_cluster_secret_push.py` that assert a non-zero `rollout status` raises `ClusterSecretWriteError` with the workload and the steps already done in the output, exit 0 passes, the wait passes `--timeout=180s` for the workload and namespace, and `--plan` and `--no-restart` make no `rollout status` call. Run the command and confirm the new tests fail.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py -k rollout_status`
- [ ] 2.2 Add `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS: int = 180` to `src/devops_cli/config/defaults.py` beside the other `DEFAULT_K8S_` constants and import it in `src/devops_cli/k8s/secret_push.py`.
  Verification: `$ uv run python -c "from devops_cli.config.defaults import DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS as value; assert value == 180"`
- [ ] 2.3 In `_restart` of `src/devops_cli/k8s/secret_push.py`, run `kubectl rollout status <workload> -n <namespace> --timeout=<constant>s` after each `kubectl rollout restart` in the branch that restarts, and raise a `ClusterSecretPushError` that names the workload and namespace when the wait exits non-zero. Run no wait in the `--plan` branch and in the `--no-restart` branch.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py -k rollout_status`
- [ ] 2.4 Update the existing `cluster.commands("kubectl", "rollout")` assertions in `tests/k8s/test_cluster_secret_push.py` so each restart is followed by its `rollout status` call, and keep the `--no-restart` assertion at no call.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_push.py`

## 3. State the wait in the Cluster Secrets docs

- [ ] 3.1 Add one sentence to the Cluster Secrets section of `k8s/README.md` that states that `devops k8s push-secrets` waits for each restarted workload with `kubectl rollout status` under the timeout, and that `--plan` and `--no-restart` run no wait.
  Verification: `$ uv run devops docs check`

## 4. Run the repository checks

- [ ] 4.1 Run the two test files that the change touches together and confirm every test passes.
  Verification: `$ uv run pytest -n 4 tests/valkey tests/k8s/test_cluster_secret_push.py`
- [ ] 4.2 Run the lint target and correct each finding.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/valkey/test_valkey_cache_tier.py tests/k8s/test_cluster_secret_push.py -k "reply_error or rollout_status"` on the merged `main` and post the passed count in one comment on #9210.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
