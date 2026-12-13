# Design

## Context

See `proposal.md` (Why) and the delta of `roadmap-service-loops`. The Service runs three tasks on its
event loop: the poll loop `_tick_loop` (`src/devops_cli/server/service.py:1112-1119`), the task of
the rows Lease `_hold_rows` (`:1068-1097`) and the probe loop `_probe_loop` (`:1047-1066`). The probe
loop already holds the guard of this change. The other two end at an error, and no reader sees the
error of an ended task (`:1300`). An ended poll task also reports unhealthy (`:1237-1238`), so the
kubelet restarts the pod with no record that names the error.

`_hold_rows` takes the Lease, reads the state of the rows in a worker thread (`:1075-1079`), starts
the workers and the poll, and then renews the Lease until it is lost (`:1090-1097`). A
`DevOpsCLIError` of the read logs `rows_start_failed` and ends the task, so `/healthz` fails and the
kubelet starts the container again. Every other error ends the task with no record.

`grep -n "asyncio.create_task" src/devops_cli/server/service.py` lists 4 tasks of the Service:
`_hold_rows` (`:999`), `_open_start_gate` (`:1005`), `_probe_loop` (`:1039`) and `_tick_loop`
(`:1044`). This change guards `_hold_rows` and `_tick_loop`. `_probe_loop` already holds the guard
(`:1054-1066`). `_open_start_gate` logs its error with its trace and raises (`:1025-1027`), so it
keeps the outcome of #9468 that `## Non-Goals` names. No task of the set is left with no guard and
no record.

## Goals

- An error of the poll or of the read of the state leaves one ERROR record with its trace and its
  kind, and the loop runs again.
- The Lease task keeps running after an error of the read, and the Lease stays renewed while the
  read is tried again, so no other pod takes the Lease and no pod starts a row without it.
- A read that fails with a `DevOpsCLIError`, and a loss of the Lease, end the task the way the
  Service already ends it: the rows task ends, `/healthz` fails, and the kubelet starts the
  container again.

## Non-Goals

- The probe loop and the start gate (`_open_start_gate`, `:1009-1032`). The probe loop already has
  the guard. The gate logs its error with its trace and raises (`:1025-1027`), so the pod stays
  unready and `/healthz` fails, which is the outcome that #9468 chose.
- No metric, alert, setting, manifest or workflow. The change adds no series, so no dashboard panel
  and no rule reads it.

## Decisions

### 1. One guard in each loop, and no supervisor task

`_tick_loop` gets a helper `_poll_or_log` that wraps `self._poll()` in `try`/`except Exception` and
logs with `exc_info=True`, as `_probe_loop` does (`:1054-1066`). `_hold_rows` gets a helper
`_read_state_for_rows(lease) -> bool` that wraps the read. A helper keeps `_hold_rows` inside the
nesting cap of `PLR1702` and gives each guard one responsibility.

### 2. `_tick_loop` reads the stop event before it polls

Today the loop polls once before it reads the stop event. The plan probe printed
`TICK stop_set=True poll_calls=1 task_done=True records=0`, so a loop that starts after the stop
polls once. The new loop reads the stop first:

```python
async def _tick_loop(self) -> None:
    while not self._stop_event.is_set():
        self._poll_or_log()
        await self.sleep_func(self.poll_interval())
```

The poll at the start stays, because the stop is not set when `_start_rows` makes the task
(`:1044`). `_stop_rows` cancels the task (`:1107-1108`) and `drain_and_stop` cancels and awaits it
(`:1259-1264`), so a stop still ends the loop at once.

### 3. The Lease is renewed while the read runs and is tried again

`_hold_rows` starts `lease.keep()` as a child task right after `acquire`, so the Lease is renewed
for as long as the task runs. The read of the state then runs in a worker thread, and a failure of it
is logged and read again after `lease.timing.retry`:

```python
async def _read_state_for_rows(self, lease: LeaseHolder, keeper: asyncio.Task[None]) -> bool:
    while not keeper.done() and not self._stop_event.is_set():
        try:
            await asyncio.to_thread(self._read_state)
            return not keeper.done()
        except DevOpsCLIError as error:
            logger.error(MESSAGES.serve.rows_start_failed.format(...), exc_info=True)
            return False
        except Exception as error:
            logger.error(MESSAGES.serve.rows_read_failed.format(...), exc_info=True)
        await self.sleep_func(lease.timing.retry)
    return False
```

`_hold_rows` keeps the order of its steps:

```python
await lease.acquire()
if self._stop_event.is_set():
    return
keeper = asyncio.create_task(lease.keep(), name="service-rows-lease-keep")
try:
    if await self._read_state_for_rows(lease, keeper) and not self._stop_event.is_set():
        self._start_rows()
        await keeper
finally:
    keeper.cancel()
if keeper.done():
    await keeper  # raises the error of `keep`, if it ended with one
    logger.error(MESSAGES.serve.rows_lease_lost.format(...))
    self._stop_rows()
```

The `finally` cancels `keep` when the task ends or an outer cancel arrives (`drain_and_stop` cancels
the rows task, `:1259-1264`), so no renewal runs after the task. A `keep` that returns before the
cancel means that the pod lost the Lease: the read loop stops, no row starts, and the task logs the
loss and stops the rows, as it does today after `keep` returns. A `DevOpsCLIError` of the read ends
the task with `keeper` still running, so the `finally` cancels it and the Lease ends 15 s after the
last renewal, as it does today.

This also renews the Lease during the first read. Today `keep` starts after the read, and the read
of a cluster volume takes tens of seconds (the comment at `:1076-1078`), so a slow read can already
let another pod take the Lease. The change fixes that with the same child task.

### 4. The two messages of `ServeMessages`

Beside `rows_start_failed` (`src/devops_cli/lang/en/messages.py`):

- `poll_failed`: "A poll of the Service raised an error, so the next poll runs in {seconds} s:
  {kind}: {error}"
- `rows_read_failed`: "The Service holds the Lease {lease} but could not read the state of its rows:
  {kind}: {error}. It reads the state again in {seconds} s."

Each call passes `exc_info=True`, so `TRY400` passes and the trace reaches the log.

## Rejected alternatives

- **A retry of the read with a time limit that ends the Lease task.** #9602 asks the Lease task to
  keep running, and no owner comment chose a limit, so the plan builds no limit. The renewal in a
  child task keeps the Lease with the pod during the retry, which the limit would protect.
- **A retry of the read with no renewal.** `_start_rows` reads no field of the Lease, the Lease lasts
  15 s, and another pod takes a Lease that its holder did not renew for that time
  (`src/devops_cli/k8s/lease.py:8-15`). A later read that returns would start the rows of a pod
  that holds no Lease. That breaks the requirement "One pod of the Service holds the rows" of
  `roadmap-service-deployment`.
- **Catch only `DevOpsCLIError` in the poll loop.** The plan probe showed that a `KeyError` from
  `_poll` ends the task with no record, so this keeps the defect.
- **Start the rows after a read that failed.** The read removes the clone of each retired lane and
  reads the ledger of the failures (`:1076-1079`), so a row would run on a stale clone and a stale
  ledger.
- **A supervisor task or a library.** The alternatives check of the issue gives the verdict `none`,
  and the local guard is 2 `try`/`except` blocks, 1 child task and 2 messages.

## Risks / Trade-offs

- A read that fails on every attempt keeps the Lease with the pod and starts no row. `/healthz`
  stays healthy for a pod that waits for its rows (`is_healthy` returns True while `_rows_started`
  is False), so the kubelet does not restart the container. Each attempt logs one ERROR record with
  its trace, each 2 s, so the cause is in the log. This is the behavior that #9602 asks for. A
  person repairs the volume, and the next read starts the rows with no restart.
- A poll that keeps failing logs one ERROR record for each interval (151 s by default), so the log
  grows at the poll rate and not faster. The record names the kind and the error, so a repeat reads
  as one cause.
- A read that blocks in its worker thread blocks the Lease task, but not the renewal: `keep` runs
  on the event loop in its own task.

## Migration Plan

None: the Service image of the release takes the change, and a rollout restarts the pod. No data,
setting or manifest changes, so no rollback step beyond the previous image.

## Open Questions

None.
