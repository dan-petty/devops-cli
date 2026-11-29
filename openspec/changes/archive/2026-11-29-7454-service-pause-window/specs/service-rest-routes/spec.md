## ADDED Requirements

### Requirement: Service status shows maintenance pause window
When key `roadmap:pause` is active in shared Valkey state (`valkey-roadmap`), `GET /api/v1/status` SHALL include `pause.until` in UTC ISO-8601 format on both the REST app and Service app, and Service polling SHALL launch no new runner Jobs until the pause expires or is cleared by `devops roadmap resume`.

#### Scenario: Status response shows active pause until resume or expiry
- **WHEN** `devops roadmap pause --until 2026-11-27T18:00:00Z` writes `roadmap:pause` and `GET /api/v1/status` is requested
- **THEN** the response JSON holds `pause.until` equal to `"2026-11-27T18:00:00Z"`, and after `devops roadmap resume` or expiry `pause` is omitted or null
