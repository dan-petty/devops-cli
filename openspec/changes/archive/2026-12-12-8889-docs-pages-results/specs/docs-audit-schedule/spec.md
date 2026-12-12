## MODIFIED Requirements

### Requirement: WorkflowTemplate roadmap-docs fans out over service.repos
`k8s/devops/workflowtemplate-roadmap-docs.yaml` SHALL resolve `service.repos` with `devops config get service.repos --json`, fan out one pod per repository with `withParam`, invoke `devops roadmap step {{workflow.parameters.job}} --repo {{inputs.parameters.repo}} --confirm`, and set `activeDeadlineSeconds: 7200`. The row mode of the step decides whether a run writes, so mode `plan` writes nothing with `--confirm`.

#### Scenario: Two repositories print compact JSON and fan out
- **WHEN** `devops config get service.repos --json` runs with `["octo/a", "octo/b"]`
- **THEN** stdout is `["octo/a","octo/b"]` for `roadmap-docs` `withParam` fan-out

#### Scenario: The step args hold --confirm
- **WHEN** `uv run devops k8s lint k8s/devops` runs and `rg -n -- '--confirm' k8s/devops/workflowtemplate-roadmap-docs.yaml` runs
- **THEN** the lint exits 0, and `rg` prints the `--confirm` line of the args of the template `run-step`

### Requirement: Docs push webhook launches one DOCS_AUDIT runner Job
Default-branch `push` deliveries whose changed paths match `docs_audit.DOCS_AUDIT_GLOBS` SHALL launch one `devops-cli-runner` Job (`ServiceRow.DOCS_AUDIT`) whose step args end with `--confirm`; source-only or non-default-branch pushes SHALL launch zero Jobs. The row mode decides whether the Job writes, so mode `plan` writes nothing with `--confirm`.

#### Scenario: Docs change vs source-only change
- **WHEN** a `push` edits `docs/x.md` vs `src/app.py` on the default branch
- **THEN** only the `docs/x.md` push creates one `DOCS_AUDIT` runner Job, with the args `roadmap step docs-audit --repo <repo> --confirm`

## ADDED Requirements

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
