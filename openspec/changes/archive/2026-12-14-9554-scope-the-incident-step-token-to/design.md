# Design

## Context

See `proposal.md` - Why. `token_permissions_scope` (`src/devops_cli/core/process.py`) sets the
phase permission map that `active_token_permissions()` reads. Two paths mint with it: a
git or gh child through `_github_pin`, and a session request through `_lookup_session_token`. `configured_app(permissions=active_token_permissions())` then
sets `GitHubApp.permissions`, which `_token_permissions`
(`src/devops_cli/github/app_installation.py`) returns before it reads
`service.github_app.token_repository`. So a scope replaces both the roadmap jobs' set
and the metrics set of a token.

`run_incident_step` (`src/devops_cli/roadmap/steps/incident.py`) loads `roadmap.incident`,
returns in mode `off`, and calls `run_incident_job` (`src/devops_cli/roadmap/incident.py`) with
no scope. `run_pages_health` (`src/devops_cli/roadmap/steps/pages_health.py`) is the pattern: it
returns the skip in mode `off`, returns the dry run, and then enters
`token_permissions_scope(CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS)` around a private
`_audit_pages_health` that holds the run body.

The step sends 7 GitHub endpoints (`proposal.md` - Feasibility): 2 Contents reads, 2 Issues reads
and 3 Issues write rows, where the comment row groups a list, a create and an edit. It runs no
repository trigger and no SLO-budget trigger (`include_repo_triggers=False` and
`include_slo_triggers=False` in `run_incident_step`), so it reads no branch, check run, workflow
run or pull request. `GET /rate_limit` needs no permission.

`ROW_TOKEN_PERMISSIONS` is keyed by `ServiceRow` (`src/devops_cli/github/repo_ref.py`), which
has no incident member, so the due-table row `incident` has no entry there. The CronJob is not a
`ServiceRow`.

## Goals / Non-Goals

**Goals:**

- A run of `run_incident_step` in mode `on` mints each token with the incident set.
- The set holds only the permissions of the step's calls.
- `check_installation_grant()` checks the incident set at Service start.
- ADR 0059, the incident CronJob comment and `docs/CLUSTER.md` name the set.

**Non-Goals:**

- No repository-scoped token. `service.github_app.token_repository` holds one repository, and the
  env-tree read can name another one.
- No change to `ROW_TOKEN_PERMISSIONS`, to `ServiceRow`, or to the Service row `incident`.
- No change to the Alertmanager triggers, the write guards or `roadmap.incident.mode`.
- No new client method: `GitHubClient.add_assignees` (`src/devops_cli/github/client.py`)
  already sends the assignee write of #9613.

## Decisions

### 1. A dedicated constant, not a row of `ROW_TOKEN_PERMISSIONS`

`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` goes beside
`CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py`), and
`SERVICE_PERMISSION_SETS` (`src/devops_cli/github/app_installation.py`) gets one entry for it.
The CronJob is not a `ServiceRow`: `ServiceRow` (`repo_ref.py`) has no incident member, and
`ROW_TOKEN_PERMISSIONS` (`app_installation.py`) has no incident key. The pages-health step
uses the same shape: a dedicated constant and a `token_permissions_scope` call.

### 2. The set holds `contents: write`, not `contents: read`

The step creates the incident issue with its labels and the commander in one POST
(`raise_incident_alarm`). `GitHubClient.create_issue` records that GitHub drops the assignees with
no error when the caller has no push access ("Create an issue"), and the `roadmap-incident` spec
requires the POST to hold the commander (`openspec/specs/roadmap-incident/spec.md`).
A token with `contents: read` has no push access, so the set holds `contents: write`. The set still
drops `pull_requests` and `workflows` write, and `actions`, `checks`, `administration` and
`repository_hooks` read. The commit read of the env-tree timeline needs Contents read, which
`contents: write` includes.

The repository already records the behavior, so the plan chooses `contents: write`. If a live run
with a firing signal shows that `contents: read` keeps the labels and the assignee, a follow-up can
narrow the set, and no delivered requirement changes. This plan adds no test or scenario for the
clause: the POST body holds the labels and the commander whatever the token scope, so a fake cannot
observe the change, and a test would pass on the base revision too. A run with no signal sends no
GitHub request, so it cannot observe the clause. The issue criterion of a live check cannot observe
it without a firing signal.

### 3. The token stays an installation token with no repository name

`_token_permissions` returns `app.permissions` when a scope sets it, before it reads
`token_repository` (`app_installation.py`). The step reads releases and issues in `repo`,
and it reads `k8s/` commits in `roadmap.incident.env_tree_repo` when that setting names another
repository (`build_incident_timeline`). `service.github_app.token_repository` holds one repository
(`constants.py`), so a token that names the incident repository would lose the env-tree read.
The installation token reaches each repository of the installation.

### 4. The scope wraps `run_incident_job` after the mode `off` return

`run_incident_step` keeps its mode `off` return, and then enters
`token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS)` around the
`run_incident_job` call. The scope covers every mint of the run: the session, a git child and a gh
child all read `active_token_permissions()` (`core/process.py`). The module adds the import of
`token_permissions_scope` from `devops_cli.core.process`, and the constant joins the existing
`devops_cli.config.constants` import.

### 5. The test reads the mint body, not the context variable

`tests/github/test_incident_token_permissions.py` uses the `app_identity` fixture
(`tests/github/test_github_app_identity.py`), so the process acts as App 1001 on installation
42. The test sets `roadmap.incident.mode` to `on`, patches `run_incident_job` with a recorder that
calls `github_token()` and returns an `IncidentRunResult`, runs
`run_incident_step("example-org/app", confirm=True)`, and reads each
`POST /app/installations/42/access_tokens` body from `GitHubApiFake.sent`. On the base revision the
mint asks for the 9-permission broad set, so the test fails there. This follows the pages-health
test (`tests/github/test_github_app_identity.py`), which reads the mint body instead of
`active_token_permissions()`.

### 6. ADR 0059 and ADR 0069 get a `Status History` line only

The ADR body is fixed by `body-hash`
(`docs/adr/0059-github-app-token-sets-and-write-guards.md`). `docs/adr/README.md` allows an
accepted record to change only a status key, to add one dated `Status History` line for an
out-of-date fact, and to fix a broken link. `tests/docs/test_docs_adr_records.py` hashes the
body without the `Status History`. So the change adds one line after the last line, the 2026-12-12 line of #9469, and leaves
that line in place: the new line records the fact that replaces it. The constant is added to the
expected tuple of `tests/invariants/test_adr_records.py`, and the new line holds the constant, so
the test passes. ADR 0069 gets one line too, because its Consequences say the token of the step
asks for the permissions of the Service. Its body stays as it is.

### 7. The CronJob comment and the cluster document are tasks, not spec requirements

The comment of `k8s/devops/cronjob-roadmap-incident.yaml` names the set, and the sentence "The
identity" of the section Incident responder in `docs/CLUSTER.md` says the token asks for the
permissions of a process of the App that names no repository, which is out of date after this
change (rule 8). A manifest comment and a document sentence have no behavior, and the spec rules
refuse a scenario that reads such a file. The tasks name the files and prove them with `git grep`,
kubeconform and `tests/docs`.

## Rejected alternatives

- **A row of `ROW_TOKEN_PERMISSIONS` for the incident step.** `ServiceRow` has no incident member
  (`src/devops_cli/github/repo_ref.py`), so a row would need a new `ServiceRow` and would
  change the set of the due-table row `incident`. The pages-health step uses a dedicated constant
  (`src/devops_cli/config/constants.py`).
- **`contents: read` in the incident set.** GitHub drops the labels and the assignee of a new issue
  with no push access (`GitHubClient.create_issue`), and the spec requires the POST to
  hold the commander (`openspec/specs/roadmap-incident/spec.md`).
- **`contents: read` and a second write that adds the labels and the assignee after the issue
  opens.** It changes the delivered requirement that the issue POST holds the commander
  (`openspec/specs/roadmap-incident/spec.md`) and needs a new client method for the labels.
  `GitHubClient.add_assignees` (`src/devops_cli/github/client.py`) covers only the assignee.
- **A token that names the incident repository.** `service.github_app.token_repository` holds one
  repository (`src/devops_cli/config/constants.py`), and the env-tree read can name another
  repository (`build_incident_timeline`), so the token would lose that read.
- **Edit the token-set list of the ADR body.** `tests/docs/test_docs_adr_records.py` hashes
  the body without the `Status History`, and `docs/adr/README.md` allows only an added dated
  line. The body-hash test would fail.
- **Extend `tests/github/test_github_app_identity.py`.** A new file keeps the incident constant and
  its step test together, as the pages-health test sits beside the identity tests today
  (`tests/github/test_github_app_identity.py`).
- **Test only `active_token_permissions()`.** It proves that the context variable is set, not that
  the mint asks GitHub for the set. The pages-health test reads the request body
  (`tests/github/test_github_app_identity.py`), and this change does the same.
- **Mint with `mint_row_installation_token`.** The incident step has no `ServiceRow`, and the
  helper fills no entry of the per-set token cache `_github_tokens` of
  `src/devops_cli/core/process.py`, so the session and the children of the run would still mint the
  broad set.

## Risks / Trade-offs

- **GitHub could keep the labels and the assignee with `contents: read`, so the set is wider than
  necessary.** → The repository records the drop without push access (`GitHubClient.create_issue`), and the
  live run with a firing signal can show the POST. If `contents: read` keeps them, a follow-up can
  narrow the set.
- **The step loses `actions` and `checks` read.** → The step runs no repository trigger
  (`run_incident_step`), so it reads no check run or workflow run.
- **The step loses `administration` and `repository_hooks` read.** → No step of the CronJob reads a
  hook or the traffic, and `_token_permissions` gives the metrics set only to a token that names no
  repository (`app_installation.py`).
- **The env-tree read names a second repository.** → The token names no repository, so the
  installation token reaches each repository of the installation.
- **A future change adds a GitHub call with a permission outside the set.** → The test asserts the
  exact 3 entries and the step's mint body, so the widening fails the suite.
- **The step could send a call that the set refuses in the cluster.** → The post-merge Job check is a
  smoke check: the Job phase is `Complete` and the log has no HTTP 403 or HTTP 422 line. A run with
  no signal sends no GitHub request, so the check covers the live token only if the `signals` list
  of the JSON line is not empty.

## Migration Plan

No setting, command or message changes, so the change takes effect with the release that carries
it. A rollback is a revert of the change, which widens the token again; no data or state changes.
The CronJob keeps its schedule and its `--confirm` argument.

## Open Questions

None.
