# Design

## Decisions

- Use one `roadmap-docs` WorkflowTemplate (`arguments.parameters: job`) with two steps: `resolve-repos` (`devops config get service.repos --json`) and `run-step` (`withParam: "{{steps.resolve.outputs.result}}"`, `devops roadmap step {{workflow.parameters.job}} --repo {{inputs.parameters.repo}}`), plus `activeDeadlineSeconds: 7200`.
- Create separate `roadmap-pages-health` (`0 5 * * *`) and `roadmap-docs-audit` (`0 4 * * 0`) CronWorkflows so each cadence supplies its own `job` argument cleanly.
- Share `DOCS_AUDIT_GLOBS` directly from `src/devops_cli/roadmap/steps/docs_audit.py` so webhook push matching (`matches_docs_globs`) and `_doc_globs` use one glob list.
- Launch one `devops-cli-runner` Job via `launch_docs_audit` / `RunnerUnit(row=ServiceRow.DOCS_AUDIT)` on default-branch `push` deliveries modifying docs globs, rather than adding cluster Workflow permissions to the Service Role.
- Record `devops_cli_docs_findings_total` (`repo`, `row`, `check`, `action`) in `reconcile_finding_issues` (instead of `job`, which Prometheus reserves for the scrape job label).

## Rejected alternatives

- Separate Kubernetes CronJobs or WorkflowTemplates per repository: duplicates manifests for each `service.repos` change.
- Separate glob list inside `webhooks.py`: duplicates `docs_audit` globs and lets push filters drift.
