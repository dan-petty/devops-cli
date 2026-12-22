# project-brain-insights-api Specification

## Purpose

Public-only project insights projection, read-only roadmap API route, and Grafana dashboard row.

## Requirements

### Requirement: Public-only insights projection
`publish_public_insights` SHALL project only entries admitted by `allowed_visibility` with `Purpose.PUBLIC` into `roadmap:v1:brain-insight-public:<owner>/<name>` containing only `id`, `title`, `kind`, `score`, `state`, `member_count`, and `issue_link`, with no `body` field.

#### Scenario: Private, unapproved, gate-private, and marked entries are excluded
- **WHEN** `publish_public_insights` runs on a mixed list of public approved entries and private, unapproved, `gate_private`, or marked entries
- **THEN** only the approved public unmarked entries are written to `roadmap:v1:brain-insight-public:<owner>/<name>` without `body`

### Requirement: Insights API route
The read-only API SHALL serve `GET /api/v1/roadmap/repos/{owner}/{name}/insights` from `ValkeyReader`, returning the ADR 0029 envelope ordered by descending `score` then ascending `id`, using the shared `limit` default (50) and cap (100), and answering 503 with no `Retry-After` header when Valkey fails.

#### Scenario: Paginated public insights
- **WHEN** a repository has 25 projected public insights and a client calls the route with `limit=20` and then follows `links.next`
- **THEN** the first page returns 20 insights in score order with `as_of` and `links.next`, and the second page returns the remaining 5 with no overlap

#### Scenario: Valkey is unavailable
- **WHEN** `ValkeyReader.list_insights` raises `ValkeyReadError`
- **THEN** the route returns HTTP 503 with no `insights` field and no `Retry-After` header

### Requirement: Roadmap pipeline Project brain row
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL contain a collapsed `Project brain` row with task runs by result, time since last task success, Loki `audit_change` logs using `${loki_datasource}`, and the `Project insights` Infinity table using uid `infinity`, `${insight_repo}`, and `limit=20`.

#### Scenario: Dashboard lint passes
- **WHEN** `devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** it reports 0 errors

### Requirement: Weekly entries key uses canonical brain_store format
`brain_weekly.entries_key(repo)` SHALL delegate to `brain_store.entries_key(repo)` and return `roadmap:v1:brain-entries:<owner>/<name>`.

#### Scenario: Repository key format
- **WHEN** `brain_weekly.entries_key("example-org/project")` runs
- **THEN** it returns `"roadmap:v1:brain-entries:example-org/project"`
