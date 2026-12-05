## ADDED Requirements

### Requirement: The linter checks GitHub data source targets and Workflow_Runs bounds
For a target whose datasource type is `grafana-github-datasource`, the linter SHALL require a non-empty `queryType`, SHALL NOT report `"Panel target has an empty query"`, SHALL NOT validate `expr` as PromQL, and for `queryType == "Workflow_Runs"` SHALL require a panel `timeFrom` of 7 days or less.

#### Scenario: Valid GitHub target, missing queryType, and unbounded Workflow_Runs
- **WHEN** `devops grafana dashboards lint` inspects a `grafana-github-datasource` target with `Releases`, a target with empty `queryType`, and a `Workflow_Runs` target whose panel has no `timeFrom`
- **THEN** the `Releases` target produces no error, the empty `queryType` target reports an error naming the panel and missing query type, and the unbounded `Workflow_Runs` target reports an error naming the panel and bound
