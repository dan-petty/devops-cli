# Tasks

## 1. behavior — The incident constant holds actions read

- [ ] 1.1 In `tests/github/test_incident_token_permissions.py` add `"actions": "read"` to `_EXPECTED_INCIDENT_PERMISSIONS` (`:25-30`), rename `test_incident_token_permissions_constant_holds_only_the_three_permissions` to `test_incident_token_permissions_constant_holds_only_the_four_permissions`, and change the docstring at `:33` and the docstring of `test_run_incident_step_mints_only_incident_token_permissions` at `:40` from three permissions to four: `contents: write`, `issues: write`, `metadata: read` and `actions: read`.
  Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py` fails on the constant test and on the mint body on the base tree.
- [ ] 1.2 Add `"actions": "read"` to `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` in `src/devops_cli/config/constants.py` (`:1863-1867`), with the keys in the order `actions`, `contents`, `issues`, `metadata` as `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` (`:1853-1860`) has them, and change the comment above it (`:1860-1862`) to name `actions: read` for `GET /repos/{repo}/actions/jobs/{id}` in `_failed_step_text` (`src/devops_cli/roadmap/incident.py:982`) and `GET /repos/{repo}/actions/jobs/{id}/logs` in `fetch_job_log` (`src/devops_cli/github/run_view.py:105`).
  Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/github/test_service_app_grant.py`

## 2. documents — The cluster page and ADR 0059 name actions read

- [ ] 2.1 Add `actions: read` to the permission list of the identity item of the `roadmap-incident` CronJob in `docs/CLUSTER.md` (`:345`), so the line names `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` with `contents: write`, `issues: write`, `metadata: read` and `actions: read` and no other permission.
  Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [ ] 2.2 Add one dated line at the end of `## Status History` of `docs/adr/0059-github-app-token-sets-and-write-guards.md`, after the 2026-12-25 line (`:52`), that names `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `actions: read` for the failed job and job log reads, and leave the body of the record and its `body-hash` as they are.
  Verification: `$ uv run pytest tests/invariants/test_adr_records.py` and `$ git grep -n -F 'actions: read' docs/adr/0059-github-app-token-sets-and-write-guards.md`
- [ ] 2.3 Run the openspec validation of the change, so the spec delta of `github-app-identity` holds the removed and the added requirement of the constant, the modified scenario of the incident step and the two added requirements.
  Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/github/test_service_app_grant.py` on the merged `main` and post in one comment on #12082 that the incident constant and the mint body hold the four permissions.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
- A live incident of a private repository that names the failed step and its error lines needs a red required check on `main` in that repository, which this change does not control. The constant test is the proof of this item.
