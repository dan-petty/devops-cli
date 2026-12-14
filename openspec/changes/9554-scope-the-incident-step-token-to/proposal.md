# Proposal: #9554

## Why

The incident step of CronJob `roadmap-incident` mints its GitHub App tokens with no phase scope,
so each token asks for the roadmap jobs' broad set and the metrics set: `contents`, `pull_requests`
and `workflows` write, and `repository_hooks` and `administration` read. `roadmap.incident.mode`
is `on` and the CronJob passes `--confirm`, so the step can write to GitHub every 10 minutes with a
token that can push commits, change pull requests and workflow files, and read the hooks and the
traffic, where it sends only release and commit reads, issue search and assignee reads, and issue,
assignee and comment writes (#9554).

## What Changes

- Add `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` to `src/devops_cli/config/constants.py`:
  `contents: write`, `issues: write` and `metadata: read`, with a comment that names the call of
  each permission. `contents: write` keeps the labels and the commander assignee of the issue POST,
  because GitHub drops them with no error when the caller has no push access.
- Add the set to `SERVICE_PERMISSION_SETS`, so `check_installation_grant()` checks it. The
  installation grants each permission already, so the grant of the App does not change.
- Run `run_incident_step` in
  `token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS)` around
  `run_incident_job`, as `run_pages_health` does, so a run in mode `on` with `--confirm` asks for
  the incident set in place of the broad set.
- Add `tests/github/test_incident_token_permissions.py`: the constant's three entries, and a run
  in mode `on` with `confirm=True` whose mint asks for exactly the incident set. Update
  `tests/github/test_service_app_grant.py` to expect ten mappings.
- Add one dated `Status History` line to ADR 0059 that names the set and the reason for
  `contents: write`. Add one line to ADR 0069, because its Consequences say the token of the step
  asks for the permissions of the Service. Name the constant in
  `tests/invariants/test_adr_records.py`.
- Name the set in the comment of `k8s/devops/cronjob-roadmap-incident.yaml`, and fix the sentence
  "The identity" of the section Incident responder in `docs/CLUSTER.md`, which says the token asks
  for the permissions of a process of the App that names no repository.
- No setting, command or message changes. The only manifest change is a comment in the incident
  CronJob. The change fits one pull request.

A token scope is observable behavior of the step, so the change carries spec deltas in
`github-app-identity`, as the pages-health set of #8889 does. The ADR line and the CronJob comment
record the set that the step asks for.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-app-identity`: the incident step asks for its own token set in place of the roadmap jobs'
  set and the metrics set; the constant and the installation grant check hold the set; ADR 0059
  records the set.

## Impact

- Before this change a token that names no repository asks for 9 permissions. After it the incident
  step asks for 3: `contents: write`, `issues: write` and `metadata: read`. The step loses
  `pull_requests` and `workflows` write, and `actions`, `checks`, `administration` and
  `repository_hooks` read.
- No permission is new to the installation: the union of the sets already holds `contents: write`,
  `issues: write` and `metadata: read`, so `check_installation_grant()` reads no new grant.
- The App key stays in the pod. A process that holds the key can mint a broader token anyway, and
  no function of the step asks for one after this change.
- A run in mode `on` with `--confirm` still writes only issues, assignees and comments.
- No setting, command or message changes. The CronJob comment changes, and the CronJob keeps its
  `--confirm` argument.

## Feasibility

- `git grep -n token_permissions_scope -- src/devops_cli/roadmap/steps/incident.py
  src/devops_cli/roadmap/incident.py src/devops_cli/commands/roadmap_step_incident.py` prints no
  line and exits 1 on this tree (2026-12-14), so no function of the step enters a scope.
  `run_incident_step` (`src/devops_cli/roadmap/steps/incident.py`) loads
  `roadmap.incident`, returns in mode `off`, and calls `run_incident_job`
  (`src/devops_cli/roadmap/incident.py`) with no scope.
- `uv run python -c` reading `CONST_GITHUB_APP_TOKEN_PERMISSIONS` with
  `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` prints 9 entries: `issues`, `pull_requests`,
  `contents` and `workflows` write, and `checks`, `actions`, `metadata`, `repository_hooks` and
  `administration` read (both in `src/devops_cli/config/constants.py`). The same command
  prints `len(SERVICE_PERMISSION_SETS) == 9` (`src/devops_cli/github/app_installation.py`).
  `_token_permissions` (`src/devops_cli/github/app_installation.py`) returns that union when
  `app.permissions` is None and `service.github_app.token_repository` is empty.
- CronJob `roadmap-incident` sets no `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`
  (`k8s/devops/cronjob-roadmap-incident.yaml`), and ConfigMap `devops-cli-config` sets no
  `service.github_app.token_repository` (`k8s/devops/configmap.yaml`). ConfigMap
  `devops-cli-config` sets `roadmap.incident.mode` to `"on"` and `roadmap.incident.commander` to
  the owner, and the CronJob passes `--confirm`.
- The step sends 7 GitHub endpoints. `GET /repos/{repo}/releases?per_page=5` and
  `GET /repos/{env_tree_repo}/commits?path=k8s` (`build_incident_timeline` in
  `src/devops_cli/roadmap/incident.py`) read Contents. `GET /search/issues`
  (`GitHubClient.search_issue_bodies`) and `GET /repos/{repo}/assignees/{login}`
  (`GitHubClient.can_be_assigned`) read Issues. `POST /repos/{repo}/issues`
  (`GitHubClient.create_issue`, from `raise_incident_alarm`),
  `POST /repos/{repo}/issues/{number}/assignees` (`GitHubClient.add_assignees`) and the list,
  create and edit of issue comments (`post_client_job_comment`, with
  `GitHubClient.create_issue_comment` and `GitHubClient.update_issue_comment`) need Issues read for
  the list and Issues write for the create and the edit, which `issues: write` covers. `GET
  /rate_limit` needs no permission. The assignee write of #9613
  is in this tree, so the table holds 7 rows and not the 6 of the issue body.
- ADR 0059 has a fixed `body-hash` (`docs/adr/0059-github-app-token-sets-and-write-guards.md`).
  `docs/adr/README.md` allows an accepted record to change only a status key, to add one
  dated `Status History` line for an out-of-date fact, and to fix a broken link.
  `tests/docs/test_docs_adr_records.py` hashes the body without the `Status History`. So this
  change adds a `Status History` line and does not add the set to the body's token-set list, which
  the body-hash test would refuse.

## Existing Tool Considered

`gidgethub` (`https://github.com/gidgethub/gidgethub`, Apache-2.0) is in use: it sends the
installation-token POST and carries the JWT and the token on each request. Its helper takes no
permissions argument, so the incident permission set, the grant-check entry, the scope wrapper and
the test that reads each mint body are repository work. This change deletes no internal code. The
written cost to build and keep it is about 50k agent tokens and 1 hour (issue body).
