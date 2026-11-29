## ADDED Requirements

### Requirement: Empty gate module detection
`empty_gate_modules` in `devops_cli.ci.gate_runner` SHALL return the names of gate modules whose collected case sequence is empty, and `tests/gate/runner.py` `main` SHALL write each empty module name to standard error and exit non-zero while exiting zero when every module supplies at least one passing case.

#### Scenario: Empty and non-empty gate modules
- **WHEN** `main` runs on a gate package holding an empty module and a passing module
- **THEN** `main` exits non-zero and writes the empty module name to standard error

#### Scenario: All modules supply cases
- **WHEN** `main` runs on a gate package where every module supplies a passing case
- **THEN** `main` exits zero with no empty module on standard error

### Requirement: Shared gate runner harness in Fail-to-Pass
`fail_to_pass` SHALL treat `tests/gate/runner.py` as shared harness rather than an unowned `tests/gate/` module, and SHALL NOT refuse a change to `tests/gate/runner.py`.

#### Scenario: A change to tests/gate/runner.py
- **WHEN** a Fail-to-Pass report checks a branch changing `tests/gate/runner.py`
- **THEN** `gate_modules` contains no refused replay for `tests/gate/runner.py`
