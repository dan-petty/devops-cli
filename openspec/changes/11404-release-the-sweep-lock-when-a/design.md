# Design

## Context

See `proposal.md` for why the lock stays held. The state that shapes the approach:

- `acquire_sweep_lock` (`src/devops_cli/roadmap/sweep.py:235-282`) resolves the Valkey client,
  acquires the lock, starts the renewal thread, yields `True`, and in its `finally` sets the stop
  event, joins the renewer and calls `_release_quietly(lock, key)` (`sweep.py:277-282`). Nothing
  installs a SIGTERM handler in that function or in its caller.
- `run_sweep_for_repo` (`sweep.py:285-353`) is the only caller of `acquire_sweep_lock`
  (`grep -rn "acquire_sweep_lock" src/` finds `sweep.py` and no other module), and `sweep_cmd`
  (`src/devops_cli/commands/roadmap_jobs.py:1547-1598`) is the only caller of `run_sweep_for_repo`.
- `sigterm_raises` (`src/devops_cli/roadmap/attempt_kill.py:107-119`) sets `_raise_killed` as the
  SIGTERM handler in the main thread, restores the handler that was there before, and sets no
  handler in another thread (`attempt_kill.py:112-114`). `_raise_killed` sets `SIG_DFL` first
  (`:98`), so a second SIGTERM ends the process at once. `AttemptKilled` is a `BaseException`
  (`:74`) and its `exit_status` is 143 when no kill class is given (`:82-85`).
- `keep_going` (`sweep.py:171-200`) catches `Exception`, so `AttemptKilled` passes through it and no
  failed part is appended.
- The `devops` entry point installs `SigtermExport` (`src/devops_cli/entry.py:55`). With the default
  action before it, that handler sets `SIG_DFL` and sends SIGTERM again
  (`src/devops_cli/telemetry/sigterm_export.py:315-317`), so the process ends by the signal and runs
  no `finally`. `sigterm_raises` replaces that handler for the length of its block and gives it back
  after (`attempt_kill.py:115-119`).

## Goals / Non-Goals

**Goals:**

- A sweep that holds the sweep lock releases it on the first SIGTERM, before the process ends.
- The stopped sweep ends with status 143, the `exit_status` of `AttemptKilled`, through the normal
  exit path of the command, so `main.py` records the exit and its span (`src/devops_cli/main.py:377-385`).
- The SIGTERM handling of the sweep path goes through `sigterm_raises` and through no other handler.
- The new tests fail on the tree before the change.

**Non-Goals:**

- No handler for the wait of a webhook sweep for the lock (`sweep.py:258-263`), where the sweep holds
  no lock and a default-action stop already leaves no lock behind.
- No change to `SWEEP_EVENT_LOCK_WAIT_SECONDS`, to the lock timeout, to the renewal loop, to
  `k8s/devops/workflowtemplate-roadmap-sweep.yaml` or to its `retryStrategy`.
- No new message, option, setting or dependency, and no change to `run_due_jobs`.

## Decisions

### The handler covers the locked block of `acquire_sweep_lock`

`sweep.py` imports `sigterm_raises` from `devops_cli.roadmap.attempt_kill` and wraps the `yield True`
of `acquire_sweep_lock` with it, inside the existing `try`/`finally`:

```python
    renewer.start()
    try:
        with sigterm_raises():
            yield True
    finally:
        stop_event.set()
        renewer.join(timeout=_RENEW_JOIN_TIMEOUT_SECONDS)
        _release_quietly(lock, key)
```

`AttemptKilled` leaves the `with` block, `sigterm_raises` gives the previous handler back, the
`finally` releases the lock, and the exception goes on to the caller. The release is the existing
`finally`, so no second release path exists. The `sweep.py` module gains no `signal` import
(`grep -n "signal\." src/devops_cli/roadmap/sweep.py` finds none before the change).

A probe of this tree ran the shape above: a `finally` inside the block printed its line and
`AttemptKilled.exit_status` was 143. The same shape with `install_sigterm_export()` and no
`sigterm_raises` printed no line of the `finally` and exited 143.

### `sweep_cmd` catches `AttemptKilled` and exits with its status

`src/devops_cli/commands/roadmap_jobs.py` imports `AttemptKilled` from
`devops_cli.roadmap.attempt_kill` beside the other local imports of `sweep_cmd` (`:1572-1574`),
wraps the repository loop (`:1584-1595`) in `try`, and adds:

```python
    except AttemptKilled as killed:
        raise typer.Exit(killed.exit_status) from None
```

`killed.exit_status` is 143 outside an attempt (`attempt_kill.py:85`). This is the shape that
`_stage_phase` uses for the agent phase (`roadmap_jobs.py:1013-1014`). The command writes no failed
part line, because `keep_going` lets `AttemptKilled` pass (`sweep.py:183`), and the cleanup of absent
repositories (`:1596-1597`) does not run after a stop.

### The tests send SIGTERM only after they see the handler

The in-process tests follow `tests/roadmap/test_attempt_kill.py:4-5,31-35`: they assert that
`signal.getsignal(signal.SIGTERM)` is no longer the default before they call
`signal.raise_signal(signal.SIGTERM)`, so a missing handler fails the test and does not end the test
worker.

- `tests/roadmap/test_roadmap_sweep_sigterm.py` holds the unit tests of `acquire_sweep_lock` with a
  `MagicMock` lock and client, in the style of
  `tests/roadmap/test_roadmap_sweep.py:137-149`, and the source test over `sweep.py` and
  `roadmap_jobs.py`.
- `tests/commands/test_roadmap_sweep_sigterm.py` runs `cli("roadmap", "sweep", "--repo", REPO)` with
  the fixtures `keyring_store` and `roadmap_state_valkey`, a single `sweep.SWEEP_ROWS` row whose
  runner sends SIGTERM, and the sentinel key `shared_state.SENTINEL_KEY` on the fake server, as
  `tests/commands/test_roadmap_sweep_result_lines.py:44-49` does, because `install_shared_windows`
  requires it (`src/devops_cli/roadmap/shared_state.py:481`). It reads the lock key with
  `FakeValkey(server=valkey_server, decode_responses=True).exists(sweep_lock_key(REPO))`, the pattern
  of `tests/commands/test_roadmap_halt.py:57`.

### One test of today changes

`test_the_deadline_in_a_later_repository_keeps_the_time_of_the_earlier_one`
(`tests/telemetry/test_roadmap_sweep_gauges.py:85-102`) sends SIGTERM in a row of the second
repository and expects that the sweep goes on, because a Python handler is in place under
`SigtermExport`. With the change `AttemptKilled` leaves `run_sweep_for_repo` at the signal, and the
test fails: a probe of this tree with the block above gave 1 failed and 66 passed over the files that
call `run_sweep_for_repo`, `acquire_sweep_lock` or `devops roadmap sweep`. The scenario of the living
spec stays ("The deadline ends a later repository", `openspec/specs/metric-instruments/spec.md`): the
collector holds the time of the first repository. Only the time of the export moves, from the signal
to the exit of the command, which sends the queued telemetry. The changed test passed in the same
probe.

### Risks

- A second SIGTERM during the release ends the process at once, because `_raise_killed` set `SIG_DFL`
  (`attempt_kill.py:98`), and the lock can then stay for its 300 s timeout. Argo sends one SIGTERM and
  the pod grace period is 30 s, so the release, one `EVALSHA` to Valkey, ends well before a second
  signal can come.

## Rejected alternatives

- **Install `sigterm_raises` around the whole body of `sweep_cmd`.** The command also waits up to
  300 s for the lock of another sweep and runs the cleanup of absent repositories with no lock held
  (`roadmap_jobs.py:1586-1597`, `sweep.py:258-263`). A default-action stop there already ends the
  process with status 143 and no lock to lose (`sigterm_export.py:315-317`), so a handler over the
  whole command changes no lock outcome and replaces the telemetry export handler
  (`sigterm_export.py:352`) for those parts.
- **Add a `signal.signal` handler inside `acquire_sweep_lock`.** #11404 forbids a second signal
  helper, and `attempt_kill.py:97-119` already holds the handler, the stop of the recorded children
  and the nonzero status.
- **Keep the 300 s lock timeout and let the next sweep wait.** #11404 records 44 sweeps of one
  repository that ended with `retry exceeded workflow deadline`, 16 of them in a row, and
  `SWEEP_EVENT_LOCK_WAIT_SECONDS` is 300 s of the 600 s deadline (`sweep.py:86-88`,
  `k8s/devops/workflowtemplate-roadmap-sweep.yaml:40`).

## Open Questions

None.
