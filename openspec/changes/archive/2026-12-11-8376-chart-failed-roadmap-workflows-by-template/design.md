# Design: Chart failed roadmap Workflows by template (#8376)

## Decisions

- Query `sum by (name) (increase(argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-.+",phase=~"Error|Failed"}[$__range])) > 0` as an instant bar gauge with legend `{{name}}` and descending `sortBy` transformation.
- Omit namespace filtering because the scrape moves workflow namespace to `exported_namespace` while `name=~"roadmap-.+"` selects roadmap templates cleanly.
- Document in the panel description the lack of repository split, combined `roadmap-docs` failures, and `increase()` two-sample behavior after a controller restart.
