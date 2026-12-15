## MODIFIED Requirements

### Requirement: The workflow runs the test row in shards
The workflow `ci.yml` SHALL run the job `test-shard` as a matrix over the shards, with names of the form `Tests & Coverage (shard <n> of <total>)`. Each shard SHALL run `make test SHARD=<n> SHARDS=<total>` and SHALL upload `.data/.coverage` as an artifact.

#### Scenario: The shard job is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/ci.yml`
- **THEN** it has a matrix of shards, a name of the form above and a step that passes its shard and the total to `make test`

### Requirement: The job Tests & Coverage aggregates the shards
The job `test`, named `Tests & Coverage`, SHALL wait for the shards, SHALL run when no job was cancelled, and SHALL fail when a shard did not succeed. It SHALL combine the downloaded data with `coverage combine` and run `coverage report`, which applies `fail_under` of `pyproject.toml`. The names `Static Analysis`, `Tests & Coverage` and `Semantic PR title` SHALL stay the names of the required checks.

#### Scenario: The aggregate job is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/ci.yml`
- **THEN** it has the name `Tests & Coverage`, needs `test-shard`, and no other job needs it

#### Scenario: A shard fails
- **WHEN** one shard ends with a failure
- **THEN** the job `Tests & Coverage` runs and ends with a failure, and does not end skipped

#### Scenario: Coverage under the floor
- **WHEN** the combined data covers less than `fail_under`
- **THEN** the step that runs `coverage report` fails

### Requirement: A shard reports the time of each test and the reason of each skip
The command of a shard SHALL hold `-rfEs` and `--junitxml=.data/junit.xml`, so that its log gives the reason of each skip and still names the failed and error tests, and the report holds each test of the shard with its time. The job `test-shard` of `ci.yml` SHALL upload the report in the artifact that holds `.data/.coverage`.

#### Scenario: A shard runs a pass, a skip and a failure
- **WHEN** the report options of the command of shard 2 of 4 run on a suite with one pass, one skip and one failure
- **THEN** the report holds the three tests, and the summary gives the reason of the skip and names the failed test

#### Scenario: The upload step is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/ci.yml`
- **THEN** its paths are the `data_file` of `[tool.coverage.run]` in `pyproject.toml` and the report path of the shard command
