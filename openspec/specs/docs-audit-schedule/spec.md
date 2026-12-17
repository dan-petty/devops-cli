# docs-audit-schedule Specification

## Purpose

Schedule daily `pages-health` and weekly `docs-audit` Argo Workflows per Service repository, trigger scoped `docs-audit` runner Jobs on default-branch docs pushes, configure step mode defaults, and emit finding reconciliation counts.

## Requirements

### Requirement: WorkflowTemplate roadmap-docs fans out over service.repos
`k8s/devops/workflowtemplate-roadmap-docs.yaml` SHALL resolve `service.repos` with `devops config get service.repos --json`, fan out one pod per repository with `withParam`, invoke `devops roadmap step {{workflow.parameters.job}} --repo {{inputs.parameters.repo}} --confirm`, and set `activeDeadlineSeconds: 7200`. The row mode of the step decides whether a run writes, so mode `plan` writes nothing with `--confirm`.

#### Scenario: Two repositories print compact JSON and fan out
- **WHEN** `devops config get service.repos --json` runs with `["octo/a", "octo/b"]`
- **THEN** stdout is `["octo/a","octo/b"]` for `roadmap-docs` `withParam` fan-out

#### Scenario: The step args hold --confirm
- **WHEN** `uv run devops k8s lint k8s/devops` runs and `rg -n -- '--confirm' k8s/devops/workflowtemplate-roadmap-docs.yaml` runs
- **THEN** the lint exits 0, and `rg` prints the `--confirm` line of the args of the template `run-step`

### Requirement: Daily pages-health and weekly docs-audit CronWorkflows
`k8s/devops/cronworkflow-roadmap-pages-health.yaml` and `k8s/devops/cronworkflow-roadmap-docs-audit.yaml` SHALL schedule `roadmap-docs` daily (`pages-health`) and weekly (`docs-audit`), while `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` set `roadmap.pages_health.mode` and `roadmap.docs_audit.mode` to `on`.

#### Scenario: Manifests and ConfigMap mode defaults validate
- **WHEN** `kubeconform`, `kube-linter`, and stack manifest tests run
- **THEN** all exit 0, `roadmap.pages_health.mode` equals `on`, and `roadmap.docs_audit.mode` equals `on`

### Requirement: Docs push webhook launches one DOCS_AUDIT runner Job
Default-branch `push` deliveries whose changed paths match `docs_audit.DOCS_AUDIT_GLOBS` SHALL launch one `devops-cli-runner` Job (`ServiceRow.DOCS_AUDIT`) whose step args hold no `--confirm`, unless a Job of that repository already exists; source-only or non-default-branch pushes SHALL launch zero Jobs. The push Job SHALL write nothing in each row mode, because its container `publish` holds no model key. The weekly CronWorkflow `roadmap-docs-audit` files the findings.

#### Scenario: Docs change vs source-only change
- **WHEN** a `push` edits `docs/x.md` vs `src/app.py` on the default branch
- **THEN** only the `docs/x.md` push creates one `DOCS_AUDIT` runner Job, with the args `roadmap step docs-audit --repo <repo>`

#### Scenario: Two pushes of one repository
- **WHEN** two default-branch `push` deliveries for `octo/repo` carry different commit IDs and different delivery IDs and each changes `docs/x.md`, and the Job of the repository exists after the first delivery
- **THEN** the fake cluster holds one `DOCS_AUDIT` Job, named `RepoRef("octo/repo").unit_name(ServiceRow.DOCS_AUDIT, "push")`, and the second delivery creates no Job

#### Scenario: A redelivered old push
- **WHEN** a redelivered `push` for `octo/repo` carries a commit ID older than the first push, and the Job of the repository exists
- **THEN** the second launch returns the name of the first Job, and the fake cluster holds one `DOCS_AUDIT` Job

### Requirement: Docs finding reconciliation counter
`reconcile_finding_issues` SHALL emit `devops_cli_docs_findings_total` (`DOCS_FINDINGS_TOTAL`) with labels `repo`, `row`, `check`, and `action`.

#### Scenario: Reconciling one group emits one sample
- **WHEN** a test reconciles one finding group for `octo/repo`, row `docs-audit`, check `links`
- **THEN** `DOCS_FINDINGS_TOTAL` records one sample with those four labels and value `1.0`

### Requirement: Each docs run writes one result line
A docs-audit or pages-health run for one repository SHALL write one result line with `job=docs_audit` or `job=pages_health` and the counts `groups`, `filed`, `edited` and `closed`. The result SHALL be `planned` when the run may not write, `synced` when intake filed each planned issue, `partial` when it filed fewer, and `failed` when an error stops the run. Mode `off` SHALL write no line.

#### Scenario: A plan run and a failed run of docs-audit
- **WHEN** a test runs `devops roadmap step docs-audit --repo example/project` in mode `plan` on a clone with one broken link, and again with a clone that `git clone` refuses
- **THEN** the first run writes one line with `job=docs_audit`, `result=planned`, `groups=1` and `filed=0`, and the second exits 1 and writes one line with `result=failed`

#### Scenario: A repository with no Pages site and a refused Pages read
- **WHEN** a test runs `devops roadmap step pages-health --repo octo/repo` with a GitHub fake that answers `GET /repos/octo/repo/pages` with HTTP 404, and again with HTTP 403
- **THEN** the first run exits 0 and writes one line with `job=pages_health`, `result=planned` and `groups=0`, and the second exits 1, its error names `/repos/octo/repo/pages` and `403`, and it writes one line with `result=failed`

#### Scenario: The outcome follows the writes of the run
- **WHEN** a test reconciles one finding group with no `confirm`, with `confirm` and a filer that files nothing, and with `confirm` and a filer that files the issue, and writes the result line of each run
- **THEN** the lines have `result=planned`, `result=partial` and `result=synced`, with `success=true`, `success=false` and `success=true`, because `synced` and `planned` are the success results

### Requirement: The phases of a docs-audit Job write one result line
Of the phases of a Job, `prepare` and `agent` SHALL write no line when they end, a phase that an error stops SHALL write `result=failed`, and `publish` SHALL write the outcome.

#### Scenario: The phases of a docs-audit Job write one line
- **WHEN** a test runs `prepare`, `agent` and `publish` of the docs-audit step on one run folder
- **THEN** `prepare` and `agent` write no result line, and `publish` writes one line with `result=planned`

### Requirement: The docs-audit push Job name depends on the repository alone
The docs-audit push unit SHALL take no push head, and its Job name SHALL be the same for every push of one repository. The name SHALL equal `RepoRef(<repo>).unit_name(ServiceRow.DOCS_AUDIT, "push")`.

#### Scenario: One repository with no head argument
- **WHEN** a test calls `docs_audit_unit("octo/repo")` and compares the name with `RepoRef("octo/repo").unit_name(ServiceRow.DOCS_AUDIT, "push")`
- **THEN** the names are equal, and a call with the keyword `head` raises `TypeError`
