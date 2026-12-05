# docs-audit-schedule Specification

## Purpose

Schedule daily `pages-health` and weekly `docs-audit` Argo Workflows per Service repository, trigger scoped `docs-audit` runner Jobs on default-branch docs pushes, configure step mode defaults, and emit finding reconciliation counts.

## Requirements

### Requirement: WorkflowTemplate roadmap-docs fans out over service.repos
`k8s/devops/workflowtemplate-roadmap-docs.yaml` SHALL resolve `service.repos` with `devops config get service.repos --json`, fan out one pod per repository with `withParam`, invoke `devops roadmap step {{workflow.parameters.job}} --repo {{inputs.parameters.repo}}`, and set `activeDeadlineSeconds: 7200`.

#### Scenario: Two repositories print compact JSON and fan out
- **WHEN** `devops config get service.repos --json` runs with `["octo/a", "octo/b"]`
- **THEN** stdout is `["octo/a","octo/b"]` for `roadmap-docs` `withParam` fan-out

### Requirement: Daily pages-health and weekly docs-audit CronWorkflows
`k8s/devops/cronworkflow-roadmap-pages-health.yaml` and `k8s/devops/cronworkflow-roadmap-docs-audit.yaml` SHALL schedule `roadmap-docs` daily (`pages-health`) and weekly (`docs-audit`), while `k8s/devops/configmap.yaml` sets both step modes to `plan`.

#### Scenario: Manifests and ConfigMap mode defaults validate
- **WHEN** `kubeconform`, `kube-linter`, and stack manifest tests run
- **THEN** all exit 0 and `roadmap.docs_audit.mode` and `roadmap.pages_health.mode` equal `plan`

### Requirement: Docs push webhook launches one DOCS_AUDIT runner Job
Default-branch `push` deliveries whose changed paths match `docs_audit.DOCS_AUDIT_GLOBS` SHALL launch one `devops-cli-runner` Job (`ServiceRow.DOCS_AUDIT`); source-only or non-default-branch pushes SHALL launch zero Jobs.

#### Scenario: Docs change vs source-only change
- **WHEN** a `push` edits `docs/x.md` vs `src/app.py` on the default branch
- **THEN** only the `docs/x.md` push creates one `DOCS_AUDIT` runner Job

### Requirement: Docs finding reconciliation counter
`reconcile_finding_issues` SHALL emit `devops_cli_docs_findings_total` (`DOCS_FINDINGS_TOTAL`) with labels `repo`, `row`, `check`, and `action`.

#### Scenario: Reconciling one group emits one sample
- **WHEN** a test reconciles one finding group for `octo/repo`, row `docs-audit`, check `links`
- **THEN** `DOCS_FINDINGS_TOTAL` records one sample with those four labels and value `1.0`
