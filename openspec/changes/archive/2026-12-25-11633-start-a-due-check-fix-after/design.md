# Design

## Context

See `proposal.md` for the motivation. `_evaluate_pull` (`src/devops_cli/roadmap/watch_row.py:599`)
adds a pull request with a due `fix_checks` step to `ctx.fix_due` at `:714` and then records its
verdict entry through `_record_verdict_entry` at `:721`. `_record_verdict_entry` writes a `failed`
verdict with `next_read_at` 30 minutes ahead (`:529-556`). Its own `except BaseException` at
`:746-750` restores only the entry of the pull request whose evaluation raised.

`watch_round` (`src/devops_cli/roadmap/watch_row.py:1839`) builds `ctx.recorded_pulls` from the
ledger at `:1875` and runs `_process_poll` inside a `try` whose `finally` writes the ledger at
`:1882-1884`. `run_fix_checks_round` starts the Jobs only after that block at `:1888`. Thus a stop
signal raised while the poll evaluates a later pull request leaves the new `failed` entry of each
earlier due fix-check pull request in `watch.json`, and the next round skips that pull request in
`_failed_head_in_backoff` (`:501-518`) until `next_read_at`.

`WatchLedgerEntry` is a Pydantic model (`src/devops_cli/roadmap/watch_row.py:277`), and the round
changes existing entries in place: `_with_review_records` sets `entry.ready_head = None` at `:594`,
and `_hold_pre_merge` sets `entry.pre_merge_head = head_sha` at `:1442`. A snapshot of the mapping
alone shares these entry objects with `ctx.recorded_pulls`.

## Goals / Non-Goals

**Goals:**

- Restore the previous ledger entry of each pull request in `ctx.fix_due` when the poll raises an
  exception, before `watch.json` is written, and re-raise the exception.
- Let the next round evaluate such a pull request without the failed-head backoff of the stopped
  poll and start its `fix_checks` Job.
- Keep the ledger of an uninterrupted poll unchanged.
- Prove the three behaviors with the real `watch_round`, a fake GitHub and a fake store.

**Non-Goals:**

- Restore entries of pull requests that are not in `ctx.fix_due`, such as a pull request with a
  due step of another kind, or change `ctx.conflict_due`.
- Change `_evaluate_pull`'s rollback of the interrupted pull request, the 30-minute backoff, the
  `FixDue` dataclass or the order of the steps.
- Change the `watch.json` schema or add a migration for entries that an earlier stopped round left.

## Decisions

### Snapshot the previous entries in `watch_round`

At the start of `watch_round`, copy the ledger entries into a separate mapping whose values are
copies of each `WatchLedgerEntry`, for example with `entry.model_copy()`. Pass that snapshot to a
small helper in `src/devops_cli/roadmap/watch_row.py` that loops over `ctx.fix_due`. For each due
pull request it writes the snapshot entry back to `ctx.recorded_pulls`, or removes the key when the
snapshot held no entry. Call the helper from `except BaseException` around `_process_poll`, before
the `finally` writes the ledger, and re-raise the same exception.

A copy of each entry is necessary because the round mutates existing entries in place
(`watch_row.py:594` and `:1442`), so a shallow copy of the mapping could hold the changed model.
Restoring a due pull request returns its `ready_head`, `pre_merge_head`, `next_read_at` and verdict
to the values that the ledger held before the round. Removing the key when the previous ledger held
none leaves the next round with no failed-head backoff for that head.

The helper runs only when `_process_poll` raises. A successful poll keeps the entries that the
round records, including the 30-minute failed-head backoff and the step marks. The exception is
re-raised after the restore, so the sweep still handles the stop. `ctx` is discarded after the
exception, so no further cleanup of `ctx.fix_due` is necessary.

### Prove the behavior with the real watch round

Extend `tests/roadmap/test_roadmap_sweep_sigterm.py` with helpers that seed a drafted delivery, a
GraphQL node for it, and a prior ledger entry. Use `config(roadmap={"fix_checks": {"mode": "on"}})`
so a delivery draft with a failed `Tests & Coverage` check gets `DueStep.FIX_CHECKS`. Use two open
drafts: the first draft closes an item with `implement.pr` and `implement.result` equal to
`drafted`, and the second draft closes an item that the ready path does not take. Route the compare
read with no changed files for both heads.

- **Stopped poll restores the due fix-check entry.** Give the first draft a prior
  `WatchLedgerEntry` with `ready_head` set and an older `next_read_at` and `verdict` that are not
  the failed entry of the new round. Patch `watch_row.read_changed_files` to raise `AttemptKilled`
  for the second draft's head on its first call and call the real function after that. Assert that
  `watch_round` raises `AttemptKilled`, the ledger entry of the first draft equals the prior
  entry, and no `fix_checks` Job exists in the fake cluster.
- **Next round starts the fix-check Job.** After the stopped round, add the CronJob template to
  the fake cluster, route the pull request head read, and run `watch_round` again. Assert that the
  round reports the first draft in `result.fix_checks.created` and creates its `fix_checks` Job.
- **Uninterrupted poll keeps the ledger.** Run the same two-draft setup with no exception and
  assert that the ledger holds `verdict: failed` with `next_read_at` 30 minutes ahead for the
  failed draft and `verdict: ready` with no `next_read_at` for the passed draft. Stub
  `watch_row.run_fix_checks_round` to isolate the ledger.

Raising `AttemptKilled` in the test process exercises the same exception path that the real
`sigterm_raises` handler gives (`src/devops_cli/roadmap/attempt_kill.py:79`).

## Rejected alternatives

- **Store the previous `WatchLedgerEntry` in each `FixDue`.** `FixDue` is a frozen dataclass at
  `src/devops_cli/roadmap/fix_checks_row.py:193-206`, and its callers and tests build it directly
  (for example `src/devops_cli/roadmap/job_probe.py:99` and
  `tests/roadmap/test_roadmap_fix_checks_row.py:78`). Extending it changes the fix-checks round and
  its callers for the same restore that a snapshot in `watch_row.py` gives.
- **Reload `watch.json` from disk in the exception handler.** `ledger.pulls` at the start of the
  round is already in memory, and `watch_round` writes the whole mapping only in its `finally`
  (`watch_row.py:1884`). A later reload would discard the entries that the stopped round already
  recorded for pull requests that are not in `ctx.fix_due`, and add a file read to the exception
  path. The snapshot restores only the due fix-check pull requests.
- **Restore every entry in `ctx.recorded_pulls`.** A stopped poll can follow completed evaluations
  of pull requests with no due `fix_checks`, such as a passed pull request or a due step of another
  kind. Restoring them would discard their recorded verdict and step marks. The issue names the
  pull requests in `ctx.fix_due`, so the restore loops over only those.

## Risks / Trade-offs

- **A stale entry from an earlier stopped round is not cleaned.** An entry written by a round
  before this change can still delay a failed head by up to 30 minutes. The change adds no
  migration and prevents new stale entries.
- **A restored due fix-check pull request repeats its other steps in the next round.** The restore
  returns the whole previous entry, so a step that completed for that pull request before the
  exception runs again. The next round is idempotent for the step marks and Job names, and this
  matches the existing rollback for the interrupted pull request at `watch_row.py:746-750`.
- **The broad exception handler cannot hide a stop.** It restores entries and re-raises the same
  exception, so no error is swallowed.

## Migration Plan

No data migration. Rolling back removes the snapshot, the restore helper and the exception path;
the old stopped-poll behavior returns.

## Open Questions

None.
