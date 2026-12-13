# Proposal

## Why

The poll loop and the task of the rows Lease of the Service end at an error that they do not guard
(#9602). `ServiceManager._tick_loop` calls `self._poll()` with no guard
(`src/devops_cli/server/service.py:1112-1119`), and `ServiceManager._hold_rows` guards its read of
the state with `except DevOpsCLIError` only (`:1075-1087`). An exception that is no `DevOpsCLIError`
ends the task, and the Service writes no record for it, because the tasks are gathered with
`return_exceptions=True` (`:1300`). The pod then polls no more, or starts no row, until the kubelet
restarts its container, and no line names the cause: `is_healthy` reports unhealthy for the ended
task (`:1228-1239`), so the restart comes with nothing that names the error. The probe loop of #9493
already logs every `Exception` at ERROR with its trace and runs again (`:1047-1066`), so this change
puts the same guard in the two loops that lack it.

## What Changes

- `_tick_loop` SHALL poll only while the stop event is not set, catch every `Exception` that
  `_poll()` raises, log it at ERROR with its trace and its kind, and run the next poll after
  `service.poll_interval_seconds`. Today the loop polls once before it reads the stop event.
- `_hold_rows` SHALL catch every `Exception` that the read of the state raises, log it at ERROR with
  its trace and its kind, and keep the Lease task running, as #9602 asks. The Lease task starts
  `lease.keep()` as a child task before the read, so the Lease is renewed while the read runs and
  while it is tried again. The read runs again after `lease.timing.retry`, and the rows start when
  a read returns. A read that fails with a `DevOpsCLIError` is not tried again, as today. A loss of
  the Lease during the read ends the task and starts no row.
- `src/devops_cli/lang/en/messages.py`: two messages of `ServeMessages` name the failure of the
  poll and the failure of the read with its retry.
- `docs/CLUSTER.md`: the paragraph of the Lease names the retry of the read and the renewal of the
  Lease during it.
- Spec: the new capability `roadmap-service-loops`, with six ADDED requirements: two for the poll
  loop, two for the retry of the read and the renewal of the Lease, one for a loss of the Lease
  during the read, and one that keeps the `DevOpsCLIError` path out of the retry. The poll and the read of the state are behavior that a consumer observes through
  the log, `/healthz` and the rounds, so the change carries a delta. No existing requirement changes.

The change fits one pull request: about 50 source lines, 140 test lines, two messages and one
sentence of a document.

## Capabilities

### New Capabilities

- `roadmap-service-loops`: the poll loop of the Service and the task that holds the rows Lease, and
  the error path that logs an error of a loop at ERROR with its trace and keeps the loop running.

### Modified Capabilities

None. The requirement "One pod of the Service holds the rows" of `roadmap-service-deployment` keeps
its text: the rows still start only after the read returns, and the Lease still decides the pod.

## Impact

- Code: `src/devops_cli/server/service.py` only, plus the messages of
  `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/server/test_service_loops.py` (new). The existing tests of the Lease
  (`tests/server/test_service_rows_lease.py`) and of the probe
  (`tests/server/test_service_job_probe.py`) must keep passing.
- Documents: `docs/CLUSTER.md`.
- No dependency, setting, manifest, workflow or alert. No metric changes: the change adds no series.

## Feasibility

- The premise holds. A scratch probe of this plan (`.data/agent/scratch/probe_9602.py`, untracked,
  run with `uv run python`) built a `ServiceManager` over a fake `_poll` that raises
  `KeyError("pause")` and ran `_tick_loop` as a task. It printed
  `TICK stop_set=False poll_calls=1 task_done=True records=0`: the task ended after one poll and the
  log held no record. The same probe with the stop event set before the task started printed
  `TICK stop_set=True poll_calls=1 task_done=True records=0`: the loop polls once before it reads the
  stop.
- The same probe ran `_hold_rows` through `start()` with a fake lease and a `read_row_state` that
  raises `RuntimeError`. It printed `ROWS reads=1 task_done=True healthy=False records=0`: the Lease
  task ended, `/healthz` reported unhealthy, and no record named the error.
- The issue says that the Service "stays up and `/healthz` can stay healthy" after the poll task
  ends. That part of the premise does not hold on this tree. A probe of the plan (the same scratch
  file, `start()` with a fake `_poll` that raises `KeyError`) printed
  `TICK_VIA_START task_done=True healthy=False`, because `is_healthy` returns False when `_tick_task`
  is done (`src/devops_cli/server/service.py:1237-1238`). The defect that remains is the missing
  record and the end of the polls until the restart, and the guard fixes both.
- `_hold_rows` catches only `DevOpsCLIError` (`src/devops_cli/server/service.py:1080`), and
  `_probe_loop` already logs every `Exception` with `exc_info=True` and runs again after the interval
  (`:1054-1066`). `is_healthy` returns False when `_rows_task` is done (`:1228-1229`).
- The times of a Lease are `CONST_SERVICE_ROWS_LEASE_DURATION_SECONDS` 15 s,
  `CONST_SERVICE_ROWS_LEASE_RENEW_DEADLINE_SECONDS` 10 s and `CONST_SERVICE_ROWS_LEASE_RETRY_SECONDS`
  2 s (`src/devops_cli/config/constants.py`). Only `LeaseHolder.keep` renews the Lease
  (`src/devops_cli/k8s/lease.py:119-128`), and `_hold_rows` calls it after `_start_rows`
  (`src/devops_cli/server/service.py:1090-1091`). So no renewal runs while the read runs: a read
  that takes longer than 15 s lets another pod take the Lease. A read that is tried again with no
  renewal would start rows after another pod takes the Lease, against the requirement "One pod of
  the Service holds the rows". This is why the plan starts `keep` before the read. It builds the
  behavior that #9602 asks for (the Lease task keeps running) and keeps that requirement.
- The wait (`self.sleep_func`, `:857`) is a seam of the constructor, so a test moves it with no real
  time. The Lease is a fake in the test, so its `keep` is a fake too.
- The guard covers a set of 4 tasks:
  `grep -n "asyncio.create_task" src/devops_cli/server/service.py` lists `_hold_rows` (`:999`),
  `_open_start_gate` (`:1005`), `_probe_loop` (`:1039`) and `_tick_loop` (`:1044`). This change guards
  the first and the last. `_probe_loop` already holds the guard (`:1054-1066`). `_open_start_gate`
  logs its error with its trace and raises (`:1025-1027`), which is the outcome of #9468 that
  `design.md` keeps in its Non-Goals.

## Existing Tool Considered

The alternatives check of the issue gives the verdict `none` and names no tool: the search found no
open library that guards a service poll loop, and this repository already keeps the guard of the
probe loop as a local `try`/`except`. The guard is 2 `try`/`except` blocks, 1 child task and 2 messages: about
2,500 tokens and under 1 hour to build, keep and fix, with no dependency to audit or update.

Internal code that the change deletes: none. The guards add lines, and the `DevOpsCLIError` path of
the read stays as it is.
