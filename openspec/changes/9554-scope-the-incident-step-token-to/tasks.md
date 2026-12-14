# Tasks: #9554

## 1. The incident token set and its scope (behavior)

- [ ] 1.1 Add the failing test `tests/github/test_incident_token_permissions.py`: assert that
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` equals `{"contents": "write", "issues": "write",
  "metadata": "read"}`; then, with the `app_identity` and `app_key` fixtures imported from
  `tests.github.test_github_app_identity` and `roadmap.incident.mode` set to `on`, patch
  `devops_cli.roadmap.steps.incident.run_incident_job` with a recorder that calls
  `github_token()` and returns an `IncidentRunResult`, run
  `run_incident_step("example-org/app", confirm=True)`, and assert that each
  `POST /app/installations/42/access_tokens` body asks for exactly the three permissions. On the
  base revision the mint asks for the 9-permission broad set, so the test fails.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py`
- [ ] 1.2 Add `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` to
  `src/devops_cli/config/constants.py` beside `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`,
  with a comment that names the call of each permission. Add the set to
  `SERVICE_PERMISSION_SETS` in `src/devops_cli/github/app_installation.py` after the pages-health
  entry, with a comment that names the incident step. Update
  `tests/github/test_service_app_grant.py`: import the constant, rename the test to ten mappings,
  add the constant to the end of `expected`, and assert `len(mappings) == 10`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/github/test_service_app_grant.py`
- [ ] 1.3 Import `token_permissions_scope` from `devops_cli.core.process` and
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` from `devops_cli.config.constants` in
  `src/devops_cli/roadmap/steps/incident.py`; enter
  `with token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS):` around the
  `run_incident_job` call in `run_incident_step`, after the mode `off` return.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/commands/test_roadmap_step_incident.py`
- [ ] 1.4 Extend `tests/roadmap/test_roadmap_incident.py::test_new_incident_issue_assigns_the_commander`
  to assert that the issue POST holds the incident labels `type/bug` and `scope/monitoring` beside
  the commander assignee.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py::test_new_incident_issue_assigns_the_commander`

## 2. Documents and manifest

- [ ] 2.1 Add one dated `Status History` line to
  `docs/adr/0059-github-app-token-sets-and-write-guards.md` after the 2026-12-12 line, of the form
  `2026-12-14: Fact out of date: the incident step mints only
  CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS, with contents: write so GitHub keeps the labels and
  the assignee of the issue POST (#9554).` Do not edit the body and do not remove the 2026-12-12
  line, because the body-hash test fails on a body edit and the ADR rules allow only an added line.
  Add one dated line to the `Status History` of
  `docs/adr/0069-the-incident-step-runs-outside-the-service-rounds.md`, because its Consequences
  say the token of the step asks for the permissions of the Service: `2026-12-14: Fact out of
  date: the token of the step asks for CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS, not the
  permissions of the Service (#9554).` Do not edit its body.
  Add `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` to the expected tuple of
  `tests/invariants/test_adr_records.py::test_adr_0059_keeps_all_token_sets_guards_and_restated_rules`.
  - Verification: `$ uv run pytest -q tests/invariants/test_adr_records.py`
- [ ] 2.2 Name `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` in the header comment of
  `k8s/devops/cronjob-roadmap-incident.yaml`, beside the sentence that names the App key and the
  step.
  - Verification: `$ git grep -n CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS k8s/devops/cronjob-roadmap-incident.yaml` and `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.3 Run the full gate.
  - Verification: `$ make lint` and `$ make test`

## Workflow follow-up

- Before the pull request is ready, run the incident step against a scratch repository with a token
  of the set and post in the pull request that the issue POST keeps its labels and the commander
  assignee. The plan chose `contents: write` from `src/devops_cli/github/client.py:1167`; if GitHub
  drops them, the set is wrong.
- Pending an agent: after the release of this change reaches the runner tag of the cluster, run
  `kubectl -n devops create job --from=cronjob/roadmap-incident roadmap-incident-manual`, then
  `kubectl -n devops logs job/roadmap-incident-manual` as soon as the Job finishes and no later
  than 1 hour after it finishes (the `ttlSecondsAfterFinished` of the Job), and post in one
  comment on #9554 the Job phase and the minted-token line. The Job phase is `Complete`, and the
  line `has a new installation token with these permissions:` holds `contents`, `issues` and
  `metadata`, and no `pull_requests`, `workflows`, `administration` or `repository_hooks`.
- Pending a person: a person merges the pull request after the owner approves the new incident
  token permission set in a comment. Only a person merges (SECURITY.md, Agent Steps).
