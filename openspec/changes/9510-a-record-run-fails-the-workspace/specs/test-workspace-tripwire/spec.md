# Spec Delta

## ADDED Requirements

### Requirement: A record run skips a changed fixture

The workspace tripwire SHALL NOT report a tracked file under `tests/fixtures/` as modified or
deleted when the session started a test with the `record` mark.

#### Scenario: A record test writes a fixture

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file under
  `tests/fixtures/`, changes that file, and sets `record_run=True`
- **THEN** the returned list is empty for that fixture path

#### Scenario: A record test removes a fixture

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file under
  `tests/fixtures/`, removes that file, and sets `record_run=True`
- **THEN** the returned list is empty for that fixture path

### Requirement: A record run still fails another tracked file

The workspace tripwire SHALL report a tracked file outside `tests/fixtures/` as modified when the
session started a test with the `record` mark.

#### Scenario: A record test writes a source file

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file outside
  `tests/fixtures/`, changes that file, and sets `record_run=True`
- **THEN** the returned list contains that path with `(modified by tests)`

### Requirement: A normal run fails a changed fixture

The workspace tripwire SHALL report a tracked fixture as modified when the session started no test
with the `record` mark.

#### Scenario: A normal test writes a fixture

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file under
  `tests/fixtures/`, changes that file, and sets `record_run=False`
- **THEN** the returned list contains that fixture path with `(modified by tests)`

### Requirement: A record session passes when only a fixture changed

The workspace tripwire SHALL leave the session exit status unchanged and report no failure when a
`record` test started in the session and the only tracked change is under `tests/fixtures/`.

#### Scenario: Session finish after a record test

- **WHEN** the workspace tripwire finishes a session in which a test with the `record` mark started,
  and the only tracked change is under `tests/fixtures/`
- **THEN** `session.config._tripwire_failures` is empty and the session exit status stays 0

#### Scenario: A record test writes a fixture under xdist

- **WHEN** a `pytester` run with an xdist worker runs a `record` test that rewrites a committed
  fixture file under `tests/fixtures/`
- **THEN** the run exits 0 and the output has no `TRIPWIRE FAILURE` line
