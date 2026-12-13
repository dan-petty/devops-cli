# Spec Delta

## ADDED Requirements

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
