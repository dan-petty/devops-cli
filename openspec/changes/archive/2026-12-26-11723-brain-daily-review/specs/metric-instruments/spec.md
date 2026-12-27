## MODIFIED Requirements

### Requirement: Brain task run counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_task_runs_total` for each task and result pair that the code of its task records, before the first task runs.

#### Scenario: A daily run starts its run counter
- **WHEN** a test primes the brain task series for the `daily` command at a known time and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_task_runs_total` sample with the value 0 for each of the 30 pairs that the code records: `repair` with `ok`, `stopped`, `tempfail`, `off` and `planned`; `proposals` with `ok`, `tempfail`, `off` and `planned`; `consolidate`, `evaluate` and `review` with `ok`, `partial`, `tempfail`, `off` and `planned`; `daily` with `ok`, `partial`, `stopped`, `tempfail`, `off` and `planned`; and no sample for another pair

## ADDED Requirements

### Requirement: Brain review counter
`devops_cli_brain_review_total` SHALL be a counter with the attributes `class` and `verdict`, declared in `INSTRUMENTS`. It SHALL count each case that the brain review judged: class `approval` with `approve`, `publish`, `refuse` or `none`, and class `pair` with `distinct`, `conflict`, `supersede` or `none`. The verdict `none` SHALL be a case with no valid reply. `devops roadmap brain` SHALL create a zero child of each pair before the first task runs.

#### Scenario: A daily command starts the counter
- **WHEN** a test primes the brain task series for the `daily` command and reads the exporter
- **THEN** the exporter holds a `devops_cli_brain_review_total` sample with the value 0 for each of the 8 pairs, and no sample for another pair
