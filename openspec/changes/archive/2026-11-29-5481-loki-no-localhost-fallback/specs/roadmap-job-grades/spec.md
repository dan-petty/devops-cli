## ADDED Requirements

### Requirement: Grades command stops before the request when no Loki URL is set
`devops roadmap eval grades` MUST stop before a Loki request with an error that names `loki.url` when no `--loki-url` or `loki.url` setting is configured.

#### Scenario: Grades with no URL
- **WHEN** `loki.url` is unset and `devops roadmap eval grades --window 24h` runs with no `--loki-url` and a fake HTTP client that records each request
- **THEN** the command exits non-zero, its output contains `loki.url`, and the fake records no request
