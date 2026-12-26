## REMOVED Requirements

### Requirement: The Service starts the budget hold counter at zero
**Reason**: The pods of the rows send the requests, and no process sends their hold counts. The counter of the Service stayed at 0 while the jobs waited 16,679 seconds in one hour.
**Migration**: Read `devops_cli_service_budget_wait_seconds`, which each pod sends over OTLP.
