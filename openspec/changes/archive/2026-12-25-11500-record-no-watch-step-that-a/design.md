# Design

## Context

See `proposal.md` for the motivation. `_evaluate_pull` (`src/devops_cli/roadmap/watch_row.py:553`)
calls `_record_verdict_entry` at `:674`. That function captures the current ledger entry as
`previous`, writes the new `WatchLedgerEntry` with the verdict and any 30-minute failed-head
backoff (`:523-550`), and returns `previous`. The `try` at `:676` then covers `_hold_pre_merge`
(`:677`) and `_apply_due_steps` (`:686`). The `except DevOpsCLIError` at `:699` restores
`previous_entry` or removes the key (`:700-703`) and re-raises.

`AttemptKilled` inherits `BaseException` (`src/devops_cli/roadmap/attempt_kill.py:74`), so the
present guard does not catch it. `watch_round` writes the ledger in a `finally`
(`src/devops_cli/roadmap/watch_row.py:1813-1816`), so the stopped round persists the new entry:

- For a failed head, `:534-535` writes `next_read_at` 30 minutes ahead, and
  `_failed_head_in_backoff` at `:496-510` skips the same head until then. A stop in `mark_draft`
  therefore delays the draft by 30 minutes.
- `_hold_pre_merge` sets `entry.pre_merge_head = head_sha` at `:1374` before it posts the comment
  at `:1379`, and `:1366-1368` skips the head when `pre_merge_head` equals the head and auto-merge
  is not armed. A stop in the comment therefore skips the comment on that head.

`_draft_bot_pull` (`src/devops_cli/roadmap/watch_row.py:1153-1162`) runs `mark_draft` before it
increments `watch.cycles`, so a stop there leaves the cycle count unchanged.

## Goals / Non-Goals

**Goals:**

- Restore the pull request ledger entry on an `AttemptKilled` stop in `_hold_pre_merge` or
  `_apply_due_steps`, and re-raise the stop.
- Keep the existing `DevOpsCLIError` rollback and propagation.
- Prove both rollbacks with the real `watch_round`, the fake GitHub and the fake store.

**Non-Goals:**

- Change the serialization fault of #11456 (open), where pydantic turns `AttemptKilled` into an
  `Exception`.
- Change the 30-minute backoff, the draft cycles, the pre-merge gate or the order of the steps.
- Add rollback to other rows or change the `watch.json` schema.

## Decisions

### Restore `previous_entry` on every exception from the two steps

Change `except DevOpsCLIError:` at `src/devops_cli/roadmap/watch_row.py:699` to
`except BaseException:`. Keep the body that restores `previous_entry` or pops `pr_number`, and
keep the bare `raise`. `BaseException` covers `AttemptKilled`, `KeyboardInterrupt` and
`SystemExit`; re-raising preserves the stop that the sweep handles.

Restoring `previous_entry` (and not the entry that `_record_verdict_entry` wrote at `:674`) is
necessary for the draft scenario. With the entry written at `:674`, a failed head keeps
`next_read_at` 30 minutes ahead (`:534-535`), and the next round skips the head in
`_failed_head_in_backoff` (`:496-510`) before it reaches `mark_draft`. The rollback therefore
returns the ledger to the value before the round's update, or removes the key when the ledger held
no entry.

A successful `try` body keeps the new entry: `_hold_pre_merge` keeps `pre_merge_head` (`:1374`),
`_draft_bot_pull` increments `watch.cycles` (`:1161`), and `_apply_due_steps` removes the entry on
`STATUS_SYNC` (`:1322`). The rollback runs only on an exception.

### Prove the behavior with the real watch round

Extend `tests/roadmap/test_roadmap_sweep_sigterm.py` with tests that use `InMemoryRoadmapStore`,
`github_api_and_gh`, `keyring_store`, `cluster` and `tmp_path`. Each test seeds a prior
`WatchLedgerEntry` in `watch.json` so it can assert the exact restored value, not only the absence
of the new mark.

- For the draft scenario, seed a ready bot pull request with a failed required check and an empty
  compare read. Monkeypatch `devops_cli.roadmap.steps.ready._check_head` to raise `AttemptKilled`
  on its first call and return `None` on its second call, and answer `gh pr ready` through the
  process fake. The first `watch_round` raises `AttemptKilled` and leaves the prior ledger entry.
  The second round calls `mark_draft` again and reports the pull request in `result.marked_draft`.
  Patch `_check_head` rather than `mark_draft` so the real `mark_draft` runs and the stop comes
  from inside it.
- For the pre-merge comment, seed a green delivery pull request whose change holds an unfinished
  `tasks.md` step, and route the compare, file and comment reads. Monkeypatch
  `devops_cli.roadmap.watch_row.post_client_job_comment` to raise `AttemptKilled` on its first call
  and call the real function after that. The first round raises `AttemptKilled` and keeps the prior
  entry; the second reads the gate again, posts one comment and reports the pull request in
  `result.held_pre_merge`.
- For `DevOpsCLIError`, monkeypatch
  `devops_cli.roadmap.watch_row._apply_due_steps` to raise `DevOpsCLIError`, route an empty
  compare read, and assert that the error propagates and the prior entry stays. This test passes
  before and after the change and guards the existing behavior.

Injecting `AttemptKilled` keeps the tests deterministic and offline; the real signal handler and
lock release already have tests in `tests/roadmap/test_roadmap_sweep_sigterm.py:20-71` and
`tests/roadmap/test_attempt_kill.py`.

## Rejected alternatives

- **Catch only `AttemptKilled` beside `DevOpsCLIError`.** `AttemptKilled` is a `BaseException`
  (`src/devops_cli/roadmap/attempt_kill.py:74`) and `watch_row.py:699` catches only
  `DevOpsCLIError`. Catching the two classes together fixes the described stop, but another
  `BaseException` that unwinds the same `try` (`KeyboardInterrupt` or `SystemExit`) still leaves
  the stale entry in `watch.json` (`watch_row.py:1813-1816`). `BaseException` covers each abnormal
  exit of the two steps with the same restore and re-raise.
- **Move the restore to an unconditional `finally`.** The `try` body at `watch_row.py:676-698`
  runs two steps that can succeed one at a time: `_hold_pre_merge` keeps `pre_merge_head` at
  `:1374`, `_draft_bot_pull` increments `watch.cycles` at `:1161`, and `STATUS_SYNC` removes the
  entry at `:1322`. A `finally` would erase the marks of a step that completed when the later step
  raises. The restore belongs in the exception handler only.
- **Use `tests/support/sigterm_children.py` to send a real SIGTERM.** A child process that sends
  the signal adds process timing to a test of the ledger restore, and the handler behavior is
  already proved in `tests/roadmap/test_attempt_kill.py:28-48`. Raising `AttemptKilled` in the test
  process exercises the same exception path in `_evaluate_pull`.

## Risks / Trade-offs

- **A ledger entry from a stopped round before this change is not cleaned.** It can still delay a
  failed head by up to 30 minutes or skip the hold comment for its head. The change adds no
  migration and prevents new stale entries.
- **A stop after `_hold_pre_merge` succeeded restores the entry from before that step.** The next
  round reads the gate again and writes the hold comment again. `post_client_job_comment` keeps
  one comment per key, and this is the same behavior as the present `DevOpsCLIError` rollback at
  `watch_row.py:699-703`.
- **Broad catch on `BaseException` can hide nothing.** The handler restores the entry and re-raises
  the same exception, so no error is swallowed.

## Migration Plan

No data migration. The fix changes only the exception guard in `_evaluate_pull`; rolling back
restores the old guard and the old stale-entry behavior.

## Open Questions

None.
