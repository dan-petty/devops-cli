# Design

## Decisions
- Use Option A (`roadmap:v1:brain-insight-public:<owner>/<name>`) instead of reading `roadmap:v1:brain-entries:<owner>/<name>` from `roadmap-service`. `roadmap-service` connects as ACL user `router`, which `#9691` explicitly excludes from `brain-entries*`, while `router` already holds `~roadmap:v1:brain-insight*`.
- Filter entries through `brain_visibility.allowed_visibility` with `Purpose.PUBLIC` before writing the projection, and emit only `id`, `title`, `kind`, `score`, `state`, `member_count`, and `issue_link`.
- Rebuild the projection hash atomically with a temp key and `RENAME` (or `DELETE` when empty) so demoted, private, or purged entries disappear immediately.
- Reuse the existing ADR 0029 envelope, cursor pagination (`[-score, id]`), `_DEFAULT_LIMIT = 50`, `_MAX_LIMIT = 100`, and 503 error handler in `roadmap_api.py`.
- Add `loki_datasource` and single-value `insight_repo` variables to `roadmap-pipeline.json` and place the four new panels inside a collapsed `Project brain` row.

## Rejected alternatives
- Grant `router` read access to `roadmap:v1:brain-entries*`: violates `#9691`'s ACL spec and requires rotating `devops/valkey-roadmap-auth`.
- Prometheus panel with an insight id label: violates Prometheus label cardinality rules.
- Custom Grafana plugin: unnecessary maintenance cost when Infinity is already provisioned.
