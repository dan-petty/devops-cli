# ci-service-image-tests Specification

## Purpose
The in-image suite proves that the tests pass in the Python and the OS of the Service image. It runs where an image input changes, and daily for all other changes, so that a push to a pull request does not wait for it.

## Requirements

### Requirement: The in-image suite runs nightly and on image pull requests
The Service Image Tests workflow SHALL run on the daily schedule, on a manual run, and on a pull request that changes `Dockerfile`, `.dockerignore`, `pyproject.toml`, `uv.lock`, `package.json`, `package-lock.json`, `.devcontainer/Dockerfile`, `src/**`, `tests/support/**`, `**/conftest.py`, or the workflow file. It SHALL NOT list `src/devops_cli/tools_lock/**`.

#### Scenario: A pull request changes only src
- **WHEN** a pull request changes files under `src/`, `tests/support/`, or a `conftest.py`
- **THEN** GitHub triggers the Service Image Tests workflow for it

#### Scenario: A pull request changes an image input
- **WHEN** a pull request changes `uv.lock`
- **THEN** the six Service Image Tests shards run the suite inside the built `service-test` image

#### Scenario: A pull request changes the root npm lockfile
- **WHEN** a pull request changes `package-lock.json`, from which the `openspec` stage of `Dockerfile` installs the OpenSpec of the Service image
- **THEN** the six Service Image Tests shards run the suite inside the built `service-test` image

#### Scenario: A pull request changes the source of the test tools
- **WHEN** a pull request changes `.devcontainer/Dockerfile` or `Dockerfile` (`devtools` stage)
- **THEN** the six Service Image Tests shards run the suite inside the built `service-test` image

#### Scenario: The daily run
- **WHEN** the daily schedule fires
- **THEN** the six shards run the suite inside the `service-test` stage built from `main`

#### Scenario: The schedule trigger is removed
- **WHEN** the workflow has no `schedule` trigger
- **THEN** the architectural invariant test fails

### Requirement: The shards load one build of the Service image
The Service Image Tests workflow SHALL build the `service-test` stage once per run in a job that the shards need, and SHALL pass it to them as an artifact. Each shard SHALL load that image, SHALL run without post-load dependency installs or `PYTHONPATH` injection, SHALL have no build step, and SHALL print its 10 slowest tests, the reason for each skip and the ID of each failed and error test.

#### Scenario: A run of the workflow
- **WHEN** the workflow runs
- **THEN** one job builds the `service-test` stage, and each of the six shards loads the image of that job

#### Scenario: A shard builds the image again
- **WHEN** a shard job has a `docker/build-push-action` step
- **THEN** the architectural invariant test fails

#### Scenario: A shard test fails
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/ci.yml`
- **THEN** it gives pytest `-rfEs`, so the summary names each failed and error test and gives the reason of each skip

### Requirement: The service image suite has a bound inside the job limit
Any `timeout --kill-after=30` wrapper in `service-image-test.yml` MUST use a timeout of 780 s or less, strictly inside the 840 s step limit and the 20-minute job limit.

#### Scenario: A hung suite in the image
- **WHEN** the suite container or copy wrapper reaches its bound
- **THEN** the bounded wrapper (`<= 780` s) or step limit stops it cleanly inside the 20-minute job limit

#### Scenario: Copy wrapper timeout value
- **WHEN** `service-image-test.yml` uses a `timeout --kill-after=30` wrapper
- **THEN** its timeout value is 780 or less

### Requirement: Service test stage installs dev dependencies and test tools from devtools
`Dockerfile` SHALL define a `service-test` stage `FROM service` that installs `/lock/dev.txt` into `/app/.venv` with `uv pip install --require-hashes --no-deps` and copies `promtool` and `kubectl` from the `devtools` stage, while the shipped `service` stage keeps no pytest and `.github/workflows/publish.yml` never builds `service-test`.

#### Scenario: Isolated python finds pytest in service-test stage
- **WHEN** `/app/.venv/bin/python -I -c 'import pytest'` runs in the `service-test` image
- **THEN** it exits 0 without `PYTHONPATH`
