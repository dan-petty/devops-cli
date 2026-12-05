## ADDED Requirements

### Requirement: The target make test runs one shard of the suite
The target `make test` SHALL take the variables `SHARD` and `SHARDS`, whole numbers of at least 1 that default to 1. With `SHARDS` above 1, the pytest command SHALL hold `--cov=src` and the paths of the test modules of shard `SHARD`. It SHALL hold none of `--splits`, `--group` and `--splitting-algorithm`. With `SHARDS` at 1, the command SHALL be that of an unsharded run.

#### Scenario: Shard two of four
- **WHEN** the user runs `make -n test SHARD=2 SHARDS=4`
- **THEN** the planned command holds the paths of the test modules of shard 2 and holds none of `--splits`, `--group` and `--splitting-algorithm`

#### Scenario: No shard
- **WHEN** the user runs `make -n test`
- **THEN** the planned command holds none of `--splits`, `--group` and `--cov-fail-under=0`, and holds `--cov-report=term-missing`

## MODIFIED Requirements

### Requirement: The workflow runs the test row in shards
The workflow `ci.yml` SHALL run the job `test-shard` as a matrix over the shards, with names of the form `Tests & Coverage (shard <n> of <total>)`. Each shard SHALL run `make test SHARD=<n> SHARDS=<total>` and SHALL upload `.data/.coverage` as an artifact.

#### Scenario: The shard job is read
- **WHEN** the job `test-shard` of `ci.yml` is read
- **THEN** it has a matrix of shards, a name of the form above and a step that passes its shard and the total to `make test`

### Requirement: A plan-only pull request runs the invariant tests in one shard
When a pull request only adds files of active change folders, shard 1 SHALL run `uv run pytest -n 4 tests/invariants`, no shard SHALL run the gate step or upload coverage data, and the job `Tests & Coverage` SHALL run no download and no coverage step, so that the required check reports success.

#### Scenario: A plan-only pull request
- **WHEN** the filter step reports `outside_plan` as `false`
- **THEN** only shard 1 runs the invariant tests, and the aggregate job skips its checkout, download, combine and changed-line coverage steps

### Requirement: The record is written from the shard reports of CI
`devops test durations` SHALL read the last 20 push runs of `ci.yml` on `main` where `Tests & Coverage` ran to an end. It SHALL download their `coverage-shard-*` artifacts with `gh run download` and read the time of each test from the JUnit XML reports. It SHALL write the mean seconds of each module of the tree over the runs that ran it to `tests/module_durations.json`, in tenths of a second.

#### Scenario: Two runs with reports and one without
- **WHEN** run 2 holds two shard reports, run 1 one report, and run 3 only an expired shard artifact, and the user runs `devops test durations --runs 3`
- **THEN** gh downloads the artifacts of runs 2 and 1 only, and the record holds the mean of each module over the runs that ran it

### Requirement: No record without a report
When no run read holds a shard artifact that GitHub still keeps, `devops test durations` SHALL exit 1 and write no record. A dry run SHALL list its requests and the download, and make none.

#### Scenario: No run holds a report
- **WHEN** the shard artifacts of every run read are expired
- **THEN** the command exits 1, writes no record and downloads nothing

#### Scenario: Dry run
- **WHEN** the user runs `devops test durations --dry-run`
- **THEN** the plan names the listing of runs, the jobs and artifacts of each run and the download, and no request is made

### Requirement: CI test row runs six balanced shards
`.github/workflows/ci.yml` (`test-shard`), `docs/TESTING.md`, and `docs/SDLC.md` SHALL configure and document six test shards (`shard: [1, 2, 3, 4, 5, 6]`), weighted by `tests/module_durations.json`, and `shard_test_files` SHALL partition every module of `tests/` into six non-empty shards.

#### Scenario: Six shards cover every test module once and workflow checks pass
- **WHEN** `uv run pytest -n 4 tests/commands/test_ci_shard.py` runs `test_the_shards_cover_every_test_module_once[6]`, `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files && uv run pre-commit run docs-check --hook-stage manual --all-files` validates `.github/workflows/ci.yml` and docs, and `uv run devops test durations` refreshes `tests/module_durations.json`
- **THEN** all six shards are non-empty and disjoint, `actionlint`, `zizmor`, and `docs` exit 0, and `tests/module_durations.json` holds current timings from the last 20 `main` runs

## REMOVED Requirements

### Requirement: The test row runs one shard of the suite
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The target make test runs one shard of the suite".

### Requirement: A sharded run reads and writes no cached verdict
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: One repeat run starts alone
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.
