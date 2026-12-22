# Proposal: #6599

## Why
The roadmap Service cannot list project insights through a Prometheus panel because each insight id is an unbounded label value. Additionally, ACL user `router` (used by `roadmap-service`) is explicitly denied access to `roadmap:v1:brain-entries*` by `#9691` (`openspec/specs/roadmap-state/store/spec.md:47`, `docs/CLUSTER.md:390`).

## What Changes
- **Option A (preserves `#9691` ACL boundary)**: add `public_insights_key(repo)`, `project_public_insight(entry)`, and `publish_public_insights(tier, repo, entries)` in `src/devops_cli/roadmap/brain_weekly.py`, writing only `Purpose.PUBLIC`-admitted entries with 7 non-body fields (`id`, `title`, `kind`, `score`, `state`, `member_count`, `issue_link`) to `roadmap:v1:brain-insight-public:<owner>/<name>` via atomic temp-key `RENAME` (or `DELETE` when empty). Both `brain` (`~roadmap:v1:brain-*`) and `router` (`~roadmap:v1:brain-insight*`) already hold that key pattern.
- Add `InsightSummary` and `list_insights` to `RoadmapReader` and `ValkeyReader` (`src/devops_cli/server/roadmap_reader.py`).
- Add `InsightsResponse` and `GET /api/v1/roadmap/repos/{owner}/{name}/insights` in `src/devops_cli/server/routes/roadmap_api.py` with the ADR 0029 envelope (`as_of`, `links`, `insights`, `cursor`, `limit`), descending `score` then ascending `id` ordering, shared paging (`_DEFAULT_LIMIT=50`, `_MAX_LIMIT=100`), and 503 with no `Retry-After` when Valkey fails.
- Update `docs/roadmap/service-api.openapi.json`.
- Update `k8s/devops/dashboards/roadmap-pipeline.json` with `loki_datasource`, single-value `insight_repo`, and the collapsed `Project brain` row (task runs stat, time since last success stat, Loki `audit_change` logs panel, and `Project insights` Infinity table with `uid: "infinity"` and `limit=20`).

## Capabilities
- `project-brain-insights-api`: serve public-only project insights over the read-only roadmap API and display them in Grafana.

## Impact
No Valkey ACL change and no Secret rotation. No entry body text, private entry, unapproved entry, `gate_private` entry, or marked entry is ever projected or returned.

## Feasibility
Confirmed against `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/roadmap/brain_visibility.py`, `src/devops_cli/server/routes/roadmap_api.py`, and `k8s/devops/dashboards/roadmap-pipeline.json`.

## Existing Tool Considered
FastAPI (in use, MIT, maintained) serves the route and OpenAPI document. Grafana Infinity datasource (in use) renders the table. Project code writes the projection, reader, route, and dashboard JSON. Estimated cost: about 25,000 tokens and 2 hours.
