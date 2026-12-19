## MODIFIED Requirements

### Requirement: Implement job outcome counter
The roadmap Service SHALL increment `devops_cli_service_implement_jobs_total` with the labels `repo`, `item_class` and `result` once for each runner Job that a round reports as an attempt. The `result` SHALL be the state of the Job (`succeeded`, `failed` or `gone`) when the report finds no failure class. When it finds one, the `result` SHALL be `evicted` for a pod that the kubelet evicted, `stopped` for a Job that ended Complete with a stop of its runner, and `failed` otherwise.

#### Scenario: A reported runner Job counts once
- **WHEN** A round reports a runner Job for repository `owner/repo` and item class `feat` that ended Complete with the result `drafted`.
- **THEN** The series `devops_cli_service_implement_jobs_total{repo="owner/repo",item_class="feat",result="succeeded"}` increases by one.

#### Scenario: A stop that the runner wrote before it exited 0
- **WHEN** A round of `example/app` reports a runner Job that ended Complete, and its item holds the stop with the class `parser`.
- **THEN** The series with `result` `stopped` increases by one, the series with `result` `failed` or `succeeded` does not change, the failures counter for `parser` and `example/app` increases by one, and a second round adds nothing.

#### Scenario: An evicted pod
- **WHEN** A round of `example/app` reports a runner Job whose pod the kubelet evicted.
- **THEN** The series with `result` `evicted` increases by one, the series with `result` `failed` does not change, and the failures counter counts the class once.

#### Scenario: An unschedulable pod
- **WHEN** The Service ended a Workflow whose pod stayed unschedulable for more than 10 minutes, and a round reports it.
- **THEN** The item records the failure class `unschedulable`, not `timeout`.

#### Scenario: A left-out Job that counts no attempt
- **WHEN** A round reports a first Job with the result `skipped` for an item.
- **THEN** No series of the counter changes.
