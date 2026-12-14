## Purpose

How a red required check `Tests & Coverage` is repaired: the log of its push run names the failing test, the change adds the regression test that fails before the repair and passes after it, and the repair keeps the shards, the step limits and the coverage floor as they are.

## ADDED Requirements

### Requirement: The repair names the failing test from the log of the push run

The repair of a red `Tests & Coverage` SHALL read the log of the push run of `main` at the failing commit with `devops gh run view <run_id> --log-failed`, and SHALL name the failing test or the failed step in one comment on the item. The six shards, the step limit of 17 minutes, the job limit of 20 minutes and `fail_under` of `pyproject.toml` SHALL stay as they are.

#### Scenario: The log names a failed test

- **WHEN** the log of the push run holds `FAILED <path>::<test>`
- **THEN** the comment names the run, that test and the class `test`, and the repair changes that test module

#### Scenario: A shard ended at its step limit

- **WHEN** the log holds no `FAILED` line and a shard step ended at its limit
- **THEN** the comment names that step and the class `shard-limit`, and the repair changes the record `tests/module_durations.json`

#### Scenario: The coverage floor fails

- **WHEN** the step that runs `coverage report` failed with the combined data under `fail_under`
- **THEN** the comment names the class `coverage-floor` and the source file that the report names as uncovered, and the repair adds the test that covers it

### Requirement: The full suite passes

The tree of the change SHALL pass the whole suite.

#### Scenario: The full suite on the fixed tree

- **WHEN** `uv run pytest` runs on the tree of the change
- **THEN** pytest exits 0

### Requirement: The regression test fails before the repair

The change SHALL add the regression test in the module that the log names, and that test SHALL fail on the tree before the repair. The repair SHALL NOT retry, skip or deselect the test.

#### Scenario: Twenty runs before the repair

- **WHEN** the new test runs 20 times on the tree before the repair, each run with another order
- **THEN** at least one run fails, and the failure names the new test

### Requirement: The regression test passes after the repair

The regression test that the change adds SHALL pass on the tree after the repair, in every run.

#### Scenario: Twenty runs after the repair

- **WHEN** the new test runs 20 times after the repair, each run with another order
- **THEN** no run fails

### Requirement: The required check passes on the pull request

The check `Tests & Coverage` SHALL conclude `success` on the pull request that closes the item.

#### Scenario: The check on the pull request

- **WHEN** the check `Tests & Coverage` runs on the pull request of the change
- **THEN** the check concludes `success`
