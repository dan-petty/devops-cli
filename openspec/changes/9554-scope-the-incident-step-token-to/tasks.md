# Tasks: #9554

## 1. The incident token set and its scope (behavior)

- [ ] 1.1 Add the failing test `tests/github/test_incident_token_permissions.py`. Import `github_token` from `devops_cli.core.process`, `IncidentRunResult` from
  `devops_cli.roadmap.incident`, `run_incident_step` from `devops_cli.roadmap.steps.incident`,
  `GitHubApiFake` from `tests.support.fakes.github` (under `TYPE_CHECKING`), and `MINT`,
  `_installation_token`, `app_identity` and `app_key` from
  `tests.github.test_github_app_identity` (each fixture import carries `# noqa: F401` and the
  `app_identity` parameter carries `# noqa: F811`, as `tests/roadmap/test_roadmap_resolve_answer.py`
  does for `git_repo`, so `ruff --fix` keeps them). The test asserts that
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` equals `{"contents": "write", "issues": "write",
  "metadata": "read"}`; that test imports the constant inside its body, so the other test still
  runs on the base revision. A second test takes the `config` and `app_identity` fixtures; the
  `app_identity` fixture already sets `service.github_app`. It calls
  `config(roadmap={"incident": {"mode": "on"}})` and
  `app_identity.route("POST", MINT, _installation_token("ghs_inc", timedelta(hours=1)))`, because
  the fake answers HTTP 404 to a mint with no route. It patches
  `devops_cli.roadmap.steps.incident.run_incident_job` with a recorder that calls
  `devops_cli.core.process.github_token()` and returns `IncidentRunResult(mode="on")`, runs
  `run_incident_step("example-org/app", confirm=True)`, collects each request of `app_identity.sent`
  with method `POST` and path `MINT`, asserts that the list is not empty, and asserts that
  `json.loads(request.content)["permissions"]` of each equals the three permissions. On the base
  revision the mint asks for the 9 permissions of the broad set, so the test fails for that reason.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py`
- [ ] 1.2 Add `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` to
  `src/devops_cli/config/constants.py` beside `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS`,
  with a comment that names the call of each permission. Add the set to
  `SERVICE_PERMISSION_SETS` in `src/devops_cli/github/app_installation.py` after the pages-health
  entry and to its `devops_cli.config.constants` import, with a comment that names the incident step. Update
  `tests/github/test_service_app_grant.py`: import the constant, rename the test to ten mappings and fix its docstring,
  add the constant to the end of `expected`, and assert `len(mappings) == 10`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/github/test_service_app_grant.py`
- [ ] 1.3 Import `token_permissions_scope` from `devops_cli.core.process` and
  `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` from `devops_cli.config.constants` in
  `src/devops_cli/roadmap/steps/incident.py`; enter
  `with token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS):` around the
  `run_incident_job` call in `run_incident_step`, after the mode `off` return.
  - Verification: `$ uv run pytest -n 4 tests/github/test_incident_token_permissions.py tests/commands/test_roadmap_step_incident.py`

## 2. Documents and manifest

- [ ] 2.1 Add one dated `Status History` line to
  `docs/adr/0059-github-app-token-sets-and-write-guards.md` after its last line, of the form
  `2026-12-14: Fact out of date: the incident step mints only
  CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS, with contents: write so GitHub keeps the labels and
  the assignee of the issue POST (#9554).` Do not edit the body and do not remove an earlier
  line, because the body-hash test fails on a body edit and the ADR rules allow only an added line.
  Add one dated line to the `Status History` of
  `docs/adr/0069-the-incident-step-runs-outside-the-service-rounds.md`, because its Consequences
  say the token of the step asks for the permissions of the Service: `2026-12-14: Fact out of
  date: the token of the step asks for CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS, not the
  permissions of the Service (#9554).` Do not edit its body; the
  Status History of ADR 0069 holds plain lines with no leading dash, so the new line has none.
  Add `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` to the expected tuple of
  `tests/invariants/test_adr_records.py::test_adr_0059_keeps_all_token_sets_guards_and_restated_rules`.
  - Verification: `$ uv run pytest -q tests/invariants/test_adr_records.py`
- [ ] 2.2 Name `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` in the header comment of
  `k8s/devops/cronjob-roadmap-incident.yaml`, beside the sentence that names the App key and the
  step.
  - Verification: `$ git grep -n CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS k8s/devops/cronjob-roadmap-incident.yaml` and `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.3 Fix the sentence "The identity" of the section Incident responder in `docs/CLUSTER.md`:
  it says the token asks for the permissions of a process of the App that names no repository.
  Replace it with the 3 permissions of `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`. A wide
  `git grep` finds no other document that makes the claim.
  - Verification: `$ git grep -n "permissions of a process of the App" -- docs SECURITY.md README.md`
    prints nothing, and `$ uv run pytest -q tests/docs`
- [ ] 2.4 Run the full gate.
  - Verification: `$ make lint` and `$ make test`

## Workflow follow-up

- The proof of the token set is the mint-body test of task 1.1. The live Job check below is a smoke
  check only. A run with no signal sends no GitHub request (`run_incident_step` returns before any
  call) and mints no token, so it proves nothing about the token and ends `Complete` on the base
  revision too. `devops roadmap step incident` has no option to inject a signal.
- No test can observe the clause that the issue POST keeps its labels and the commander assignee,
  because the POST body holds them whatever the token scope in a fake. The plan chose
  `contents: write` from the note in `GitHubClient.create_issue`. Only if a signal fires on a live
  run, post in the pull request whether the issue it opened has its labels and the commander.
- Pending an agent: after the release of this change reaches the runner tag of the cluster, run
  `kubectl -n devops create job --from=cronjob/roadmap-incident roadmap-incident-manual`, then
  `kubectl -n devops logs job/roadmap-incident-manual` as soon as the Job finishes and no later
  than 1 hour after it finishes (the `ttlSecondsAfterFinished` of the Job), and post in one
  comment on #9554 the Job phase. The Job phase is `Complete` and its log holds no HTTP 403 or
  HTTP 422 line. If the JSON line of the log shows a non-empty `signals` list, the check also
  covers the live token. If it shows an empty list, the check proves nothing about the token.
- Pending a person: a person merges the pull request after the owner approves the new incident
  token permission set in a comment. Only a person merges (SECURITY.md, Agent Steps).
