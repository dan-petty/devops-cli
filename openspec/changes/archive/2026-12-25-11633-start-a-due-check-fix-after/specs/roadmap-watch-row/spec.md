# Spec Delta

## ADDED Requirements

### Requirement: A stopped watch poll restores the ledger entries of due fix checks
When a poll of the row `watch` ends with an exception, the row SHALL restore the ledger entry of
each pull request in the due fix-checks list to the value it had before the round, or remove the
entry when there was none, before it writes the ledger, and SHALL propagate the exception. The
ledger SHALL keep no failed-head backoff or step mark from the stopped poll for those pull
requests.

#### Scenario: Stop signal while the row evaluates a second pull request
- **WHEN** pull request A has a failed check and a due `fix_checks` step, the round records a
  `failed` entry with `next_read_at` for A before the poll stops while the row evaluates pull
  request B, and the ledger held a previous entry for A
- **THEN** the written ledger holds A's entry from before the round, with no new `next_read_at`
  and no `failed` verdict from the stopped round

#### Scenario: Previous step marks and next_read_at survive a stopped poll
- **WHEN** pull request A has a prior `WatchLedgerEntry` with `ready_head` and `next_read_at` set,
  and the interrupted poll records a new `failed` entry for A before the exception
- **THEN** the written ledger keeps the prior `ready_head` and `next_read_at` values for A

### Requirement: The next watch round starts the fix-check Job of a restored pull request
After a stopped poll restores the ledger entry of a pull request with a due `fix_checks` step, the
next watch round SHALL evaluate that pull request without the failed-head backoff of the stopped
poll and SHALL start its `fix_checks` Job.

#### Scenario: Next round evaluates the pull request with no backoff entry
- **WHEN** the next round evaluates pull request A with the same failed check, a due `fix_checks`
  step, and no `next_read_at` backoff in the ledger
- **THEN** the round passes a `FixDue` entry for A to the fix-checks round and starts A's
  `fix_checks` unit

### Requirement: An uninterrupted watch poll keeps its ledger entries
When a watch poll completes without an exception, the row SHALL write the recorded verdict and
failed-head backoff of each evaluated pull request, with a 30-minute `next_read_at` for a failed
check and no `next_read_at` for a passed check.

#### Scenario: Poll completes with no stop signal
- **WHEN** the watch round evaluates pull requests with passed and failed checks and finishes
  without an exception
- **THEN** the written ledger holds `verdict: failed` with `next_read_at` 30 minutes ahead for the
  failed pull request and `verdict: ready` with no `next_read_at` for the passed pull request
