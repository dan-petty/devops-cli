# roadmap-job-grades Specification Delta

## MODIFIED Requirements

### Requirement: Persistent per-item attempt counter across unit checkouts and row retries
The roadmap checkout store SHALL persist `<job>.attempts` for `refine`, `alternatives`, `stage`, `implement`, and `intake`, increment it on each checkout, reset it to `"0"` on a success result, and emit `attempt` on checked-out result lines while omitting `attempt` for person-started runs. The result `changed` SHALL take the increment of its checkout back.

#### Scenario: Checkout increments attempts and success resets the counter
- **WHEN** a roadmap job checks out an item twice and completes with a success result on the second checkout
- **THEN** `<job>.attempts` records `"1"` then `"2"`, resets to `"0"` on check-in, and logs `attempt=2` on the result line

#### Scenario: A write that the store refuses is no attempt
- **WHEN** `<job>.attempts` is `"2"`, a unit checks the item out, and the store refuses its end write because the item changed
- **THEN** `<job>.attempts` records `"3"` and then `"2"`, and the unit logs no result line

#### Scenario: Row retries emit dedicated first-pass attempt fields
- **WHEN** `fix_checks` or `fix_conflict` logs a reported job result
- **THEN** the log record carries `attempt` and `fix_checks_attempt` or `fix_conflict_attempt`, and `FIRST_PASS` grades against the row-specific attempt field
