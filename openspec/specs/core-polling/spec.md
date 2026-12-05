# core-polling Specification

## Purpose

The poll helper and the delay stops of `devops_cli.core.polling` on tenacity, which read the clock seam, so that a test with the `clock` fixture moves each wait and each deadline and does not wait in real time.

## Requirements

### Requirement: A poll reads until the result is done
`poll(read, done, *, interval, timeout=None, attempts=None, on_timeout)` SHALL call `read` until `done(result)` is true, wait `interval` seconds on `clock.sleep` between two reads, and return the result. It SHALL end at the first bound that the caller gives: `attempts` reads, or `timeout` seconds since the call, checked after a read. At the end it SHALL return the value of `on_timeout(last_read)` or raise the error of `on_timeout`. It SHALL refuse a call with neither bound.

#### Scenario: A read that is done at once
- **WHEN** the first read is done
- **THEN** `poll` returns it, makes no second read and records no wait

#### Scenario: The timeout passes
- **WHEN** no read is done, `interval` is 2 s and `timeout` is 10 s under the fake clock
- **THEN** `poll` makes 6 reads, records 5 waits of 2 s and returns the value of `on_timeout` for the last read

#### Scenario: The attempts end the poll
- **WHEN** no read is done and `attempts` is 4
- **THEN** `poll` makes 4 reads and records 3 waits

#### Scenario: A read fails
- **WHEN** `read` raises an error
- **THEN** the error leaves `poll` with no wait and no call of `on_timeout`

#### Scenario: A poll without a bound
- **WHEN** `poll` is called with no `timeout` and no `attempts`
- **THEN** it raises a `ValidationError`

### Requirement: The delay stops read the clock seam
`StopBeforeDelay(budget, *, started=None)` SHALL stop a tenacity loop when `clock.monotonic() - started` plus the next wait is `budget` seconds or more. `StopAfterDelay(budget, *, started=None)` SHALL stop it when `clock.monotonic() - started` is `budget` seconds or more. With no `started`, each reads `clock.monotonic()` when it is built. Each SHALL read `clock.monotonic` through the module at each check.

#### Scenario: The next wait passes the budget
- **WHEN** a loop with `StopBeforeDelay(10.0)` and a wait of 4 s always retries under the fake clock
- **THEN** it makes 3 reads and records 2 waits of 4 s

#### Scenario: The budget has passed at a read
- **WHEN** a loop with `StopAfterDelay(10.0)` and a wait of 4 s always retries under the fake clock
- **THEN** it makes 4 reads and records 3 waits of 4 s

### Requirement: The clock seam is read by attribute and by the deadline rule
The ast-grep rule `clock-seam-by-attribute` SHALL fail a from-import of `devops_cli.core.clock` in `src/`. The rule `clock-seam-deadline` SHALL fail a `while` loop in `src/` that reads `time.monotonic()` and calls `clock.sleep`, `time.sleep` or `sleep`, and each call of `stop_after_delay` or `stop_before_delay`. A loop that another change still has to move SHALL carry the comment `# ast-grep-ignore: clock-seam-deadline`.

#### Scenario: A rule test
- **WHEN** `uv run --no-sync ast-grep test --skip-snapshot-tests` runs
- **THEN** the valid cases of both rules pass the rule and the invalid cases fail it

#### Scenario: The scan of src
- **WHEN** `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src` runs
- **THEN** it exits 0 and the only suppressions of `clock-seam-deadline` are the four comment lines of the loops that other changes own
