# Spec Delta

## MODIFIED Requirements

### Requirement: Fetches that get no page warn
Alert `PageTextFetchesFailing` SHALL warn when at least 5 fetches of the roadmap Jobs have the result `error` in an hour and they are more than half of the fetches of these Jobs. It SHALL read `devops_cli_page_text_fetches_total{job=~"roadmap-.+"}`, so each roadmap Job that fetches a page counts. A page that answers with an error status MUST NOT count as a failure.

#### Scenario: Error pages
- **WHEN** most fetches of an hour have the result `404`
- **THEN** the promtool rule test shows no alert

#### Scenario: Fetches of one Job only
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of `tests/fixtures/prometheus_rules/browser_tests.yaml` whose `devops_cli_page_text_fetches_total` series carry only `job="roadmap-alternatives"`, and only `job="roadmap-refine"`, with more than half of the fetches at `result="error"` and at least 5 of them
- **THEN** the command exits 0, and `PageTextFetchesFailing` fires in each of the two cases

#### Scenario: Fetches of a workstation
- **WHEN** `promtool test rules` evaluates failed fetches with `job="devops-cli"`
- **THEN** `PageTextFetchesFailing` stays quiet
