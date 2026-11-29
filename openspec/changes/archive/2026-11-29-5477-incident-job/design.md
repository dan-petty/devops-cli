# Design

## Decisions
- Add `raise_incident_alarm` in `src/devops_cli/ci/job_time.py` and route `raise_alarm` through it with `replace_report=True`, preserving CI job-time body replacement while allowing incident classes to comment once per repeat on a single open issue.
- Keep `RoadmapIncidentConfig.triggers` initialized to SRE guideline defaults (`13.44` burn rate for 1h, `20` min events, `50%` budget used, `30m` critical alert, `red_required_check=True`, `revert_on_main=True`) and `mode="plan"` default so the job never mutates before owner activation.
- Filter public text strictly via `ALLOWED_ALERT_LABELS`, security-keyword exclusion, `mask_secrets`, and `mask_private_hosts`.
- Place the `incident` row in `STATUS_LANE_ROWS` immediately before `github_status` and `cloudflare_status` so public status reads remain final in the status lane.

## Rejected alternatives
- **Alertmanager webhook receiver**: Rejected per owner decision and to keep polling silence-aware without adding new webhook routes.
- **Polling Prometheus `ALERTS` series alone**: Rejected because `ALERTS` does not expose Alertmanager active silences.
- **Sharing one PR for incident and supervise jobs**: Rejected per owner decision; supervise and error-budget hold remain separate items (`#7804`, `#7805`).
