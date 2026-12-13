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
- A loop that cannot go on ends the way the Service already ends it: the rows task ends, `/healthz`
  fails, and the kubelet starts the container again.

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

### 3. The read of the state retries for the window of the renew deadline

The read runs again after `lease.timing.retry` for an error that is no `DevOpsCLIError`, and the
attempts stop when `lease.timing.renew_deadline` has passed since the read started:

```python
async def _read_state_for_rows(self, lease: LeaseHolder) -> bool:
    deadline = self.clock() + timedelta(seconds=lease.timing.renew_deadline)
    while True:
        try:
            await asyncio.to_thread(self._read_state)
            return True
        except DevOpsCLIError as error:
            logger.error(MESSAGES.serve.rows_start_failed.format(...), exc_info=True)
            return False
        except Exception as error:
            if self.clock() >= deadline:
                logger.error(MESSAGES.serve.rows_read_stopped.format(...), exc_info=True)
                return False
            logger.error(MESSAGES.serve.rows_read_failed.format(...), exc_info=True)
        await self.sleep_func(lease.timing.retry)
        if self._stop_event.is_set():
            return False
```

`_hold_rows` keeps its shape and returns when the helper returns False:

```python
await lease.acquire()
if self._stop_event.is_set():
    return
if not await self._read_state_for_rows(lease):
    return
if self._stop_event.is_set():
    return
self._start_rows()
await lease.keep()
```

The window is `renew_deadline` (10 s, `src/devops_cli/config/constants.py:2033`) and not `duration`
(15 s, `:2034`) because `keep` already treats `renew_deadline` as the time after which the holder
must stop its work (`src/devops_cli/k8s/lease.py:119-128`). So the read never starts a row after the
time at which the Lease holder of this code gives up.

`timedelta` joins the `datetime` import of the module (`:14`). `self.clock()` is the wall clock seam
of the manager (`:888`), and a test moves it with a fake clock that its `sleep_func` advances. Each
failed attempt writes one record: the retry record names the wait, and the last attempt writes
`rows_read_stopped` in place of the retry record, so one failure gives one record.

### 4. The three messages of `ServeMessages`

Beside `rows_start_failed` (`src/devops_cli/lang/en/messages.py:2743`):

- `poll_failed`: "A poll of the Service raised an error, so the next poll runs in {seconds} s:
  {kind}: {error}"
- `rows_read_failed`: "The Service holds the Lease {lease} but could not read the state of its rows:
  {kind}: {error}. It reads the state again in {seconds} s."
- `rows_read_stopped`: "The Service holds the Lease {lease} but could not read the state of its rows
  for {seconds} s, so no row starts and /healthz reports unhealthy until the container starts again:
  {kind}: {error}"

Each call passes `exc_info=True`, so `TRY400` passes and the trace reaches the log.

## Rejected alternatives

- **An unbounded retry of the read.** The issue asks the Lease task to keep running. Evidence
  against it: `_start_rows` reads no field of the Lease (`:1034-1045`), the Lease lasts 15 s
  (`src/devops_cli/config/constants.py:2034`), and another pod takes a Lease that its holder did not
  renew for that time (`src/devops_cli/k8s/lease.py:8-15`). A retry with no window neither renews the
  Lease nor starts a row, so the pod reports healthy with no row (`is_healthy` is True while
  `_rows_task` runs and `_rows_started` is False, `:1221-1239`) while another pod runs the rows, and
  a later read that returns would start the rows of a pod that holds no Lease. That breaks the
  requirement "One pod of the Service holds the rows" of `roadmap-service-deployment`.
- **Catch only `DevOpsCLIError` in the poll loop.** The plan probe showed that a `KeyError` from
  `_poll` ends the task with no record, so this keeps the defect.
- **Start the rows after a read that failed.** The read removes the clone of each retired lane and
  reads the ledger of the failures (`:1076-1079`), so a row would run on a stale clone and a stale
  ledger.
- **A supervisor task or a library.** The alternatives check of the issue gives the verdict `none`,
  and the local guard is 2 `try`/`except` blocks with 3 messages.

## Risks / Trade-offs

- A read that fails on every attempt ends the rows task within 10 s, and the kubelet restarts the
  container, so a volume that stays unreadable gives a restart loop → the ERROR records name the
  error and the window, and a person repairs the volume. Today the same fault restarts the pod at
  once with no record.
- A poll that keeps failing logs one ERROR record for each interval (151 s by default), so the log
  grows at the poll rate and not faster → the record names the kind and the error, so a repeat
  reads as one cause.
- The window counts from the start of the read, and a read that blocks in a worker thread uses it
  up. A read that returns starts the rows, as today.

## Migration Plan

None: the Service image of the release takes the change, and a rollout restarts the pod. No data,
setting or manifest changes, so no rollback step beyond the previous image.

## Open Questions

- The issue asks the Lease task to keep running with no window. This plan bounds the retries at
  `renew_deadline` for the reason under `## Rejected alternatives`. An owner who wants no window must
  also decide how the pod renews the Lease while it reads, and that decision changes the two
  requirements of `roadmap-service-loops` that name the retry and its window.
