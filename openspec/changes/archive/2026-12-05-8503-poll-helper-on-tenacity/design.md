# Design

## Decisions

- **The stops read the clock seam at each check.** `StopBeforeDelay` and `StopAfterDelay` call `clock.monotonic()` through the module, so the `clock` fixture, which replaces the module attribute, moves them. A from-import would keep the real function, and the rule `clock-seam-by-attribute` fails it.
- **`StopAfterDelay` checks after a read.** Most loops check the deadline after a read that is not done, so no poll makes fewer reads than before. `StopBeforeDelay` keeps the budget rule of the HTTP retries: the next wait must fit.
- **`poll` builds its stop from the bounds that the caller gives.** It joins `timeout` and `attempts` with `|`, and it refuses a call with neither, because that poll would never end. `on_timeout` gets the last read through `retry_error_callback` and returns the result of the poll or raises.
- **An error from `read` ends the poll at once.** `retry_if_not_result` retries on a result only, so tenacity raises the error of a failed read with no wait, as the loops do.
- **`monitor_pr` builds one `Retrying` for each status read.** A new loop starts the count of failed reads again after a good read, as `failures = 0` did. The wait is `min(interval, time left)`, clamped at 0.0, because tenacity calls the wait callable also on the attempt that stops.
- **`end_trial` uses `kubectl delete --wait`.** kubectl waits for the removal with a watch, so no loop is left to move. The timeout is a whole number of seconds, at least 1, because `--timeout=0` means 168 h. The process timeout is that value plus 10 s.
- **Four loops stay loops** (`_wait_until_listening`, the forward wait of `k8s/service_probe.py`, `_wait` of `infra/nodes.py` and the settle loop of `monitor_pr`). Each has two checks or two deadlines that `poll` does not express. Each reads `clock.monotonic` and `clock.sleep`.

## Rejected alternatives

- **Ruff `ICN003` (`banned-from`) for the from-import rule.** It holds the from-import rule, but the trace-context issue of wave 2 edits `pyproject.toml`, and two pull requests must not edit one file. The ast-grep rule needs no change to `pyproject.toml`, and the hook already runs it with `--error=unused-suppression`.
- **Tenacity `stop_after_delay` with `time.monotonic` patched in each test.** `docs/TESTING.md` bars a fake of `time.monotonic`, and ADR 0051 rejects the stops as shipped: they read `time.monotonic` (`tenacity/__init__.py`: `RetryCallState.seconds_since_start` is `outcome_timestamp - start_time`, and both come from `time.monotonic`).
- **Keep the CRD delete and the wait loop in `end_trial`.** The loop reads `time.monotonic` (`argo/trial.py:230-231` on the base) and copies what `kubectl delete --wait=true` does. kubectl is in the devtools image and returns when it sees the object gone.
- **A `from devops_cli.core.clock import sleep` in `argo/trial.py`.** The `clock` fixture replaces the module attribute, so the bound name keeps the real function: the one match of the rule on the base is this line.
- **Move all loops, also the four that stay.** `poll` has one read and one test. A loop that reads a port and then a process, or that needs N clear reads in a row, would need a result type that carries both, and that is more code than the loop.
