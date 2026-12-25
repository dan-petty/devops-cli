# Spec Delta

## MODIFIED Requirements

### Requirement: The Service shows its budget and each hold
The Service's `/metrics` SHALL hold `devops_cli_service_budget_limit_requests`, the hourly budget, and `devops_cli_service_budget_spent_requests`, the GitHub requests of the resource `core` in the last hour as of the last request or check. The Service SHALL add 1 to `devops_cli_service_budget_holds_total` each time a hold of a window begins.

#### Scenario: A hold that begins, ends and begins again
- **WHEN** a budget of 100 sees 100 requests and two checks, then the window slides past those requests, then 100 more requests and a check
- **THEN** the gauges and the counter read (limit 100, spent 0, holds 0), then (100, 100, 1), then (100, 0, 1), then (100, 100, 2)

#### Scenario: Another resource passes during a hold
- **WHEN** a request of the resource `core` waits for its full window, and a GraphQL request passes between two of its checks
- **THEN** the counter of the holds reads 1
