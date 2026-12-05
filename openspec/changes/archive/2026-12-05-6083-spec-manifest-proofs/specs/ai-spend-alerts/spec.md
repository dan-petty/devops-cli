## MODIFIED Requirements

### Requirement: The spend alerts have their own rule group
The rule group `ai-spend` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `ClaudeSpendDailyHigh` and `HostedSpendDailyHigh`. promtool SHALL accept them. The alert table of `k8s/README.md` SHALL have a row for each alert, and the row SHALL give the first step: read the cost page of the AI spend dashboard, find the caller by the `end_user` label, and stop the job.

#### Scenario: The group and the README
- **WHEN** `promtool check rules` validates the `ai-spend` rule group in `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** both alerts validate with severity `warning` and read only `devops_cli_ai_spend_usd_total`, and `k8s/README.md` documents the `end_user` triage row
