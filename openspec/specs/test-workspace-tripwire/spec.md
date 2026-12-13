# test-workspace-tripwire Specification

## Purpose

How the test session workspace isolation tripwire (`tests/support/workspace_tripwire.py`) detects unintended test mutations while exempting snapshot files rewritten or deleted during `pytest --snapshot-update` and the tracked fixtures that a run with a `record` test writes.

## Requirements

### Requirement: Snapshot update skips a changed snapshot file
The workspace tripwire SHALL NOT report a changed tracked file under the configured snapshot directory when syrupy's `update_snapshots` option is true.

#### Scenario: Snapshot update rewrites one snapshot
- **WHEN** a `pytester` run of a test that rewrites a committed snapshot file starts with `--snapshot-update`
- **THEN** the output has no `TRIPWIRE FAILURE` line for that snapshot file

### Requirement: Snapshot update skips a deleted snapshot file
The workspace tripwire SHALL NOT report a deleted tracked file under the configured snapshot directory when syrupy's `update_snapshots` option is true.

#### Scenario: Snapshot update removes an unused snapshot
- **WHEN** a `pytester` run starts with `--snapshot-update` and syrupy removes a committed snapshot file that no test uses
- **THEN** the output has no `TRIPWIRE FAILURE` line for that snapshot file

### Requirement: Other tracked files still fail
The workspace tripwire SHALL report a changed tracked file outside the configured snapshot directory when syrupy's `update_snapshots` option is true.

#### Scenario: Snapshot update changes a source file
- **WHEN** a `pytester` run of a test that writes to a committed source file starts with `--snapshot-update`
- **THEN** the output has a `TRIPWIRE FAILURE` line that names the source file with `(modified by tests)`

### Requirement: Snapshot file fails without the option
The workspace tripwire SHALL report a changed tracked file under the configured snapshot directory when syrupy's `update_snapshots` option is false.

#### Scenario: A normal run rewrites a snapshot
- **WHEN** a `pytester` run of a test that rewrites a committed snapshot file starts without `--snapshot-update`
- **THEN** the output has a `TRIPWIRE FAILURE` line that names the snapshot file with `(modified by tests)`

### Requirement: Record run skips fixture writes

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

### Requirement: Record run still fails another tracked file

The workspace tripwire SHALL report a tracked file outside `tests/fixtures/` as modified when the
session started a test with the `record` mark.

#### Scenario: A record test writes a source file

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file outside
  `tests/fixtures/`, changes that file, and sets `record_run=True`
- **THEN** the returned list contains that path with `(modified by tests)`

### Requirement: Normal run fails a changed fixture

The workspace tripwire SHALL report a tracked fixture as modified when the session started no test
with the `record` mark.

#### Scenario: A normal test writes a fixture

- **WHEN** a test calls `check_tracked_diff` with a snapshot of a tracked file under
  `tests/fixtures/`, changes that file, and sets `record_run=False`
- **THEN** the returned list contains that fixture path with `(modified by tests)`

### Requirement: Session finish clears a record fixture write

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

### Requirement: Documentation names the record loopback exception

`docs/TESTING.md` SHALL state in the network block and in the `Exists today` line that a `record`
test reaches each loopback port, that a host which is not loopback stays refused, and that the
invariant test
`tests/invariants/test_hermetic_floor.py::test_a_record_test_reaches_a_loopback_port_that_no_socket_of_the_run_binds`
holds the rule.

#### Scenario: Both places name the record loopback exception

- **WHEN** a reader checks the network block and the `Exists today` line of `docs/TESTING.md`
- **THEN** both texts contain the record clause and name the invariant test of this requirement

### Requirement: Kubernetes README gates the sentinel write

`k8s/README.md` SHALL state at the `--init-sentinel` mention that the sentinel write needs the owner
gate.

#### Scenario: The init-sentinel line names the owner gate

- **WHEN** a reader checks the `--init-sentinel` mention of `k8s/README.md`
- **THEN** the text states that the command writes the sentinel only after the owner names the write

### Requirement: ACL contract docstring names the start gate

The module docstring of `tests/valkey/test_roadmap_state_acl_contract.py` SHALL state that router
writes and reads the sentinel, that the start gate of the Service reads it, and that sweep reads it
as a stage or runner Job does at `require_sentinel`.

#### Scenario: The docstring matches ADR 0068

- **WHEN** a reader checks the module docstring of `tests/valkey/test_roadmap_state_acl_contract.py`
- **THEN** the docstring contains `router writes and reads the sentinel`, names the start gate, and
  does not contain `release gate`
