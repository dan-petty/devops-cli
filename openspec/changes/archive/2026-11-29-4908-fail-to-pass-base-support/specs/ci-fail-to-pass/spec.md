# ci-fail-to-pass Specification

## ADDED Requirements

### Requirement: A changed support file takes the base version
The replay SHALL write the base version of each changed file under `tests/` that is neither a `tests/**/test_*.py` module nor a module directly under `tests/gate/<row>_checks/`, when the base holds that path.

#### Scenario: Changed support module and tests conftest
- **WHEN** the changed files hold `src/devops_cli/ci/fail_to_pass.py`, `tests/support/base_replay.py`, and `tests/conftest.py`, and the base holds both `tests/` paths
- **THEN** the base worktree holds the base versions of `tests/support/base_replay.py` and `tests/conftest.py` when pytest starts

### Requirement: Changed test, gate check, added support, and deleted support files keep expected versions
The replay SHALL keep the head version of each changed `tests/**/test_*.py` module, each changed module directly under `tests/gate/<row>_checks/` other than `__init__.py`, and each changed file under `tests/` absent from the base, and SHALL leave the base version of each file under `tests/` that the head deletes.

#### Scenario: Mixed changed test, added helper, and deleted helper
- **WHEN** the head changes `tests/ci/test_fail_to_pass.py`, adds `tests/support/new_helper.py`, and deletes `tests/support/old_helper.py`
- **THEN** the base worktree holds head versions of `tests/ci/test_fail_to_pass.py` and `tests/support/new_helper.py`, and retains the base version of `tests/support/old_helper.py`

### Requirement: The dry run lists the base support file reads
`devops ci fail-to-pass --dry-run` SHALL list each git read (`ls-tree` and `cat-file`) of the base version of a changed support file and SHALL start no process.

#### Scenario: A dry run of a support file fix
- **WHEN** `uv run devops ci fail-to-pass --dry-run` runs
- **THEN** the plan lists git `ls-tree` and `cat-file` requests for `<changed support file>` and `process_fake` records no call

### Requirement: The contributing guide states the base support file rule
`CONTRIBUTING.md` SHALL state that the replay writes the base version of each changed support file under `tests/` (such as `tests/conftest.py` or `tests/support/` modules) while keeping the head version of changed test modules and gate check modules, and that a new helper imported on base belongs in a new support file or the changed test file.

#### Scenario: Contributing guide documents base support replay
- **WHEN** the fail-to-pass section of `CONTRIBUTING.md` is read
- **THEN** it states that changed `tests/conftest.py` and `tests/support/` modules replay at their base version and new helpers go in a new file or the changed test file
