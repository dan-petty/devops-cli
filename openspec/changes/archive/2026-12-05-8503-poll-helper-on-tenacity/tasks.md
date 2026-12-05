# Tasks

## 1. The poll helper and the seam fix

Kind: behavior.

- [x] 1.1 Add `tests/core/test_polling.py` (both stops, each bound alone, both bounds, `on_timeout`, an error from `read`). Add the failing tests of `_wait_until_listening` and `poll_trace_spans` on `ClockFake`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_polling.py tests/k8s/test_k8s_tunnel.py tests/telemetry/test_waterfall.py`
- [x] 1.2 Add `core/polling.py`, move `_StopPastBudget` into it, and move `await_workflow`, `_wait_for_docker_daemon`, `_discard_late_volumes`, `poll_trace_spans`, `_created_status_recorded` and `_poll_head_sha_change` to `poll`. Change `_wait_until_listening` to `clock.monotonic`, and give the `Retrying` of `store/sessions.py` `sleep=clock.sleep`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_polling.py tests/http/test_retry.py tests/commands/test_pr.py tests/commands/test_pr_status.py tests/commands/test_pr_update.py tests/commands/test_devcontainer.py tests/argo tests/k8s/test_k8s_tunnel.py tests/k8s/test_k8s_volume_move.py tests/telemetry/test_waterfall.py tests/store/test_runner_session_store.py`

## 2. The pull request monitor

Kind: behavior.

- [x] 2.1 Move the two cases of `tests/github/test_pr_monitor_retry.py` into `tests/commands/test_pr.py` on the `monitored` fixture and the gh process fake, and delete the old file.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr.py -k "failed_read or three_failed"`
- [x] 2.2 Count the failed reads of `monitor_pr` with a `Retrying` on `StopAfterDelay` and `stop_after_attempt`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr.py`

## 3. The trial delete

Kind: behavior.

- [x] 3.1 Change the tests of `trial end` to assert the two kubectl argv lists on the process fake, and delete the tests of `delete_resource` and `delete_application`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_argo_trial.py tests/argo`
- [x] 3.2 Replace the Application delete and the wait loop of `end_trial` with one `kubectl delete --wait=true --timeout=<N>s`, and delete `ArgoCRDService.delete_application` and `delete_resource`.
  - Verification: `$ ! git grep -n "delete_application\|TRIAL_POLL_INTERVAL" -- src tests`

## 4. The guards

Kind: refactor that keeps behavior.

- [x] 4.1 Add the ast-grep rules `clock-seam-by-attribute` and `clock-seam-deadline` with their rule tests, add the four `ast-grep-ignore` lines, and change the name of the `ast-grep-scan` hook.
  - Verification: `$ uv run --no-sync ast-grep test --skip-snapshot-tests`
  - Verification: `$ uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src`

## 5. Documents

Kind: documents.

- [x] 5.1 Write the rules for new polls and the four kept loops in the Clock section of `docs/TESTING.md`.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- The run-job issue, the process-seam issue and the AI retry-layer issue move the four loops that carry an `ast-grep-ignore: clock-seam-deadline` line, and each removes its line.

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
