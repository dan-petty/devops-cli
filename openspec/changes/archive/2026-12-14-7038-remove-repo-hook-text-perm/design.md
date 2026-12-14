## Context

`report_delivery_failures` reads `GET /app/hook/deliveries` with an App JWT (`app_get_page`) and maps failed deliveries by `repository_id` without detail reads or repository-hook installation permissions.

## Goals / Non-Goals

- **Goals:** Enforce least privilege by removing unused `repository_hooks: read` from Service metrics token sets, and remove all stale repository-hook instructions and spec requirements.
- **Non-Goals:** Changing `roadmap-service-webhooks` spec (already updated by #4118) or editing the body of accepted ADR 0059.

## Decisions

- Remove `repository_hooks: read` from both `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` and `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]`.
- Point operators to **Advanced > Recent Deliveries** in the GitHub App settings instead of failing `gh api` or legacy repository-hook commands.
- Document removing a repository from App installation access to isolate `RoadmapServiceSelfDeliveriesHigh`, and clearing the Active checkbox in App settings for Stop switch step 5.

## Risks / Trade-offs

- None: zero code paths call `repos/<owner>/<repo>/hooks`.
