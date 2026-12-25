# Spec Delta

## MODIFIED Requirements

### Requirement: Fetches that get no page warn
Alert `PageTextFetchesFailing` SHALL warn when at least 5 fetches of the hour have the result `error` and more than half of the fetches of the hour do, reading `devops_cli_page_text_fetches_total` of the Jobs `roadmap-alternatives` and `roadmap-refine` with `job=~"roadmap-alternatives|roadmap-refine"`. It SHALL NOT select `job="roadmap-service"`. A page that answers with an error status MUST NOT count as a failure.

#### Scenario: Error pages
- **WHEN** most fetches of an hour have the result `404`
- **THEN** the promtool rule test shows no alert

#### Scenario: A fetch of the alternatives Job and of the refine Job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of `tests/fixtures/prometheus_rules/browser_tests.yaml` whose `devops_cli_page_text_fetches_total` series carry only `job="roadmap-alternatives"`, and only `job="roadmap-refine"`, with more than half of the fetches at `result="error"` and at least 5 of them
- **THEN** the command exits 0, and `PageTextFetchesFailing` fires in each of the two cases

#### Scenario: A fetch of the job of the Service
- **WHEN** `promtool test rules` evaluates the same failed fetches with `job="roadmap-service"`
- **THEN** `PageTextFetchesFailing` stays quiet
