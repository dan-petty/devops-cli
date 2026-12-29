# Proposal

## Why

The incident step reads the failed Actions job and its log for a red required check (#11588, #11616, both closed), and both reads need the GitHub App permission `actions: read`. The step mints its token from `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, which holds only `contents: write`, `issues: write` and `metadata: read`, so in a private repository GitHub answers HTTP 403 to both reads and the incident body says `failed step not available` and `log is not available` with no cause (#12082). The check of plans of #12055 (closed) found the gap in the plan of #11616.

## What Changes

- `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` in `src/devops_cli/config/constants.py` gains `"actions": "read"`, so it holds `contents: write`, `issues: write`, `metadata: read` and `actions: read` and no other permission. Its comment names the two reads of that permission: `GET /repos/{repo}/actions/jobs/{id}` in `_failed_step_text` (`src/devops_cli/roadmap/incident.py:982`) and `GET /repos/{repo}/actions/jobs/{id}/logs` in `fetch_job_log` (`src/devops_cli/github/run_view.py:105`).
- `tests/github/test_incident_token_permissions.py` asserts the four permissions: the expected mapping gains `"actions": "read"`, and the test names and docstrings say four, not three.
- The living requirement of `github-app-identity` "The incident constant holds the three permissions" is removed and replaced by "The incident constant holds the four permissions", which states the four keys, because a `MODIFIED` block keeps the scenario names of the current spec and that scenario name states the count too; the requirement "The incident step asks for the incident permissions" states the four permissions of the minted token. Two requirements are added: one for the identity item of `docs/CLUSTER.md`, one for the new dated `Status History` line of ADR 0059.
- `docs/CLUSTER.md` line 345 (the identity item of the `roadmap-incident` CronJob) lists `actions: read` beside the three permissions.
- ADR 0059 gains one dated `Status History` line that names `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` and `actions: read` for the failed job and log reads. Its body stays unchanged, because the invariant `body-hash` fixes the body.

The token request of the incident step is a behavior that a consumer observes (its permissions and the body of the incident issue), so the change carries a spec delta. The App installation grants Actions read already (`docs/CLUSTER.md:44`, and `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` holds `actions: read` at `src/devops_cli/config/constants.py:1853`), so no manifest, no installation grant and no App setting changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-app-identity`: the requirement "The incident constant holds the three permissions" is removed and replaced by "The incident constant holds the four permissions", which holds `actions: read`; the scenario of "The incident step asks for the incident permissions" asks for the four permissions; and two requirements are added for the `docs/CLUSTER.md` identity item and the new ADR 0059 `Status History` line.

## Impact

- `src/devops_cli/config/constants.py` (the incident set and its comment).
- `tests/github/test_incident_token_permissions.py`.
- `docs/CLUSTER.md`, `docs/adr/0059-github-app-token-sets-and-write-guards.md`.
- No command, option, setting, manifest, workflow or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

Confirmed in the working tree. `src/devops_cli/config/constants.py:1863-1867` holds `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` as `contents: write`, `issues: write`, `metadata: read`, with no `actions` key. `run_incident_step` wraps `run_incident_job` in `token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS)` (`src/devops_cli/roadmap/steps/incident.py:129`), so every read of the step uses a token of that set. The two reads are `session.rest("GET", f"/repos/{repo}/actions/jobs/{job_id}")` in `_failed_step_text` (`src/devops_cli/roadmap/incident.py:982`) and `gh api repos/{repo}/actions/jobs/{job_id}/logs` in `fetch_job_log` (`src/devops_cli/github/run_view.py:105`). A failed read of the job returns the text `failed step not available` (`incident.py:985`) and a failed or empty log read returns `log is not available` (`incident.py:1012`), which is the body that the issue reports. The two other sets that read Actions objects hold `actions: read` (`constants.py:1853`, and `docs/CLUSTER.md:44` lists Actions read among the App's repository permissions), so the installation grants the permission and the App needs no change. `tests/github/test_incident_token_permissions.py:25-36` asserts the three-permission mapping, `openspec/specs/github-app-identity/spec.md:442-448` holds the requirement "The incident constant holds the three permissions", and `docs/CLUSTER.md:345` lists the three permissions for the constant. The body of ADR 0059 is fixed by `body-hash` (`src/devops_cli/docs/adr_records.py:3`, `:210-213`), and its `Status History` already holds a line per later fact (`docs/adr/0059-github-app-token-sets-and-write-guards.md:51`).

The issue is open in the snapshot, as its `status/ready` label shows. No live read of a private repository is needed: the gap is in the constant that the step sends in its token request, and the test of the constant proves the request offline.

## Existing Tool Considered

The alternatives check of the card (2026-12-29) records the verdict `none` with no tool: no open tool or library changes the GitHub App permission set of this project's `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`. The change edits that constant, its spec requirements, a test, the `Status History` of ADR 0059 and one item of `docs/CLUSTER.md`.

Written cost: one key in a constant, 1 comment, 2 test names and 1 mapping in one test file, 4 document lines, about 5,000 tokens and under half an hour elapsed, and the same again to keep and fix it while the incident step changes. That is less than the cost of a wrapper around an external tool.

Internal code the change deletes: none.

## Dependencies

None. `openspec list` lists 2 changes: this one and `10170-warning-alert-roadmaptoolerrorsrise`, which touches only `roadmap-ask-tools` and names no requirement of `github-app-identity`.
