# Tasks: #9536

## 1. The token sets of the docs-audit run and its phases (behavior)

- [x] 1.1 Add the failing tests in `tests/github/test_github_app_identity.py`: a one-process run as the App with `confirm=True` and a clone folder that holds no Markdown page, a `publish` phase as the App in mode `plan`, a `prepare` phase as the App in mode `plan` with the `run_subprocess` name of the module replaced by a recorder that answers a successful `git clone` and returns `active_token_permissions()`, and a run in mode `off` and a dry run, each minting no token. Route `GET /search/issues` with an empty page and seed the `search` quota as `_seed_quotas` does (`tests/roadmap/steps/test_roadmap_step_docs_audit.py:39`). Add the test of the 6 entries of `ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]` in `tests/github/test_job_token_permissions.py`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/github/test_job_token_permissions.py`
- [x] 1.2 Enter `token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT))` in `run_docs_audit` after the mode and dry-run checks, with the run body in a `_audit_docs_audit` helper as `_audit_pages_health` holds it, and in `publish_docs_audit` after its mode check around `_read_groups` and `_reconcile`. Enter `token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS)` in `prepare_docs_audit` after its mode check around `_clone_repo`. Add the imports of `token_permissions_scope`, `row_token_permissions` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/github/test_job_token_permissions.py tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`

## 2. Documents

- [x] 2.1 Name `row_token_permissions(ServiceRow.DOCS_AUDIT)` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` as the token sets of the docs-audit step in the `Methodology` bullet of section 6 of `docs/ROUTINE_TASKS.md`, after the sentence that names `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`.
  - Verification: `$ git grep -n -e 'row_token_permissions(ServiceRow.DOCS_AUDIT)' -e 'CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS' docs/ROUTINE_TASKS.md`
- [x] 2.2 Add one dated `Status History` line to ADR 0059 of the form `YYYY-MM-DD: Fact out of date: the docs-audit step mints only <sets> (#9536).`, naming `row_token_permissions(ServiceRow.DOCS_AUDIT)` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`, with 30 words or fewer after the date.
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py -q`
- [x] 2.3 Run the docs check over the two edited pages.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release of this change reaches the cluster, take the next docs-audit run (the push-triggered run of WorkflowTemplate `roadmap-docs`, or the Sunday 04:00 UTC run of CronWorkflow `roadmap-docs-audit`), run `uv run devops argo workflows logs <workflow> -n devops`, and post in one comment on #9536 the Workflow phase and the line `has a new installation token with these permissions: <names>` of one repository run: the phase is `Succeeded`, the names hold `actions`, `checks`, `contents`, `issues` and `pull_requests`, and they hold no `administration`, `repository_hooks` or `workflows`.
- #5161: the change of `roadmap.docs_audit.mode` to `on` merges after this change, because a run in mode `on` writes to GitHub with the token of the step.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
