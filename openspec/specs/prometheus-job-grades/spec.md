# prometheus-job-grades Specification

## Purpose

Define Prometheus recording rules computing 6h, 24h, and 7d roadmap job attempts, success ratios, Wilson 95% bounds, point and gated grades, infrastructure shares, and per-success resources from Loki one-minute series.

## Requirements

### Requirement: Prometheus ratio, Wilson, and grade recording rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `roadmap-job-grades` in `serverFiles.devops_cli_alerting_rules.yml` computing 6h, 24h, and 7d scored attempts (`infra="false"`), successes, first-pass attempts, infrastructure share, `p`, Wilson 95% bounds (`z = 1.96`), point grades (`100`, `90`, `80`, `70`, `60`, `0`), and 30-attempt-gated grades.

#### Scenario: Promtool rules check and multi-window unit tests pass
- **WHEN** `promtool test rules` runs `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` covering 22 of 25 successes, under-30 attempt gating, infrastructure cuts, all grade bands, and per-success resource ratios
- **THEN** all `promtool check rules`, `promtool test rules`, `MAX_PROMTOOL_ROUNDS`, and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` checks pass
