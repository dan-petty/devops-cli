# test-sys-path-guard Specification

## Purpose

How the sys.path guard of the test harness (`tests/support/sys_path_guard.py`) fails a test that leaves `sys.path` changed, so a leak fails the test that made it and not a later test on the same xdist worker.

## Requirements

### Requirement: An added sys.path entry fails the test
The sys.path guard SHALL fail a test at teardown when the test leaves an entry on `sys.path` that was not there before its setup.

#### Scenario: A test adds an entry
- **WHEN** a `pytester` session with the guard runs a test that puts `/example/leaked` on `sys.path` and does not take it off
- **THEN** the session reports an error at the teardown of the test, and the message names `/example/leaked` as an added entry

### Requirement: A removed sys.path entry fails the test
The sys.path guard SHALL fail a test at teardown when the test takes an entry off `sys.path` and does not put it back.

#### Scenario: A test takes an entry off
- **WHEN** a `pytester` session with the guard runs a test that takes the last entry off `sys.path`
- **THEN** the session reports an error at the teardown of the test, and the message names the entry as a removed entry

### Requirement: The guard restores the path
The sys.path guard SHALL restore `sys.path` to its value before the setup of the test when it reports a change.

#### Scenario: A later test gets the path of the run
- **WHEN** a `pytester` session with the guard runs a test that leaks an entry and then a test that asserts that the entry is not on `sys.path`
- **THEN** the second test passes

### Requirement: The guard compares after monkeypatch restores the path
The sys.path guard SHALL compare `sys.path` after each fixture finalizer of the test has run, so a change that `monkeypatch` restores does not fail the test, also when an autouse fixture made the change.

#### Scenario: A test changes the path through monkeypatch
- **WHEN** a `pytester` session with the guard runs a test that calls `monkeypatch.syspath_prepend`
- **THEN** the test passes

#### Scenario: An autouse fixture changes the path through monkeypatch
- **WHEN** a `pytester` session with the guard runs a test whose autouse fixture calls `monkeypatch.syspath_prepend`
- **THEN** the test passes
