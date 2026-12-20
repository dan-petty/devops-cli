## MODIFIED Requirements

### Requirement: Project brain Prometheus alert group and runbook rows
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `project-brain` with `BrainTaskLate`, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, and `BrainCapRefusals`, verified by `tests/fixtures/prometheus_rules/project_brain_tests.yaml` and documented in `k8s/README.md`.

#### Scenario: Alert rules and runbook table validate cleanly
- **WHEN** `pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** all alerting table, case-budget, and promtool rule checks pass for all five project brain alerts and the 10 rules of the group, and `k8s/README.md` holds one runbook row for each of the five alerts

## ADDED Requirements

### Requirement: BrainTaskLate reads a batch series and an absent series per task
`BrainTaskLate` SHALL evaluate `time() - max by (task) (max_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[30h])) > 93600`, and the knowledge base SHALL also hold one `absent_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain",task="<task>"}[30h])` rule for each of the 5 daily tasks.

#### Scenario: A plan run keeps BrainTaskLate quiet
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainTaskLate` case that feeds one `planned` sample a day
- **THEN** `BrainTaskLate` alerts are quiet, while a sample missing for 27 hours fires `BrainTaskLate` and a task with no sample for 30 hours fires its absent rule

### Requirement: BrainTaskFailing accepts a planned run
The selector and the text of `BrainTaskFailing` SHALL accept the results `ok`, `partial` and `planned`.

#### Scenario: The promtool case of a planned sample
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainTaskFailing` case with a `planned` sample
- **THEN** `BrainTaskFailing` is quiet for `ok`, `partial` and `planned`, and fires for `tempfail`, and the text names `ok`, `partial` or `planned`

### Requirement: BrainCapRefusals fires on a cap refusal
The alert `BrainCapRefusals` SHALL fire on `increase(devops_cli_brain_proposals_total{job="roadmap-brain",outcome="refused_cap"}[1d]) > 0` in mode `plan` and in mode `on`, and the `k8s/README.md` runbook row SHALL name the cap, the check and the fix.

#### Scenario: The promtool case of a cap refusal
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainCapRefusals` case with one `refused_cap` sample
- **THEN** `BrainCapRefusals` fires for `refused_cap` and is quiet for `accepted` and `planned_accept`, and the runbook row names the cause and the fix
