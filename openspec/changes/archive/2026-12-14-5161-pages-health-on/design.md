## Context

Issue #5161 gates enabling `roadmap.pages_health.mode` and `roadmap.docs_audit.mode` independently on >= 90% precision across two consecutive successful plan runs and a second-agent review.

## Goals / Non-Goals

- **Goals:** Enable `roadmap.pages_health.mode: on` in both the production and sandbox ConfigMaps while leaving `roadmap.docs_audit.mode: plan` untouched.
- **Non-Goals:** Changing `docs_audit` check logic (tracked in #10067 and #10068) or changing the Pydantic default of `RoadmapConfig.pages_health.mode` (which stays `plan` per ADR 0021).

## Decisions

- **Enable only `pages_health` now**: Per #5161 steps 6–7, each row is promoted independently when every check family of that row meets >= 90% precision.

## Risks / Trade-offs

- `pages_health` in mode `on` will file at most 3 finding issues per repository per daily run (currently 1 true-positive broken Pages URL on `dan-petty/devops-cli`, 0 on the other 8 repositories).
