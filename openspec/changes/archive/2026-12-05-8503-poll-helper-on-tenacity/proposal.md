# Proposal: #8503

## Why

Many deadline polls in `src/devops_cli` are hand-written loops: read, test, sleep, give up. Each loop has its own stop code (#8503). Three of them read `time.monotonic`: the Application delete wait of `end_trial` (`argo/trial.py`), `_wait_until_listening` (`k8s/tunnel.py`) and `poll_trace_spans` (`telemetry/waterfall.py`). The clock seam does not move `time.monotonic`, and the `clock` fixture does not move it. Thus a test of these loops waits in real time.

Tenacity owns this loop, but its own `stop_after_delay` and `stop_before_delay` read `time.monotonic` through `RetryCallState`. `http/retry._StopPastBudget` was a stop on the clock seam, but it was private to HTTP.

## What Changes

- New module `core/polling.py` with `StopBeforeDelay` (the moved `_StopPastBudget`), `StopAfterDelay` and `poll(read, done, *, interval, timeout=None, attempts=None, on_timeout)`. All three read `clock.monotonic` and `clock.sleep` through the module at each call.
- `http/retry.py` imports `StopBeforeDelay` and deletes `_StopPastBudget`.
- `await_workflow`, `_wait_for_docker_daemon`, `_discard_late_volumes`, `poll_trace_spans`, `_created_status_recorded` and `_poll_head_sha_change` use `poll`.
- `monitor_pr` counts failed reads with a tenacity `Retrying` on `StopAfterDelay` and `stop_after_attempt`, in place of the `failures` counter. A read that fails at the deadline now raises with no warning before it, because `before_sleep` runs only when the loop waits.
- `end_trial` has `kubectl delete --wait=true --timeout=<N>s` delete the Application and wait for its removal, in place of the delete through the CRD service and the wait loop. `ArgoCRDService.delete_application` and `delete_resource` are deleted, because no other code calls them. The trial delete now also needs `list` and `watch` on `applications.argoproj.io` in `argocd`.
- `_wait_for_docker_daemon` checks its deadline after a ping, as the other polls do. With the default timeout it makes 24 pings and 23 waits of 2 s, one ping more than before. With a timeout of 0 it pings once and does not wait.
- `k8s/tunnel.py` `_wait_until_listening` reads `clock.monotonic` in place of `time.monotonic`. `store/sessions.py` builds its `Retrying` with `sleep=clock.sleep`.
- Two ast-grep rules hold the rule: `clock-seam-by-attribute` (a from-import of `devops_cli.core.clock`) and `clock-seam-deadline` (a `while` loop that reads `time.monotonic()` and sleeps, and a tenacity delay stop). Four matches that other issues own carry an `ast-grep-ignore` line. The hook name of `ast-grep-scan` no longer lists the rule families.
- `docs/TESTING.md`, section Clock, gives the rules for new polls and names the four loops that stay loops.
- The change is observable through the trial delete, the Docker poll and the monitor warning, so it has spec deltas. It fits one pull request.

## Capabilities

### New Capabilities

- `core-polling`: the poll helper, the two delay stops and the rules that guard them.

### Modified Capabilities

- `argo-cd-trial`: `trial end` has kubectl wait for the removal of the Application.
- `k8s-bootstrap`: the Docker daemon poll uses `poll` and checks its deadline after a ping.
- `pr-merge-readiness`: `devops pr monitor` counts failed reads with tenacity.

## Impact

- `src/devops_cli/core/polling.py` (new), `http/retry.py`, `argo/workflows.py`, `argo/trial.py`, `argo/crd.py`, `commands/devcontainer.py`, `commands/pr.py`, `k8s/volume_move.py`, `k8s/tunnel.py`, `telemetry/waterfall.py`, `github/pr_monitor.py`, `store/sessions.py`, and four `ast-grep-ignore` comment lines in `commands/k8s/cluster_jobs.py`, `ai/gateway_tune.py` and `roadmap/mcp.py`.
- `.ast-grep/rules/`, `.ast-grep/rule-tests/`, `.pre-commit-config.yaml` (the hook name) and `docs/TESTING.md`.
- Tests: `tests/core/test_polling.py` is new. The tests of the tunnel, the waterfall, the trial, the Docker poll, the monitor and the session upload use the `clock` fixture, the process fake, the `web` fake and the `tcp_probe` fixture. They patch no devops-cli name. `tests/github/test_pr_monitor_retry.py` moves into `tests/commands/test_pr.py`.

## Feasibility

- Tenacity 9.1.4 (pinned in `pyproject.toml`): the order in `BaseRetrying.iter` is the retry predicate, `after`, the wait, the stop and `before_sleep`. Thus the wait callable of `monitor_pr` also runs on the attempt that stops, and it clamps its value at 0.0. `AsyncRetrying` wraps a sync stop, so the stops also fit `roadmap/mcp.py` when its issue moves it.
- Command output of the ast-grep scan on the base (`uv run --no-sync ast-grep scan src` with the new rule): `clock-seam-deadline` finds seven loops: `argo/trial.py`, `k8s/tunnel.py`, `telemetry/waterfall.py`, `commands/k8s/cluster_jobs.py` at two places, `ai/gateway_tune.py` and `roadmap/mcp.py`. After the change it finds the last four, and each carries an `ast-grep-ignore` line.
- `git grep -n "from devops_cli.core.clock import" -- src` on the base finds only `argo/trial.py`, and this change removes that line.
- The new tunnel and waterfall tests fail on the base: the loops read `time.monotonic`, so the waits on `ClockFake` do not end them.
- #8578 deleted `devops ci` and `src/devops_cli/ci/`. The issue names no poll loop in that package, so every named site still exists.

## Existing Tool Considered

Tenacity is the tool. It is a pinned dependency, so the change adds none. The new module is about 90 lines and replaces six hand-written loops, the failure counter of `monitor_pr` and the private HTTP stop. `kubectl delete --wait` (kubectl in the devtools image) replaces the Application wait loop of `end_trial`, and `ArgoCRDService.delete_application` and `delete_resource` (about 40 lines) are deleted with it. The cost to build the module is one pull request of about 25k tokens and one hour. The cost of the stops with no helper is a test that waits in real time for each new loop.
