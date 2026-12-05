## MODIFIED Requirements

### Requirement: The devops-cli dashboard shows the tool calls of the planner
`k8s/devops/dashboards/devops-cli.json` SHALL have the row "Planner Tools" with the panel "Planner Tool Calls and Answer Size". The panel SHALL chart the calls of each tool by outcome from `devops_cli_roadmap_tool_calls_total`, and the mean answer size of each tool from `devops_cli_roadmap_tool_answer_chars`. Each query SHALL select `job=~"$job"` and `row="stage"`.

#### Scenario: The dashboard JSON holds the tool panel
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json` runs
- **THEN** the "Planner Tool Calls and Answer Size" panel queries `devops_cli_roadmap_tool_calls_total` and `devops_cli_roadmap_tool_answer_chars` with `job=~"$job"` and `row="stage"`, and reports zero lint errors

#### Scenario: The panel reads each series through the function of its kind
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json` checks the panel
- **THEN** the counter is the first argument of `increase(`, and the histogram is the first argument of `increase(` inside `histogram_avg(`
