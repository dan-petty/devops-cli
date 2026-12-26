## REMOVED Requirements

### Requirement: The Service shows its budget and each hold
**Reason**: The gauge changed only with a request of the Service, which sends none, and no process sends the hold counter.
**Migration**: The requirement "The Service shows its budget" replaces it. The histogram `devops_cli_service_budget_wait_seconds` gives the waits.

## ADDED Requirements

### Requirement: The Service shows its budget
The Service's `/metrics` SHALL hold `devops_cli_service_budget_limit_requests`, the hourly budget, and `devops_cli_service_budget_spent_requests`, the requests of the resource `core` in the shared window. Prometheus scrapes no pod of a row, so the Service SHALL read the shared window when its rows start and then every `CONST_SERVICE_BUDGET_READ_SECONDS`. A read that fails SHALL write one error log line, keep the last value and end no other work.

#### Scenario: Another pod sends the requests
- **WHEN** a pod sends 3 requests, the Service reads the window, the pod sends 1 more request, and the Service reads the window again
- **THEN** the gauge of the spent requests reads 3, and then 4

#### Scenario: The store does not answer one read
- **WHEN** the store does not answer the second read of the Service and answers the third read
- **THEN** one error log line names the shared window, the gauge keeps the value of the first read, and the third read sets it

#### Scenario: Requests of other resources
- **WHEN** 1 request of the resource `core`, 1 search and 2 GraphQL requests pass
- **THEN** the gauge of the spent requests reads 1
