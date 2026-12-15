# Delta Specification: git-sync

## ADDED Requirements

### Requirement: Verbose per-clone timing
`devops repos sync --verbose` SHALL print the run elapsed time and each clone label with its total, fetch, pull, and push step times through `format_duration` using `devops_cli.core.clock.monotonic`, in input order. Without `--verbose`, the summary SHALL omit step times.

#### Scenario: Verbose sync prints per-clone and step times in input order
- **WHEN** `devops repos sync --verbose` runs over two clones with a fixed `clock.monotonic` sequence
- **THEN** the output prints the clones in input order with their total, fetch, pull, and push times formatted through `format_duration`, plus a `Total:` run time

#### Scenario: Default sync omits step times
- **WHEN** `devops repos sync` runs without `--verbose`
- **THEN** the output holds each clone line and contains no `fetch=`, `pull=`, or `push=` step times

### Requirement: Bounded parallel clone synchronization
`devops repos sync` SHALL run clones concurrently in a bounded pool of at most four workers while keeping each clone's steps sequential, printing output in input order, and making no per-branch git calls.

#### Scenario: Clones run concurrently up to four workers in input order
- **WHEN** `devops repos sync` runs across four or more clones
- **THEN** at least two and at most four clones run concurrently and the printed summary matches the input order

#### Scenario: Failed clone is isolated during parallel sync
- **WHEN** one clone fails to fetch during a parallel `devops repos sync`
- **THEN** the failed clone is reported in its input-order slot, the remaining clones finish, and the command exits 1
