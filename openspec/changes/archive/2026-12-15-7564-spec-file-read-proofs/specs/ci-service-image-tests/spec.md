## MODIFIED Requirements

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
