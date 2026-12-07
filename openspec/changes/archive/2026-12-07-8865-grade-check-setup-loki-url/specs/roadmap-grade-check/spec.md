# Delta for roadmap-grade-check

## ADDED Requirements

### Requirement: Grade-check logs setup failures and plans the Loki URL
`run_grade_check` SHALL emit one `grade_check` result line with `result=failed` and re-raise when setup (`resolve_loki_url` or `get_github_session`) raises `DevOpsCLIError`, and `dry_run_grade_check` SHALL plan the Loki query with `GET <loki_url>/loki/api/v1/query?...` from `--loki-url` or `loki.url` rather than `api.github.com`.

#### Scenario: Setup failure emits result=failed before raising
- **WHEN** `resolve_loki_url()` raises `KubernetesLoggingError` or `get_github_session()` raises `DevOpsCLIError` during `run_grade_check`
- **THEN** one `grade_check` result line with `result=failed` is logged and the exception is re-raised

#### Scenario: Dry-run plans configured Loki endpoint
- **WHEN** `devops roadmap step grade-check -R dan-petty/devops-cli --loki-url http://loki.example.invalid:3100 --dry-run` executes
- **THEN** the output prints `GET http://loki.example.invalid:3100/loki/api/v1/query` and does not include `api.github.com/loki`
