# Spec Delta

## MODIFIED Requirements

### Requirement: Primed label sets and created series suppression
The Service SHALL prime 225 label sets of `devops_cli_service_implement_failures_total` (`class` and `repo` only) and at most 2,000 label sets for each primed counter across 9 repositories, and SHALL call `prometheus_client.disable_created_metrics()` at start so `/metrics` exports no `_created` series.

#### Scenario: Service metrics stay within budget and omit created series
- **WHEN** `prime_service_counters` runs for 9 repositories and the Service serves `/metrics`
- **THEN** every primed counter holds at most 2,000 label sets, the failures counter holds 225 sets with `class` and `repo` only, and `/metrics` contains no `_created` lines
