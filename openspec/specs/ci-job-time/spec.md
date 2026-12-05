# ci-job-time Specification

## Purpose
How `check_job_time` in `devops_cli.roadmap.stage.stage_time` finds out whether a CI job, by default the test job, still averages less than five minutes, with one minute of tolerance, over its last runs on `main`, or over its last pull request runs for a job that no push starts, so that AGENTS.md rule 5 is checked on the history of the runner and not on the one run of a pull request.

## Requirements

### Requirement: The test jobs skip the bytecode compile
`setup-toolchain` SHALL take a `compile-bytecode` input with the default `true`, and the `test-shard`, `changed-tests`, `job-time` and Service Image Tests jobs SHALL pass `false`.

#### Scenario: A test job synchronizes dependencies
- **WHEN** the `test-shard` job runs `setup-toolchain` with `compile-bytecode: "false"`
- **THEN** `uv sync` runs without `--compile-bytecode`

#### Scenario: A job that keeps the compile
- **WHEN** a job calls `setup-toolchain` with no `compile-bytecode`
- **THEN** `uv sync` runs with `--compile-bytecode`
