# Design

## Decisions

- **Name the six live panel titles verbatim in `Requirement: Roadmap outcome panels`**: Eliminates ambiguity between the spec and `k8s/devops/dashboards/roadmap-service-telemetry.json` while keeping the existing `Dashboard lint accepts the new panels` scenario intact.
- **Update `Purpose` directly alongside the `MODIFIED` requirement delta**: `openspec archive` merges requirement deltas but does not rewrite `## Purpose`, so updating `Purpose` directly ensures `git grep -n -i -E "extended runs|extension outcomes" -- openspec/specs` returns no lines.

## Rejected alternatives

- **Also modifying `src/devops_cli/roadmap/job_result.py`**: Out of scope because `#7077` owns `CountLimit("extensions", 0)`.
