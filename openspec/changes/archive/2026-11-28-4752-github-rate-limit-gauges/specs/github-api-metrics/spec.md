# github-api-metrics Specification

## ADDED Requirements

### Requirement: Declared rate-limit gauge instruments
`INSTRUMENTS` SHALL declare four gauges with the label `resource` only: `devops_cli_github_rate_limit_limit` (`1`), `devops_cli_github_rate_limit_remaining` (`1`), `devops_cli_github_rate_limit_used` (`1`), and `devops_cli_github_rate_limit_reset_seconds` (`s`).

#### Scenario: Four gauges declared and documented
- **WHEN** `tests/telemetry/test_telemetry_instruments.py` checks `INSTRUMENTS` and `docs/TELEMETRY.md`
- **THEN** All four gauges are `InstrumentKind.GAUGE` with unit `1` (`s` for reset), name only the `resource` label, and appear in `docs/TELEMETRY.md`.

### Requirement: Session, gh, and refresh rate-limit gauges
The rate limiter SHALL emit the rate-limit gauges for each non-absent header or resource field from GitHub session responses, `gh` command outputs, and `GET /rate_limit` refreshes, and SHALL change no gauge when a response carries no rate-limit header.

#### Scenario: Full, partial, headerless, and refresh answers
- **WHEN** A session or `gh` answer carries all five `x-ratelimit-*` headers, a second carries only `remaining` and `limit`, a third carries none, and `GET /rate_limit` returns `graphql` quotas
- **THEN** The gauges update only for the fields present in each answer and remain unchanged for absent fields or headerless answers.

### Requirement: GitHub API row rate-limit panel
The `GitHub API` row of `k8s/devops/dashboards/devops-cli.json` SHALL include timeseries panel `GitHub rate limit: used and limit by resource` reading `last_over_time` over `devops_cli_github_rate_limit_used` and `devops_cli_github_rate_limit_limit`.

#### Scenario: Dashboard lint and query tests pass
- **WHEN** `tests/telemetry/test_telemetry_instruments.py` and `tests/prometheus/test_dashboard_queries.py` run
- **THEN** The panel sits in the `GitHub API` row and its fixture cases pass `promtool test rules`.
