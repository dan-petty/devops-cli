# test-workspace-tripwire Specification

## Purpose

How the test session workspace isolation tripwire (`tests/support/workspace_tripwire.py`) detects unintended test mutations while exempting snapshot files rewritten or deleted during `pytest --snapshot-update`.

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
