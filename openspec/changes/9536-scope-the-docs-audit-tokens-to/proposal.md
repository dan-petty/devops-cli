# Proposal: #9536

## Why

The docs-audit step mints its GitHub App tokens with no phase scope, so each token asks for the
roadmap jobs' broad set: `contents`, `pull_requests` and `workflows` write. The code defines the
narrow set of the row (`ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]`) and no caller asks for it
(#9536). `roadmap.docs_audit.mode` is `plan` now, so no run writes. When it changes to `on`
(#5161), `--confirm` lets a run write to GitHub with a token that can push commits, change pull
requests and change workflow files, where the step must only read and write finding issues.

## What Changes

- `run_docs_audit` enters `token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT))`
  after its mode and dry-run checks, as `run_pages_health` does (`src/devops_cli/roadmap/steps/pages_health.py:812`).
  The one-process run of CronWorkflow `roadmap-docs-audit` and its clone then ask for the row set.
- `publish_docs_audit` enters the same scope after its mode check, so the `publish` container of a
  push Job asks for the row set in place of the roadmap jobs' set.
- `prepare_docs_audit` enters `token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS)`
  after its mode check, as the `prepare` phase of the other runner Jobs does
  (`src/devops_cli/roadmap/stage/stage_job_phases.py:492`).
- `collect_docs_audit`, the `agent` phase, keeps no scope: it holds no GitHub credential and makes
  no request (`src/devops_cli/commands/roadmap_step_docs_audit.py:129-138`).
- Add tests that a process acting as the App runs the step and the two phases, and that a GitHub
  fake records the permissions of each token request. Add a test of the row set, and a test that a
  run in mode `off` and a dry run mint no token.
- Add one dated `Status History` line to ADR 0059, and name the token sets of the step in
  `docs/ROUTINE_TASKS.md`.

The set that the step asks for is the row set, which holds each permission that the step uses:
`contents: read` for the clone, `issues: write` for the finding issues and `pull_requests: read` for
the intake duplicate check. So this change adds no permission to any set and changes no manifest.

A token scope is observable behavior of the step and of its phases, so the change has spec deltas
and carries them in `github-app-identity`, as the pages-health set of #8889 does. The two document
edits carry their own requirements there, because ADR 0059 records each token set in force and the
routine task page names the set of each step.

The change fits one pull request. It narrows a token scope, so a person merges it (AGENTS.md). It
adds no permission to any set, so the owner grants nothing new for it, and it must merge before
`roadmap.docs_audit.mode` changes to `on` (#5161).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-app-identity`: the docs-audit run, its `publish` phase and its `prepare` phase ask for
  their own token sets in place of the roadmap jobs' set; the row set of the step holds each
  permission that the step uses; a run in mode `off` or a dry run mints no token; ADR 0059 and
  `docs/ROUTINE_TASKS.md` name the sets.

## Impact

- The one-process run of CronWorkflow `roadmap-docs-audit` names no repository, so its token asks
  for 9 permissions today: the roadmap jobs' set with the metrics set, which holds `contents`,
  `pull_requests` and `workflows` write and `administration` and `repository_hooks` read. After this
  change it asks for the 6 of the row set. The `prepare` and `publish` containers of a push Job name
  one repository, so their tokens ask for 5 and 6 permissions in place of the 7 of the roadmap jobs'
  set, and lose `contents`, `pull_requests` and `workflows` write.
- No set gains a permission, so the installation grants each one already and
  `check_installation_grant()` reads no new set.
- A run in mode `on` writes only finding issues with the row set. Both docs rows stay in mode `plan`
  until #5161.
- The App key of the pod stays as it is. A process that holds the key can mint a broader token
  anyway, and no function of the step asks for one after this change.
- No manifest, setting, command or message changes.

## Feasibility

- `git grep -n token_permissions_scope -- src/devops_cli/roadmap/steps/docs_audit.py` prints no
  line and exits 1 on this tree (2026-12-13), so no function of the module enters a scope.
  `src/devops_cli/roadmap/steps/docs_audit.py` holds 4 run functions: `run_docs_audit` (`:762`),
  `prepare_docs_audit` (`:798`), `collect_docs_audit` (`:806`) and `publish_docs_audit` (`:835`).
  This change scopes 3 of them, and the `agent` phase keeps none.
- `uv run python -c` reading `ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]` prints 6 entries:
  `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and
  `pull_requests: read` (`src/devops_cli/github/app_installation.py:138`, from `_READ_ONLY_PERMISSIONS`
  at `:64`). The same command prints 9 entries for a token that names no repository:
  `CONST_GITHUB_APP_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1680`) with
  `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` (`:1692`), which `_token_permissions`
  (`src/devops_cli/github/app_installation.py:666`) returns.
- The intake duplicate check reads the files of a merged pull request:
  `_checked_paths` (`src/devops_cli/roadmap/intake/intake.py:1581`) calls `store.pull_paths`
  (`src/devops_cli/roadmap/stores/github_store.py:1594`), which reads
  `pulls/{number}/files`, so the row set needs `pull_requests: read`.
- The step mints through the active scope in both paths. A git child gets the token of
  `_github_pin` (`src/devops_cli/core/process.py:722`) and a session request gets the token of
  `_lookup_session_token` (`:471`); both read `active_token_permissions()` (`:335`), which
  `token_permissions_scope` (`:342`) sets.
- The pod of CronWorkflow `roadmap-docs-audit` names no `service.github_app.token_repository`:
  WorkflowTemplate `roadmap-docs` gives the pod `envFrom` Secret `devops-cli` and no such variable
  (`k8s/devops/workflowtemplate-roadmap-docs.yaml:158-190`). A runner Job sets the variable
  (`src/devops_cli/roadmap/job_launcher.py:94`).
- The test shape exists: `test_pages_health_reads_a_private_repository_with_no_site_through_a_pages_token`
  (`tests/github/test_github_app_identity.py:700`) runs the step in a process that acts as the App
  and reads the permissions of the minted token from `GitHubApiFake.sent`.
- The prepare test reads the scope in place of a token request: `ProcessFake.run`
  (`tests/support/fakes/process.py:573`) records the call and returns its answer without
  `_github_pin`, so a faked `git clone` mints no token.

## Existing Tool Considered

No open, maintained tool or library covers this need. The alternatives check of 2026-12-12 in the
issue body records verdict `none` and no tool: no library enters a token scope for one step, and the
need is caller wiring inside this repository. The repository already holds
`token_permissions_scope` (`src/devops_cli/core/process.py:342`) and `row_token_permissions`
(`src/devops_cli/github/app_installation.py:143`); this change adds the callers that ask for the row
set, and it deletes no internal code. The written cost to build and keep it is about 60k agent
tokens and 1.5 hours (issue body).
