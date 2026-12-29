# Design

## Context

See proposal.md — Why. The current state that shapes the approach:

- `CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` is a dict at `src/devops_cli/config/constants.py:1863-1867` with the comment at `:1860-1862` above it. The keys are `contents`, `issues` and `metadata`.
- `run_incident_step` enters `token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS)` once, around `run_incident_job` (`src/devops_cli/roadmap/steps/incident.py:129`). Both reads of the failed check run inside that scope: `_failed_step_text` sends `GET /repos/{repo}/actions/jobs/{job_id}` (`src/devops_cli/roadmap/incident.py:982`) and `fetch_job_log` sends `gh api repos/{repo}/actions/jobs/{job_id}/logs` through a child `gh` that holds the scoped `GH_TOKEN` (`src/devops_cli/github/run_view.py:105`).
- Both reads fail into a text of the incident body: `failed step not available` (`incident.py:985`) and `log is not available` (`incident.py:1012`).
- The other two sets that read Actions objects hold `"actions": "read"`: `CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS` at `src/devops_cli/config/constants.py:1853`, and `docs/CLUSTER.md:44` lists Actions read among the App's repository permissions. The installation therefore grants it, and `required_installation_permissions` of `SERVICE_PERMISSION_SETS` already holds it.
- The constant is in `SERVICE_PERMISSION_SETS` (`src/devops_cli/github/app_installation.py:494-495`), so `check_installation_grant` covers the new key.
- `openspec/specs/github-app-identity/spec.md:432-448` holds the requirements "The incident step asks for the incident permissions" and "The incident constant holds the three permissions", each with one scenario that names the three permissions.
- `tests/github/test_incident_token_permissions.py:25-36` asserts the mapping in `_EXPECTED_INCIDENT_PERMISSIONS` and checks the mint body of `run_incident_step` with a GitHub fake (`:39-60`). `tests/github/test_service_app_grant.py:64-88` asserts the order of `SERVICE_PERMISSION_SETS` and compares the mappings by identity, so a changed key of the constant keeps that test green.
- `docs/adr/0059-github-app-token-sets-and-write-guards.md:51` holds the 2026-12-14 `Status History` line of the incident set; the body above `## Status History` is fixed by the `body-hash` of the front matter (`src/devops_cli/docs/adr_records.py:3`, `:210-213`).
- `docs/CLUSTER.md:345` is the identity item of the `roadmap-incident` CronJob and lists the three permissions.

## Goals / Non-Goals

**Goals:**

- The token request of the incident step holds `contents: write`, `issues: write`, `metadata: read` and `actions: read`, and no other permission.
- The living requirement, the test, ADR 0059 and `docs/CLUSTER.md` name the same four permissions.

**Non-Goals:**

- No change to the incident job, to the reads, or to the text of the incident body. The two reads already ask for the failed job and its log; only the permission of the token is wrong.
- No change to the installation grant, the App, a manifest or a workflow. The installation grants Actions read already (`docs/CLUSTER.md:44`).
- No live incident of a private repository. The test that proves the token request runs offline.

## Decisions

### 1. Add `actions: read` to the incident constant

`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` gains `"actions": "read"`, and its comment
(`src/devops_cli/config/constants.py:1860-1862`) names the two reads of that permission: the failed
job read of `_failed_step_text` (`src/devops_cli/roadmap/incident.py:982`) and the job log read of
`fetch_job_log` (`src/devops_cli/github/run_view.py:105`). The set keeps its other three keys
unchanged, including `contents: write`, which ADR 0059 records for the labels and the assignee of
the issue POST.

### 2. The spec requirement of the constant is removed and replaced by a four-permission one

The requirement name "The incident constant holds the three permissions" and its scenario name
"The constant holds the three permissions" state the count of keys, so both must change. A
`RENAMED` entry changes the requirement header only, and a `MODIFIED` block keeps the scenario
names of the current requirement: `openspec validate --strict` of `@fission-ai/openspec` 2.4.2
reports `MODIFIED "The incident constant holds the four permissions" omits scenario(s) the current
spec still has: "The constant holds the three permissions"` (`diffScenarioNames` in
`dist/core/parsers/requirement-blocks.js:519-546`, called at `dist/core/validation/validator.js:686`).
So the delta removes "The incident constant holds the three permissions" under
`## REMOVED Requirements` with a reason and a migration line, and adds "The incident constant
holds the four permissions" with the scenario "The constant holds the four permissions" under
`## ADDED Requirements`. Archive takes the old block out and appends the new requirement at the
end of `openspec/specs/github-app-identity/spec.md`, which moves one requirement within the file
and changes none of the others. The requirement "The incident step asks for the incident
permissions" keeps its name and its scenario name, so a `MODIFIED` block updates its text and its
scenario to the four permissions.

### 3. ADR 0059 gains a `Status History` line and keeps its body

The body of ADR 0059 names no incident permission list, and the invariant `body-hash` fixes it:
`src/devops_cli/docs/adr_records.py:3` defines the body as the text with no front matter and no
`Status History` section, and `:210-213` reports a changed body. A new dated line at the end of
`## Status History`, after the 2026-12-25 line at `:52`, records that the incident set now holds
`actions: read` for the failed job and log reads. The existing test
`tests/invariants/test_adr_records.py:87` asserts that the text of ADR 0059 holds
`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS`, which the new line keeps true.

### 4. `docs/CLUSTER.md` line 345 lists the fourth permission

The identity item of the `roadmap-incident` CronJob names the constant and its three permissions
(`docs/CLUSTER.md:345`). It gains `actions: read` in the same parenthesised list, so the document
matches the constant after the change.

## Rejected alternatives

- **Mint a second token inside the incident step with `actions: read`.** Both reads run in the one `token_permissions_scope` of `run_incident_step` (`src/devops_cli/roadmap/steps/incident.py:129`), so a second scope adds a second exchange and splits one permission set across two constants that `openspec/specs/github-app-identity/spec.md:442` holds together. The issue asks for the fourth key of the one constant.
- **Edit the body of ADR 0059 to name the four permissions.** `src/devops_cli/docs/adr_records.py:210-213` refuses a changed body against `body-hash: 1f07400fdf9b806f29522b8c17a25b674d2608c0787bc89f2ea5a6564bf7899f`, and `tests/invariants/test_adr_records.py:24-27` runs that check through `record_problems`. The record keeps a `Status History` line per later fact (`docs/adr/0059-github-app-token-sets-and-write-guards.md:47-52`).
- **Keep the requirement name "The incident constant holds the three permissions" and change only its text.** The name states a count that the four keys contradict, and the delta already replaces the requirement.
- **Rename the requirement with a `RENAMED` entry and change its text with `MODIFIED`.** The scenario name "The constant holds the three permissions" would stay and contradict the four keys, and a `MODIFIED` block that renames it to "The constant holds the four permissions" is refused by `openspec validate --strict`: `github-app-identity/spec.md: MODIFIED "The incident constant holds the four permissions" omits scenario(s) the current spec still has: "The constant holds the three permissions"`.
- **Change `k8s/devops/cronjob-roadmap-incident.yaml`.** The manifest holds only a comment that names the constant (`:18`) and no permission list; the token is minted at run time from the constant.

## Risks / Trade-offs

- **The token can read the Actions jobs and logs of every repository of the installation.** That is the permission that the two reads need, and the set gains one read key on an existing read-only share of the set: the incident token holds no other Actions permission and writes no workflow. The installation grants Actions read already (`docs/CLUSTER.md:44`).
- **The proof is offline.** The test asserts the requested permissions, not a successful read of a private repository. A live incident of a private repository names the failed step only when such a check fails; the after-merge command `uv run pytest -n 4 tests/github/test_incident_token_permissions.py` on `main` confirms the constant and the mint body.

## Open Questions

- Should the incident step name the cause in the body when a read of the failed job or the log fails with HTTP 403? Today the body says `failed step not available` and `log is not available` with no cause (`src/devops_cli/roadmap/incident.py:985`, `:1012`). That is a separate behavior, and this change only adds the permission that the two reads need.
