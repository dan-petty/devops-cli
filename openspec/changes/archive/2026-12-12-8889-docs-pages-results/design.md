# Design

## Decisions

- **The pages-health token set.** `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` holds the reads of the step and Issues write for the finding issues: `actions` (the runs of the deploy workflow), `contents` (the workflow files and the commits), `metadata`, `pages` (the site and its builds) and `issues`. `run_pages_health` enters `token_permissions_scope` after the mode and dry-run checks, as the `prepare` phase of a runner Job does (`src/devops_cli/roadmap/stage/stage_job_phases.py:492`). The set is in `SERVICE_PERMISSION_SETS`, so `check_installation_grant()` stops the Service when the installation does not grant `pages: read`.
- **One result enum for the two finding steps.** Both steps reconcile finding issues through `reconcile_finding_issues`, so they have the same outcomes. `log_finding_step_result` in `src/devops_cli/roadmap/finding_issues.py` maps a run to `planned`, `synced` or `partial` from the writes that the run may make and from its plan.
- **The commands write the line.** Each command wraps its run: an exception writes `result=failed` and goes on to the error output, and a run that ends writes the outcome. On the phases of the docs-audit Job, `prepare` and `agent` give no result, so only `publish` writes the outcome, and a phase that fails writes `failed`. Mode `off` writes no line, as a skip by a guard writes none for the other jobs (`SUCCESS_RESULTS` comment).
- **`--confirm` in the args.** `_reconcile` and `run_pages_health` write only when the mode is `on` and the caller passed `--confirm`, so the flag joins the mode gate. The grade-check template passes `--confirm` in the same way (`k8s/devops/workflowtemplate-grade-check.yaml:46`).
- **rumdl with no config file.** `--no-config --enable MD038,MD051,MD057` gives the rules of #4899 and leaves the paths relative to the clone.
- **Strict parse of each check tool.** `_tool_json` accepts the exit codes of a tool that found defects (0 and 1 for rumdl, Vale and drift, 0 for `docs generate`) and output of the expected JSON type. Any other result raises `ToolExecutionError` with the masked last line of the output.

## Rejected alternatives

- **Skip a repository whose `GET /repos/{repo}` gives `has_pages=false`.** It changes no token scope, but a private repository with a site still gets HTTP 403, and the owner comment of 2026-12-10 on #8889 chose `pages: read`.
- **Add `pages: read` to `CONST_GITHUB_APP_TOKEN_PERMISSIONS`.** Every Service token and runner Job token would carry it, and the only roadmap step that reads Pages is `run_pages_health` (`src/devops_cli/roadmap/steps/pages_health.py`, the read of `/repos/{repo}/pages`).
- **Write the result line in the step functions.** `prepare_docs_audit`, `collect_docs_audit`, `publish_docs_audit` and `run_docs_audit` would each need the same `try` block, where the command has one place for each step.
- **A new log line for a failed Pages request.** The current error already names the repository and the status: `Could not audit Pages health: GitHub refused GET /repos/dan-petty/homelab/pages (HTTP 403): ...`. A test asserts both.
- **Keep the fallback config and strip a `repo/` prefix.** It fixes the symptom and keeps a file write in the parent of the clone. `--no-config` gives the paths of the clone with no file.
- **Keep the fallback finding of `docs check` and add a warning.** The finding stays false, and #5161 judges findings, not warnings.
