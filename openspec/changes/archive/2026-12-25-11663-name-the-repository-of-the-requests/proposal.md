# Proposal

## Why

`devops_cli_github_requests_total` names the repository and the job row of each GitHub request, so that a person can see which repository and which row spent the budget (#11663). On 2026-12-25 the pods of most rows sent `repo="other"`, and many sent `row="other"` too: the sweep of `roadmap-sweep` and the pods of `roadmap-implement`, `roadmap-fix-checks`, `roadmap-fix-conflict`, `roadmap-infra-plan`, `roadmap-review`, `roadmap-resolve`, `roadmap-split`, `devops-cli-project-review` and `devops-cli-rag-ingest`. The sweep enters no `request_scope(repo=...)` (`src/devops_cli/commands/roadmap_jobs.py:1644`), and `run_due_jobs` names only the row (`src/devops_cli/roadmap/run.py:2029`), because the Service must name the repository and its rows moved to pods. The step commands that those rows run, the project review and the RAG ingest enter no scope at all. Issue #11645, open, corrects only the command `devops roadmap metrics`.

## What Changes

- `devops roadmap sweep` enters `request_scope(repo=<repository>, row="sweep")` around the pass of each repository, so that the sweep's own requests and each row it runs name the repository.
- `devops roadmap implement`, `devops roadmap resolve` and `devops roadmap split` enter `request_scope(repo=<repository>, row=<row>)` around the work of each repository; the row is `implement`, `resolve` or `split`. The pods of the phases of `resolve` name no repository, so `prepare` and `publish` enter the scope for each repository of their loops.
- The step commands `devops roadmap step review`, `fix-checks`, `fix-conflict`, `infra-plan` and `infra-apply` enter `request_scope(repo=<repository>, row=<row>)`; the row is `review`, `fix_checks`, `fix_conflict`, `infra_plan` or `infra_apply`, the spelling that the step commands `docs-audit`, `pages-health`, `grade-check`, `usage-errors` and `outcome-fit` already use.
- `devops roadmap review due` enters `request_scope(repo=<repository>, row="project_review")` for the reads of each repository, its child process `devops roadmap review run` enters the same scope for the review, and `devops ai rag ingest` enters `request_scope(repo=<repository>, row="rag_ingest")` for each repository of its pass.
- `devops repos onboard` enters `request_scope(repo=<repository>, row="onboard")` around the rows of each repository. The CronJob `repos-drift` runs it, and the readiness report of a project review starts it as a child process, which sent 62 % of the requests of the project review in the 7 days to 2026-12-26.
- A new guard test, `tests/k8s/test_pod_command_request_scope.py`, walks each `devops` command that a pod template of `k8s/devops/` starts and fails when the command reaches no `request_scope` that names `repo` and `row`, unless the test's table names the command with its reason. The census of the plan run gives 33 commands: 18 reach a scope after this change, and 15 are allowlisted in the table.
- `docs/CLUSTER.md` states which GitHub requests count as `repo="other"` and which count as `row="other"`, replacing the sentence that says that only a request outside a worker counts as `other`.
- The description of the metric in `src/devops_cli/telemetry/instruments.py` and the generated `docs/TELEMETRY.md` say what `repo` and `row` name now. No command option and no message changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-api-metrics`: the requirement "Each paced GitHub request names its repository and job row" changes, because a pod command outside a Service worker now names them too; and three requirements are added: the scope of the row pod commands, the guard over the pod-template commands, and the documentation of the requests that count as `other`.

## Impact

- `src/devops_cli/commands/roadmap_jobs.py` (`_sweep_repository`, `_implement_job`, `_implement_phase`, `resolve_cmd`, `split_cmd`), `src/devops_cli/commands/roadmap_review.py` and `src/devops_cli/roadmap/project_review/due.py`, `src/devops_cli/commands/roadmap_step_review.py`, `roadmap_step_fix_checks.py`, `roadmap_step_fix_conflict.py`, `roadmap_step_infra_plan.py`, `roadmap_step_infra_apply.py`, `src/devops_cli/roadmap/resolve_phases.py`, and `src/devops_cli/ai/rag/ingest.py`.
- New tests under `tests/commands/`, `tests/ai/`, `tests/docs/` and `tests/k8s/`; `docs/CLUSTER.md`.
- No dependency, no manifest, no API and no schema changes. The metric keeps its three labels.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the checkout and the probe runs below, not against the cluster.

- The sweep enters no scope: `src/devops_cli/commands/roadmap_jobs.py` `_sweep_repository` calls `run_sweep_for_repo` with no `request_scope`, and `src/devops_cli/roadmap/run.py:2029` enters `request_scope(row=row.name)` only.
- The step commands enter no scope: `grep -n request_scope src/devops_cli/commands/roadmap_step_review.py src/devops_cli/commands/roadmap_step_fix_checks.py src/devops_cli/commands/roadmap_step_fix_conflict.py src/devops_cli/commands/roadmap_step_infra_plan.py` prints nothing, while `src/devops_cli/commands/roadmap_step_docs_audit.py:77` is the model to follow.
- `devops roadmap implement`, `resolve`, `split`, `devops roadmap review due` and `devops ai rag ingest` enter no `request_scope`: `grep -rn "request_scope" src/devops_cli/ --include=*.py` lists no call in those paths.
- The guard is feasible offline: an `ast` walk of `src/devops_cli` that resolves calls from each command callback to a `request_scope(repo=..., row=...)` call marks `refine`, `stage`, `alternatives`, `step docs-audit`, `step pages-health`, `step grade-check`, `step incident`, `step intake`, `step outcome-fit`, `step task` and `step usage-errors` as scoped, and leaves the six pod commands that the Correction names as unscoped; the census of the pod templates is in `design.md`.
- The ast-grep rule `.ast-grep/rules/github-request-scope-row.yml` refuses a `request_scope` that names no `row`, so each scope that this change adds names a row. The sweep therefore enters `request_scope(repo=target, row="sweep")` and not `request_scope(repo=target)` alone.
- The counter and its labels exist today: `GITHUB_REQUESTS_TOTAL` in `src/devops_cli/github/request_scope.py`, read in a test with `otlp.points(GITHUB_REQUESTS_TOTAL.name)` as `tests/github/test_github_api_metrics.py` does.

## Existing Tool Considered

None. The alternatives check of 2026-12-25 recorded verdict none: `prometheus_client` and OpenTelemetry are general metric libraries, they already carry this counter, and neither supplies the repository and the row of the work that sends a request. The change adds calls of the project's own `request_scope` helper in the commands that miss it and one guard test over the pod templates.

Written cost to build and keep the change: about 1-2k tokens of code across seven command modules, a table of 33 commands in one test, and about one hour of work, because the helper, the labels, the fake GitHub client and the counter reader of the tests already exist. Internal code deleted: none.
