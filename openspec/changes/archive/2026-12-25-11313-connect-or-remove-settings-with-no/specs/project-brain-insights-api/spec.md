# Spec Delta

## REMOVED Requirements

### Requirement: Public-only insights projection
**Reason**: `publish_public_insights`, which the requirement names, had no caller in `src/devops_cli` (#11313): the weekly brain run writes entries and no step projects them. The read route keeps serving the key `roadmap:v1:brain-insight-public:<owner>/<name>`.
**Migration**: None. No caller wrote the key, and the route answers an empty list while no writer exists.

## MODIFIED Requirements

### Requirement: Insights API route
The read-only API SHALL serve `GET /api/v1/roadmap/repos/{owner}/{name}/insights` from `ValkeyReader`, returning the ADR 0029 envelope ordered by descending `score` then ascending `id`, using the shared `limit` default (50) and cap (100), and answering 503 with no `Retry-After` header when Valkey fails.

#### Scenario: Paginated public insights
- **WHEN** the key `roadmap:v1:brain-insight-public:<owner>/<name>` holds 25 insights and a client calls the route with `limit=20` and then follows `links.next`
- **THEN** the first page returns 20 insights in score order with `as_of` and `links.next`, and the second page returns the remaining 5 with no overlap

#### Scenario: Valkey is unavailable
- **WHEN** `ValkeyReader.list_insights` raises `ValkeyReadError`
- **THEN** the route returns HTTP 503 with no `insights` field and no `Retry-After` header
