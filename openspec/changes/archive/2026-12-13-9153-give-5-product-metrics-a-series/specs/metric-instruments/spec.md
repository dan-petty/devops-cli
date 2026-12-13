# Spec Delta

## ADDED Requirements

### Requirement: Brain task run counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_task_runs_total` for each task and result pair that the code of its task records, before the first task runs.

#### Scenario: A daily run starts its run counter
- **WHEN** a test primes the brain task series for the `daily` command at a known time and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_task_runs_total` sample with the value 0 for each of the 17 pairs that the code records: `repair` with `ok`, `stopped`, `tempfail` and `off`; `consolidate` and `evaluate` with `ok`, `partial`, `tempfail` and `off`; `daily` with `ok`, `partial`, `stopped`, `tempfail` and `off`; and no sample for another pair

### Requirement: Brain task last success starts at the process start
`devops roadmap brain` SHALL set `devops_cli_brain_task_last_success_timestamp_seconds` to the process start time for each task that its command runs, before the first task runs.

#### Scenario: No task has succeeded
- **WHEN** a test primes the brain task series at a known time and reads the exporter
- **THEN** each `devops_cli_brain_task_last_success_timestamp_seconds` sample is within 5 seconds of that time and is not 0

#### Scenario: Valkey is not reachable at the start
- **WHEN** a test runs `devops roadmap brain daily` and the Valkey tiers do not open
- **THEN** the command exits 75, the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task, and holds no `devops_cli_brain_task_last_success_timestamp_seconds` sample

#### Scenario: A task raises an error
- **WHEN** a test runs a brain task that raises an error after the Valkey tiers open
- **THEN** the error ends the command and the exporter holds one `devops_cli_brain_task_runs_total` sample with the result `tempfail` and the value 1 for the task

### Requirement: Brain undurable entries starts at zero
`devops roadmap brain repair` and `devops roadmap brain daily` SHALL set `devops_cli_brain_undurable_entries` to 0 for the repository of the command, before the first task runs.

#### Scenario: No undurable entry
- **WHEN** a test primes the brain task series for `example/app` and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_undurable_entries` sample with the value 0 for `example/app`

### Requirement: Person cause inflow counter starts at zero
The premise step in mode `on` and the watch row SHALL create a zero child of `devops_cli_roadmap_person_cause_inflow_total` for the repository and the cause that each can emit, before the first item.

#### Scenario: A premise round in mode on starts its inflow series
- **WHEN** a test runs a premise round in mode `on` for `example/app` and reads the exporter
- **THEN** the first `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app` and `premise_reject` has the value 0

#### Scenario: A premise round in mode plan creates no series
- **WHEN** a test runs a premise round in mode `plan` for `example/app` and reads the exporter
- **THEN** the exporter holds no `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app`

#### Scenario: A watch round starts its inflow series
- **WHEN** a test runs a watch round for `example/app` and reads the exporter
- **THEN** the first `devops_cli_roadmap_person_cause_inflow_total` sample for `example/app` and `watch_cycles` has the value 0

### Requirement: The last success gauge description names the process start time
The description of `devops_cli_brain_task_last_success_timestamp_seconds` in `INSTRUMENTS` SHALL say that the gauge holds the process start time until the first successful run of the task.

#### Scenario: The description is true
- **WHEN** a test reads the description of `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS`
- **THEN** the text names the process start time and the first successful run
