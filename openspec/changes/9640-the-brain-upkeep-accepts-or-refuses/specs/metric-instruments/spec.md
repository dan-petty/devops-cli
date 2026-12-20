## MODIFIED Requirements

### Requirement: Brain task run counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_task_runs_total` for each task and result pair that the code of its task records, before the first task runs.

#### Scenario: A daily run starts its run counter
- **WHEN** a test primes the brain task series for the `daily` command at a known time and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_task_runs_total` sample with the value 0 for each of the 25 pairs that the code records: `repair` with `ok`, `stopped`, `tempfail`, `off` and `planned`; `proposals` with `ok`, `tempfail`, `off` and `planned`; `consolidate` and `evaluate` with `ok`, `partial`, `tempfail`, `off` and `planned`; `daily` with `ok`, `partial`, `stopped`, `tempfail`, `off` and `planned`; and no sample for another pair

### Requirement: Brain task last success starts at the process start
`devops roadmap brain` SHALL set `devops_cli_brain_task_last_success_timestamp_seconds` to the process start time for each task that its command runs, before the first task runs. A task that ends with result `planned` SHALL set its last success sample to the run time.

#### Scenario: No task has succeeded
- **WHEN** a test primes the brain task series at a known time and reads the exporter
- **THEN** each `devops_cli_brain_task_last_success_timestamp_seconds` sample is within 5 seconds of that time and is not 0

#### Scenario: A plan run sets the last success sample
- **WHEN** a test calls `brain_upkeep.run_daily` with mode `plan` at a known time
- **THEN** each task of the run has a last success sample within 5 seconds of that time

#### Scenario: Valkey is not reachable at the start
- **WHEN** a test runs `devops roadmap brain daily` and the Valkey tiers do not open
- **THEN** the command exits 75, the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task, and holds no `devops_cli_brain_task_last_success_timestamp_seconds` sample

#### Scenario: A task raises an error
- **WHEN** a test runs a brain task that raises an error after the Valkey tiers open
- **THEN** the error ends the command and the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task

## ADDED Requirements

### Requirement: Brain proposal decisions counter
`devops_cli_brain_proposals_total` SHALL be a counter with an `outcome` attribute, declared in `INSTRUMENTS`, and SHALL count each proposal decision in mode `on` and each planned decision in mode `plan` under the outcomes `accepted`, `refused_no_source`, `refused_gate`, `refused_cap`, `planned_accept`, `planned_refuse` and `planned_refused_cap`.

#### Scenario: A plan run counts its planned decisions
- **WHEN** a test calls `brain_upkeep.run_daily` with mode `plan` over one sourced and one unsourced pending proposal and reads the exporter
- **THEN** `devops_cli_brain_proposals_total` holds outcome `planned_accept` with value 1 and outcome `planned_refuse` with value 1, and adds no `refused_cap` sample

#### Scenario: A cap refusal counts in on mode
- **WHEN** `accept_proposals` refuses a pending proposal at its cap in mode `on`
- **THEN** `devops_cli_brain_proposals_total` holds outcome `refused_cap` with value 1
