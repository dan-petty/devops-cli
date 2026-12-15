## REMOVED Requirements

### Requirement: Brain undurable entries starts at zero
**Reason**: #9689 removes `BRAIN_UNDURABLE_ENTRIES` (`devops_cli_brain_undurable_entries`) because no code writes insights into tracker comments and the gauge stayed permanently at zero.
**Migration**: Brain upkeep continues priming `devops_cli_brain_task_runs_total` and `devops_cli_brain_task_last_success_timestamp_seconds`.
