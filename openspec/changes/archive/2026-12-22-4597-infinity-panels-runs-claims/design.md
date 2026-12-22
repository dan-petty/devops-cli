# Design

## Decisions
- Validate `url` and `root_selector` in the existing Grafana linter whenever a target uses `yesoreyeram-infinity-datasource` or UID `infinity`.
- Panel `917` reads `GET /api/v1/roadmap/runs?since=${__from:date:iso}` (`root_selector: "runs"`) and filters to active runs (`ended_at` null and `gone == "false"`).
- Panel `918` reads `GET /api/v1/roadmap/claims` (`root_selector: "claims"`) and links issue numbers to GitHub.

## Rejected alternatives
- Leave Infinity target fields untyped or unvalidated: would allow broken Infinity panels to pass `devops grafana dashboards lint`.
