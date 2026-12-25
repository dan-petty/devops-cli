# Proposal

## Why

A sweep that Argo stops at its deadline keeps the Valkey sweep lock
`roadmap:v1:lock:sweep:<owner>/<name>` for up to 300 seconds, because SIGTERM ends the process with
the default action and the `finally` of `acquire_sweep_lock` never runs. The next sweep of a webhook
event of that repository waits for the lock inside its own `activeDeadlineSeconds` of 600 s, so it
has about half of its time left and often reaches its deadline too. On 2026-12-24, 44 sweeps of one
repository ended with `retry exceeded workflow deadline`, 16 of them in a row. Issue #11404 asks for
the lock release and for a nonzero status when a sweep is stopped.

## What Changes

- `acquire_sweep_lock` (`src/devops_cli/roadmap/sweep.py`) runs its locked block under the existing
  helper `sigterm_raises` of `src/devops_cli/roadmap/attempt_kill.py`. The first SIGTERM while the
  sweep holds the lock raises `AttemptKilled` in the main thread, the block unwinds, and the existing
  `finally` of the function releases the lock. No second signal helper is added.
- `devops roadmap sweep` catches `AttemptKilled` and ends with its nonzero exit status, 143 for a
  stop outside an attempt, so a stop is a failure of the Job and counts one failed command. A stop
  names no failed part, because `keep_going` catches `Exception` and `AttemptKilled` is a
  `BaseException`.
- The lock release and the exit status are observable behavior of the sweep, so the change has a spec
  delta in the existing capability `roadmap-sweep`.
- It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-sweep`: three ADDED requirements, one for the lock release on SIGTERM, one for the nonzero
  exit status of the stopped sweep, and one for the reuse of `sigterm_raises` as the only SIGTERM
  handler of the sweep path.

## Impact

- `src/devops_cli/roadmap/sweep.py`, `src/devops_cli/commands/roadmap_jobs.py`.
- `tests/roadmap/test_roadmap_sweep_sigterm.py`, `tests/commands/test_roadmap_sweep_sigterm.py`, and
  one test of `tests/telemetry/test_roadmap_sweep_gauges.py` that expects today that the sweep goes on
  after SIGTERM.
- `docs/SERVICE_PATTERNS.md`, one row (WK2) and its list of tests.
- No dependency change, no new message, no option, no manifest change.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 against this tree:

- `sweep_cmd` (`src/devops_cli/commands/roadmap_jobs.py:1547-1598`) holds no `sigterm_raises`
  (`grep -n "sigterm" src/devops_cli/commands/roadmap_jobs.py` finds no handler), and
  `acquire_sweep_lock` (`src/devops_cli/roadmap/sweep.py:236-282`) has no handler either.
- The `devops` entry point installs `SigtermExport` (`src/devops_cli/entry.py:55`). With the default
  action before it, that handler sets `SIG_DFL` and sends the signal again
  (`src/devops_cli/telemetry/sigterm_export.py:315-317`), so the process ends by the signal and runs
  no `finally`. A probe of this tree with `install_sigterm_export()` and a `try/finally`: the
  interpreter printed no `FINALLY RAN` line and exited 143.
- The same probe shape with `sigterm_raises()` and a `finally` printed
  `released ['lock released'] status 143`, so the existing helper gives both the release and the
  nonzero status of `AttemptKilled` (`src/devops_cli/roadmap/attempt_kill.py:82-85`).
- `k8s/devops/workflowtemplate-roadmap-sweep.yaml:40` sets `activeDeadlineSeconds: 600` and
  `:70-72` retries the exit code 75 only, so a sweep stopped at its deadline is ended by SIGTERM and
  is not retried. `SWEEP_EVENT_LOCK_WAIT_SECONDS` is 300 s
  (`src/devops_cli/roadmap/sweep.py:86-88`) and its comment names the time that a stopped sweep
  keeps its lock.
- Census of `signal.signal` in `src/devops_cli/roadmap/`: 5 calls, 3 in `attempt_kill.py` (the
  handler of `sigterm_raises`) and 2 in `brain_audit.py` (`SigtermTracker`, no part of the sweep).
  `signal.` appears 0 times in `sweep.py` and 0 times in `commands/roadmap_jobs.py`.

## Existing Tool Considered

The alternatives block of #11404 records the verdict `none`: no open, maintained library releases a
distributed lock on SIGTERM. `redis-py` `Lock` gives `release` and no signal trigger
(`https://redis.readthedocs.io/en/stable/lock.html`). The change reuses the SIGTERM helper that the
repository already has (`sigterm_raises`), and builds only the call site in the lock context, the
catch in the command and two test files. Written cost: about 1,000 tokens to write, keep and fix,
and about 10 minutes of elapsed time. Internal code deleted: none.
