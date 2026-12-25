## ADDED Requirements

### Requirement: The repository variables list each managed repository
The variables `repo` and `insight_repo` of `k8s/devops/dashboards/roadmap-pipeline.json` SHALL read `devops_cli_roadmap_row_seconds` beside the stage and implement Job counters. The sweep pods send that series for each managed repository, and a repository with no Job in the range has no series of the two counters.

#### Scenario: A variable that reads only the Job counters
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py` reads a repository variable of a product dashboard that names a row pod counter and not `devops_cli_roadmap_row_seconds`
- **THEN** the test fails and names the dashboard and the variable
