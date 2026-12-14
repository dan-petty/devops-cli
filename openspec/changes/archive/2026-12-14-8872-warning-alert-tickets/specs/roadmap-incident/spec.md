## ADDED Requirements

### Requirement: Warning alerts file one P2 ticket without repeat comments
The incident step SHALL emit `warning_alert` for an unsilenced warning alert (excluding `Watchdog`) active for at least `roadmap.incident.triggers.warning_alert_minutes` (default 15), keyed by `alertname`, `namespace`, and `node`. It SHALL file one issue with labels `type/bug`, `scope/monitoring`, `status/new`, and `priority/p2-medium`, no assignee, alert summary/description/`runbook_url` in the body, and no repeat comments while open.

#### Scenario: Unsilenced warning alert files one P2 ticket
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident.py -k warning_ticket` runs two passes with one unsilenced warning alert active for 20 minutes
- **THEN** one P2 issue with no assignee is created in `service.repos[0]`, no request targets `service.repos[1]`, and the second pass posts no repeat comment

### Requirement: Plan mode logs each planned incident signal at INFO
In mode `plan`, `run_incident_job` SHALL log one INFO line for each planned signal containing its `incident_class` and `class_key`.

#### Scenario: Two planned warning signals log two INFO lines
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_incident.py -k plan_mode_logs_info` runs `run_incident_job` in mode `plan` with two distinct warning alerts
- **THEN** two INFO lines are logged, each containing `warning_alert` and its `class_key`
