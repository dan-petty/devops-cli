## MODIFIED Requirements

### Requirement: BrainTaskLate reads a batch series and an absent series per task
`BrainTaskLate` SHALL evaluate `time() - max by (task) (max_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[30h])) > 93600`, and the knowledge base SHALL also hold one `absent_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain",task="<task>"}[30h])` rule for each of the 6 daily tasks (`repair`, `proposals`, `consolidate`, `evaluate`, `review` and `daily`).

#### Scenario: A plan run keeps BrainTaskLate quiet
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainTaskLate` case that feeds one `planned` sample a day
- **THEN** `BrainTaskLate` alerts are quiet, while a sample missing for 27 hours fires `BrainTaskLate` and a task with no sample for 30 hours fires its absent rule
