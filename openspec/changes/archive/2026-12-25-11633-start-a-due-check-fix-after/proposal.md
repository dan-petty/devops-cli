# Proposal

## Why

Issue #11633 reports that a stop signal in a poll of the row `watch` can delay a due `fix_checks`
step by 30 minutes. The earlier change #11527 (closed) restored the ledger entry of the pull
request whose own step was interrupted. A poll that stops while it evaluates a later pull request
keeps the new `failed` ledger entry with `next_read_at` 30 minutes ahead for each earlier pull
request that has a due `fix_checks` step, and the next round skips those pull requests instead of
starting their `fix_checks` Jobs.

## What Changes

- In `src/devops_cli/roadmap/watch_row.py`, snapshot the previous ledger entries at the start of
  `watch_round`, copying each `WatchLedgerEntry` so an in-place field change in the round does not
  change the snapshot. When `_process_poll` raises an exception, restore the snapshot entry of each
  pull request in `ctx.fix_due`, or remove the new entry when the ledger held none, before the
  `finally` block writes `watch.json`. Re-raise the exception after the restore.
- Add regression tests in `tests/roadmap/test_roadmap_sweep_sigterm.py` that run the real
  `watch_round` with two open drafts, a failed check and a due `fix_checks` step on the first
  draft, and a stop signal while the row evaluates the second draft. The tests assert that the
  ledger keeps the first draft's previous entry with no new `next_read_at` or `failed` verdict, that
  the next round starts its `fix_checks` Job, and that an uninterrupted poll writes the ledger
  entries of its passed and failed pull requests with their `verdict` and `next_read_at` values.
- Add requirements to capability `roadmap-watch-row` for the restored due fix-check ledger entry,
  the following `fix_checks` Job, and the ledger of an uninterrupted poll.

The change alters the ledger that the Service writes and the Jobs that later rounds start, so it
carries a spec delta.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: a stopped watch poll restores each due fix-check ledger entry before writing
  the ledger, the next round starts the restored pull request's `fix_checks` Job, and an
  uninterrupted poll keeps its recorded ledger entries.

## Impact

- Code: `src/devops_cli/roadmap/watch_row.py` (a ledger snapshot, one restore helper, and the
  exception path of `_process_poll` in `watch_round`).
- Tests: `tests/roadmap/test_roadmap_sweep_sigterm.py`.
- Specification: the change delta `specs/roadmap-watch-row/spec.md`, archived into
  `openspec/specs/roadmap-watch-row/spec.md`.
- No new dependency, setting, command, message or manifest. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 against this checkout at `34c82d600` for `origin/main` `4b3c05822`, with
`devops-cli` 0.428.3 and `openspec` 2.4.2:

- `src/devops_cli/roadmap/watch_row.py:714` appends the due pull request to `ctx.fix_due`, and
  `:721` calls `_record_verdict_entry`. That function writes `verdict: failed` and
  `next_read_at` 30 minutes ahead at `:543`; `_failed_head_in_backoff` at `:501-518` skips that
  head while `next_read_at` is in the future.
- `src/devops_cli/roadmap/watch_row.py:1882-1884` runs `_process_poll` inside a `try` whose
  `finally` writes `ctx.recorded_pulls` to `watch.json`. `run_fix_checks_round` runs only after that
  block at `:1888`, so an exception in the poll writes the ledger and starts no fix Job.
- `src/devops_cli/roadmap/watch_row.py:746-750` restores only the entry of the pull request whose
  own `_evaluate_pull` raised. An exception while evaluating a later pull request leaves the entry
  of each earlier pull request in `ctx.fix_due` unchanged in `ctx.recorded_pulls`.
- `src/devops_cli/roadmap/attempt_kill.py:79` declares `AttemptKilled` as a `BaseException`
  subclass, and `watch_round` does not catch it.
- `src/devops_cli/roadmap/watch_row.py:559-594` mutates an existing `WatchLedgerEntry` in place
  (`entry.ready_head = None`), and `:1441-1442` sets `entry.pre_merge_head` in place, so a
  snapshot of `ctx.recorded_pulls` must copy each entry.
- `tests/roadmap/test_roadmap_sweep_sigterm.py:202-340` holds the watch-round stop tests from
  #11527 (closed) and no test of two pull requests in one stopped poll.
- The read-only snapshot holds `issues/11527.json` with `state: closed`, and `pulls.json` holds no
  pull request for #11633.

## Existing Tool Considered

The alternatives check in the body of #11633 records verdict `none` with `Tool: none found` on
2026-12-25. No open, maintained tool or library covers restoring in-memory ledger entries inside
the project's own watch row. The fix belongs in `src/devops_cli/roadmap/watch_row.py`. Written
cost: about 1,500 tokens to build, keep and fix, and about 1 hour of elapsed time. Internal code
deleted: none; the change adds one restore helper and an exception path around the existing poll
call.
