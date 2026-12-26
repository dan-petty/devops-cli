# Proposal

## Why

Issue #11500 reports that a SIGTERM that stops the row `watch` during a step of a pull request leaves
the step recorded in the watch ledger, so the next round skips the step. Since #11404 (closed as
completed), `sigterm_raises` raises `AttemptKilled`, which is a `BaseException`
(`src/devops_cli/roadmap/attempt_kill.py:74`). In `src/devops_cli/roadmap/watch_row.py:674-703`,
`_evaluate_pull` records the pull request entry before it runs `_hold_pre_merge` and
`_apply_due_steps`, but its rollback catches only `DevOpsCLIError`. `watch_round` then writes
`ctx.recorded_pulls` to `watch.json` in its `finally`
(`src/devops_cli/roadmap/watch_row.py:1813-1816`). A stop during `mark_draft` keeps the failed-head
backoff and delays the draft, and a stop during the pre-merge hold comment keeps `pre_merge_head`
for that head and stops the comment. Issue #11456 (open) covers a separate fault, where pydantic
turns `AttemptKilled` into `PydanticSerializationError`.

## What Changes

- In `src/devops_cli/roadmap/watch_row.py`, change the rollback guard of `_evaluate_pull` from
  `except DevOpsCLIError` to `except BaseException`, keep restoring `previous_entry` (or removing
  the entry when it was absent), and re-raise the exception. This covers `AttemptKilled` and keeps
  the present `DevOpsCLIError` rollback.
- Add regression tests in `tests/roadmap/test_roadmap_sweep_sigterm.py` that run the real
  `watch_round` with a fake GitHub and fake store. They raise `AttemptKilled` inside `mark_draft`
  and inside the pre-merge hold comment, and raise `DevOpsCLIError` inside `_apply_due_steps`. They
  assert that the ledger entry is restored, the exception propagates, and the next round makes the
  interrupted step.
- Add requirements to capability `roadmap-watch-row` for the rollback of an interrupted step and
  the preserved `DevOpsCLIError` rollback.

The change alters the ledger that the Service writes and the steps of later rounds, so it carries a
spec delta.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: a watch round that `AttemptKilled` stops restores the pull request ledger
  entry and makes the step again in the next round; a `DevOpsCLIError` keeps its rollback.

## Impact

- Code: `src/devops_cli/roadmap/watch_row.py` (one `except` clause in `_evaluate_pull`).
- Tests: `tests/roadmap/test_roadmap_sweep_sigterm.py`.
- Specification: the change delta `specs/roadmap-watch-row/spec.md`, archived into
  `openspec/specs/roadmap-watch-row/spec.md`.
- No new dependency, setting, command, message or manifest. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 against `origin/main` `eed898ef5` in this checkout, with `devops-cli
0.424.12` and `openspec` 2.4.1:

- `src/devops_cli/roadmap/watch_row.py:674-703` calls `_record_verdict_entry` before the `try` that
  runs `_hold_pre_merge` (`:677`) and `_apply_due_steps` (`:686`), and catches only
  `DevOpsCLIError` at `:699`. The rollback at `:700-703` restores `previous_entry` or removes the
  key.
- `uv run python -c` printed the method resolution order of `AttemptKilled` as `AttemptKilled,
  BaseException, object`, and `src/devops_cli/roadmap/attempt_kill.py:74` declares the class.
- `src/devops_cli/roadmap/watch_row.py:1813-1816` writes the ledger in the `finally` of
  `watch_round`, so a stopped round persists the current `ctx.recorded_pulls` mapping.
- `src/devops_cli/roadmap/watch_row.py:496-510` skips a failed head while `next_read_at` is in the
  future, and `:534-535` sets `next_read_at` 30 minutes ahead. A stopped round that keeps the
  failed entry delays the next `mark_draft` by 30 minutes.
- `src/devops_cli/roadmap/watch_row.py:1366-1368` skips `_hold_pre_merge` when `pre_merge_head`
  equals the head and auto-merge is not armed, and `:1374` sets `pre_merge_head` before the comment
  at `:1379`. A stopped round that keeps that mark skips the comment on the same head.
- `src/devops_cli/roadmap/watch_row.py:1153-1162` runs `mark_draft` before it increments
  `watch.cycles`, so a stop in `mark_draft` also leaves the cycle count unchanged.
- `tests/roadmap/test_roadmap_sweep_sigterm.py:20-71` holds the three lock and handler tests and no
  test of the watch ledger.
- The read-only snapshot lists #11500 and #11456 open, and holds #11404 closed as completed.

## Existing Tool Considered

The alternatives check in the body of #11500 records the verdict `none` (`Tool: none found` on
2026-12-25). No open, maintained tool or library covers this internal exception-handling change;
the fix is one exception clause in `src/devops_cli/roadmap/watch_row.py`. Written cost: about 1,500
tokens to build, keep and fix, and under 10 minutes of elapsed time. Internal code deleted: none;
the change widens the guard of the present rollback.
