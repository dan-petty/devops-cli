## MODIFIED Requirements

### Requirement: No rule selects the Service's job for a series that only a row pod sends
No rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL select `job="roadmap-service"` alone for a series that only a pod of a Workflow `roadmap-<name>` sends.

#### Scenario: The 4 series of row pods leave the job of the Service
- **WHEN** `grep -o 'devops_cli_[a-z_]*{job="roadmap-service"' k8s/devops/monitoring/prometheus-rules-values.yaml | sort -u` lists the `devops_cli_` series that the rules select with the job of the Service
- **THEN** the list holds no `devops_cli_roadmap_stalled_items`, no `devops_cli_roadmap_issue_branches`, no `devops_cli_roadmap_alternatives_unchecked_items` and no `devops_cli_page_text_fetches_total`, and it holds the 4 names `devops_cli_service_budget_limit_requests`, `devops_cli_service_job_create_refused`, `devops_cli_service_triggers_total` and `devops_cli_service_webhook_deliveries_total`

## REMOVED Requirements

### Requirement: A state record that stays unwritten warns
**Reason**: No process wrote the gauge `devops_cli_service_state_unkept` after the start of the Service, so the alert could not fire (#11758).
**Migration**: `ArgoWorkflowFailed` tells of a sweep that ended because a write to `valkey-roadmap` failed, and `ValkeyRoadmapDown` tells of the store.
