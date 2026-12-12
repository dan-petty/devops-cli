# Proposal: #8889

## Why

The scheduled `roadmap-docs-audit` and `roadmap-pages-health` CronWorkflows fail, and #5161 needs 2 good plan runs of each before it sets mode `on` (#8889). #9499 put `rumdl`, `lychee` and `vale` in the runner image. These causes stay:

- The pages-health step fails each day on `dan-petty/homelab`. Loki has the line `GitHub refused GET /repos/dan-petty/homelab/pages (HTTP 403): Resource not accessible by integration` for each run since 2026-12-06. homelab is the only private repository of `service.repos`, and GitHub needs the repository permission Pages (read) for that read of a private repository. The step mints its token in no scope (`src/devops_cli/commands/roadmap_step_pages_health.py:52-56`), and no permission set of the project asks for `pages`.
- The steps write no result line: `RoadmapJob` has no `docs_audit` or `pages_health` (`src/devops_cli/roadmap/job_result.py:79-101`), so `devops roadmap eval grades` does not see a run.
- The step args have no `--confirm` (`k8s/devops/workflowtemplate-roadmap-docs.yaml:135-140`, and `docs_audit_unit` in `src/devops_cli/roadmap/steps/docs_audit.py`), so the mode change of #5161 alone files no issue.

The docs-audit step also has two defects that the Jobs hit now that `require_binary` passes: #9518 (path keys such as `repo/README.md`) and #9519 (a failed check tool gives a finding or a clean audit). Both are in the file that the `--confirm` change edits, so their own changes are in the same pull request.

The spec scenario "A hook that needs another program" names `vale`, which #9499 made an image tool, and `docs/CLUSTER.md` reads as if `vale` came in devtools 1.12.7. #9499 made both texts wrong, so this change fixes them.

## What Changes

- Add `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` (`actions`, `contents`, `metadata`, `pages` and `pull_requests` read, `issues` write) and run `run_pages_health` in `token_permissions_scope` of it. Add the set to `SERVICE_PERMISSION_SETS`, so the grant check of the Service covers it. The installation grants `pages: write` already, so the App needs no change. This change adds `pages: read` to a token scope, so it is a security-check change that waits for the owner.
- Add `RoadmapJob.DOCS_AUDIT` and `RoadmapJob.PAGES_HEALTH` with the result enum `FindingStepResult` (`synced`, `planned`, `partial`, `failed`), success results `synced` and `planned`, and their rows of `JOB_RESULTS`. Each command writes one result line for each repository with the counts `groups`, `filed`, `edited` and `closed`, and `result=failed` before exit 1. Regenerate the `JOB_RESULTS` block of `docs/roadmap/job-success.md`.
- Pass `--confirm` in the args of the WorkflowTemplate `roadmap-docs` and of the push Job of `docs_audit_unit`. The row mode stays the gate, so mode `plan` writes nothing.
- Fix the vale scenario of `roadmap-implement-runner` and the line of `docs/CLUSTER.md`. Add the Status History line of ADR 0059 for the new token set.

The command output, the manifest and the token of the step change, so the change has spec deltas.

## Capabilities

### Modified Capabilities

- `docs-audit-schedule`: the step args hold `--confirm`, and each run writes one result line.
- `github-app-identity`: the pages-health step asks for its own token set, and the start check covers it.
- `roadmap-implement-runner`: the hook scenario names a program in neither table.
- `roadmap-stage/job`: the grades name the containers that the selector leaves out, and the docs-audit Job as the only runner Job that writes a result line.

## Impact

- The pages-health token of a run asks for 6 permissions in place of the 9 of the roadmap jobs and the metrics row, and it can read the Pages site of a private repository. It no longer has `contents`, `pull_requests` or `workflows` write, or `checks`, `administration` or `repository_hooks` read.
- Loki gets one `docs_audit` or `pages_health` result line for each repository run. The job grade report reads only the `docs_audit` lines of the `prepare` and `publish` phases of a push Job. Its selector does not read the phase `agent` or the Argo container `main` of a scheduled run. So the other lines are not in a grade until #9542.
- A run in mode `on` can write. Both rows stay in mode `plan` until #5161.

The change fits one pull request.

## Feasibility

- The owner comment of 2026-12-10 on #8889 cites the Loki lines of the 403, and GitHub's "Permissions required for GitHub Apps" (section Pages) names Pages read for `GET /repos/{owner}/{repo}/pages`. `devops gh api repos/dan-petty/homelab` gives `visibility=private` and `has_pages=false`. The 7 public repositories without a site get HTTP 404 with the same token.
- The Service log warning "grants permissions that no Service token asks for" names `pages: write`, so the installation grants the permission.
- A server dry run as the ServiceAccount `roadmap-service` admitted a copy of a live docs-audit push Job with `--confirm` before `--phase` (skeptic pass of #8889), so the admission policy needs no change.

## Existing Tool Considered

Argo Workflows and Loki give the run state and the logs, `log_job_result` writes the result line, and `token_permissions_scope` mints a token of a permission set, as the `prepare` phase does. No new tool is necessary. Cost: about 150k agent tokens and 2 hours.
