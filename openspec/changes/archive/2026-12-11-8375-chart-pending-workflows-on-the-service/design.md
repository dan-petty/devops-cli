# Design: Chart Pending Workflows on the Service dashboard (#8375)

## Decisions

- Query `sum(argo_workflows_gauge{phase="Pending"})` directly so the panel works immediately without waiting on recording rules, matching `devops_cli:roadmap_pending_work:sum`.
- Document in the panel description that `argo_workflows_gauge` carries only `phase` and counts all Pending workflows of the controller.
