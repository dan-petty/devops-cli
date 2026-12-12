# Tasks: #8889

## 1. Result lines of the two steps (behavior)

- [x] 1.1 Add the failing tests: the result sets of `docs_audit` and `pages_health` in `tests/roadmap/test_job_result.py`, the outcome of a run in `tests/roadmap/test_finding_issues.py`, and the result lines of the two commands, of the docs-audit phases and of a refused Pages read in `tests/commands/test_roadmap_step_docs_audit.py` and `tests/commands/test_roadmap_step_pages_health.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_result.py tests/roadmap/test_finding_issues.py tests/commands/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_pages_health.py`
- [x] 1.2 Add `RoadmapJob.DOCS_AUDIT`, `RoadmapJob.PAGES_HEALTH`, `FindingStepResult` and their rows of `SUCCESS_RESULTS` and `JOB_RESULTS`, add `log_finding_step_result`, and write the line in both commands. Add the two new rows to the job lists of `tests/roadmap/test_job_grade_report.py` and `tests/commands/test_roadmap_eval_grades.py` and to the snapshot, and regenerate the documents.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_result.py tests/roadmap/test_finding_issues.py tests/commands/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_pages_health.py tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py tests/docs/test_docs_job_result_bounds.py`

## 2. The token set of the pages-health step (behavior)

- [x] 2.1 Add the failing tests: a run as the App on a private repository with no site in `tests/github/test_github_app_identity.py`, and the nine sets of `SERVICE_PERMISSION_SETS` in `tests/github/test_service_app_grant.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/github/test_service_app_grant.py`
- [x] 2.2 Add `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`, run `run_pages_health` in its scope, and add it to `SERVICE_PERMISSION_SETS`. The extra-grant test takes `deployments`, which no set asks for, in place of `pages`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/github/test_service_app_grant.py tests/roadmap/steps/test_roadmap_step_pages_health.py`

## 3. `--confirm` in the push Job (behavior)

- [x] 3.1 Add the failing tests: the args of `docs_audit_unit` and of the Job of a docs push end with `--confirm`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/server/test_server_docs_audit_push.py tests/roadmap/test_runner_unit_args.py`
- [x] 3.2 Add `--confirm` to the args of `docs_audit_unit`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/server/test_server_docs_audit_push.py tests/roadmap/test_runner_unit_args.py`

## 4. rumdl paths and failed check tools (behavior, #9518, #9519)

- [x] 4.1 Add the failing tests: the rumdl call of a clone with no Markdown config holds `--no-config --enable MD038,MD051,MD057`, and each failure of a check tool raises `ToolExecutionError`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [x] 4.2 Replace the fallback config with the rumdl options, parse each tool output with `_tool_json`, raise for a failed `docs check`, `docs generate` or drift probe, and delete `_DEFAULT_RUMDL_TOML`, its file write and the fallback finding of `_check_stale_docs`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`

## 5. The WorkflowTemplate (manifest)

- [x] 5.1 Add `--confirm` to the args of the template `run-step` of `k8s/devops/workflowtemplate-roadmap-docs.yaml`.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 6. Documents

- [x] 6.1 Name `--confirm`, the result lines, the failed-tool exit and the token set in `docs/ROUTINE_TASKS.md`, fix the devtools versions in `docs/CLUSTER.md`, and add the Status History line of ADR 0059.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change reaches the runner tag of the cluster, run `argo submit -n devops --from cronwf/roadmap-docs-audit` and `argo submit -n devops --from cronwf/roadmap-pages-health`. Post in one comment on #8889 that both Workflows end `Succeeded`, and that Loki holds one result line with `job=docs_audit` or `job=pages_health` for each repository of `service.repos`, with no `result=failed`.
- Pending a person: the owner approves the new token set `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` (`pages: read`), a token-scope change (SECURITY.md, "Agent Steps").
- #9517: a `Refs #N` footer closes issue N when the release pull request merges.
- #9514 and #9521: the duplicate env entries and the stale texts of the Job admission policy.
- #9522: the claims check of docs-audit runs for about 15 minutes on devops-cli.
- #9523: each docs push starts one docs-audit Job of 4 CPU and 16Gi, with no limit.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
