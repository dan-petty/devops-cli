## ADDED Requirements

### Requirement: The rules of a spec with variables can be filtered by the selection
For a spec with `variables`, the rules SHALL sum the requests and the failed requests of the 1 h, 6 h and SLO windows by the labels that the variable matchers name, with no Grafana variable, and each SLO chart SHALL compute its ratio from those records with the variable matchers.

#### Scenario: The records of a selected service
- **WHEN** promtool evaluates the rules and the chart queries of `tests/fixtures/dashboard_queries/service-template-variables.yaml` with 2 of 1,000 requests of the selected service failed and an SLO of 99 %
- **THEN** each burn rate is 0.2 and the budget left is 0.8, and the requests of another service are not counted

### Requirement: A spec that the rules cannot sum is refused
A spec with `variables` SHALL be refused when it sets `good_events`, or when the matchers of `requests` or `errors` cannot be read.

#### Scenario: Variables with good events
- **WHEN** a spec sets `variables`, `good_events` and `valid_events`
- **THEN** validation fails with a message that names them
