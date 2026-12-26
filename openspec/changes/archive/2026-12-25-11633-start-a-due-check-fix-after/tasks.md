# Tasks

## 1. Behavior: restore due fix-check ledger entries after a stopped poll

Kind: behavior. Reads: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/fix_checks_row.py`, `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/test_roadmap_sweep_sigterm.py`. Changes: `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/test_roadmap_sweep_sigterm.py`.

- [x] 1.1 In `tests/roadmap/test_roadmap_sweep_sigterm.py`, add the imports and shared helpers for two open drafts: a helper that seeds an item In Review with a delivery draft (`implement.result` equal to `drafted` and `implement.pr` equal to the draft, as in `tests/roadmap/test_roadmap_watch_row.py:644-660`), a helper that routes the compare read with no changed files for a head, and a helper that writes one prior `WatchLedgerEntry` to `watch.json`. Add these tests with `config(roadmap={"fix_checks": {"mode": "on"}})`:
  - `test_a_watch_round_stopped_in_the_poll_restores_the_due_fix_ledger_entry`: seed a delivery draft A with a failed `Tests & Coverage` check and a prior `WatchLedgerEntry` with `ready_head` set and an older `next_read_at`, seed an open draft B with a passing check, answer `POST /graphql` with both nodes, route the compare read for both heads, and patch `watch_row.read_changed_files` to raise `AttemptKilled` for B's head and call the real function after that. Assert that `watch_round` raises `AttemptKilled` with exit status 143, `WatchLedger.read(ledger_path).pulls[pull_a]` equals the prior entry, and the fake cluster holds no `fix_checks` Job.
  - `test_the_round_after_a_stopped_poll_starts_the_fix_checks_job`: after the same stopped first round, add `cronjob_template(RUNNER_TEMPLATE)` to the fake cluster, route the pull request head read for A, and run `watch_round` again. Assert that `result.fix_checks.created` holds one created Job for A and that the fake cluster holds the `fix_checks` Job for A.
  - `test_an_uninterrupted_watch_round_writes_the_failed_and_ready_ledger_entries`: run the same two-draft setup with no exception and a stub `watch_row.run_fix_checks_round` that returns `FixChecksRound()`. Assert that the ledger entry of A has `verdict: failed` and `next_read_at` 30 minutes after `NOW`, and that the entry of B has `verdict: ready` and `next_read_at` is `None`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k "stopped_in_the_poll or after_a_stopped_poll or uninterrupted_watch_round"` fails on the two stopped-poll tests before task 1.2, and the uninterrupted test guards the success path.
- [x] 1.2 In `src/devops_cli/roadmap/watch_row.py`, add a snapshot of the previous ledger entries at the start of `watch_round`, with each `WatchLedgerEntry` copied through `model_copy()` so in-place field changes do not alter the snapshot. Add a helper `_restore_due_fix_entries(ctx, prior_pulls)` that loops over `ctx.fix_due`, restores the snapshot entry for each due pull request in `ctx.recorded_pulls`, or removes the key when the snapshot held no entry. Change the `try` around `_process_poll` in `watch_round` to `except BaseException` that calls the helper and re-raises, keeping the `finally` ledger write.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k "stopped_in_the_poll or after_a_stopped_poll or uninterrupted_watch_round"` passes, and then `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py` passes.

## 2. Checks: confirm the changed files and the change delta

Kind: other.

- [x] 2.1 Run the linter on the changed Python files and confirm it reports no finding.
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/watch_row.py tests/roadmap/test_roadmap_sweep_sigterm.py`
- [x] 2.2 Validate the change with strict validation and confirm it passes with no finding.
  - Verification: `$ openspec validate 11633-start-a-due-check-fix-after --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11633-start-a-due-check-fix-after`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py -k "stopped_in_the_poll or after_a_stopped_poll or uninterrupted_watch_round"` on `origin/main` and post in one comment on #11633 that the three watch-round tests pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
