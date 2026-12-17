# Tasks

## 1. Ask for Variables read in the read token set

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `tests/github/test_service_app_grant.py`, `tests/github/test_github_app_identity.py`, `tests/github/onboard/test_service_onboard.py`. Changes: `tests/github/test_service_app_grant.py`, `tests/github/test_github_app_identity.py`, `tests/github/onboard/test_service_onboard.py`, `src/devops_cli/config/constants.py`.

- [ ] 1.1 Write the failing tests first. In `tests/github/test_service_app_grant.py`, add a test that reads `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` and asserts that both hold `"actions_variables": "read"`. Add `"actions_variables": "read"` to `DRIFT_PERMISSIONS` in `tests/github/test_github_app_identity.py:66` and to `_ONBOARD_PERMISSIONS` in `tests/github/onboard/test_service_onboard.py:67`, so the exact-body tests of the drift and onboard sets assert the new request body. On the base, the new test and the three tests that assert these bodies fail because the constants lack the entry.
  - Verification: `$ uv run pytest -n 4 tests/github/test_service_app_grant.py tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py` (fails before 1.2, passes after)
- [ ] 1.2 Add `"actions_variables": "read"` to `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` in `src/devops_cli/config/constants.py` in sorted order, after `"actions"`, and name Variables read in the comment of the read set. Do not edit `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` or `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: their spreads inherit the entry.
  - Verification: `$ uv run pytest -n 4 tests/github/test_service_app_grant.py tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py tests/commands/test_gh_app_token.py tests/k8s/test_github_settings_drift.py tests/git/test_git_operations.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py tests/github/test_service_app_grant.py tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py`

## 2. Allow github_actions_variable in the converge counts check

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/tf/converge.py`, `tests/tf/test_converge.py`. Changes: `tests/tf/test_converge.py`, `src/devops_cli/config/constants.py`.

- [ ] 2.1 Write the failing tests first in `tests/tf/test_converge.py`, modeled on `test_counts_rule_allows_vulnerability_alerts_update_and_create_but_refuses_delete`. With the address `'module.repository["devops-cli"].github_actions_variable.client_id'`: the type is in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`; a plan with one `update` gives `refused_resources(...) == []`, `counts.change == 1`, and `require_allowed_counts` does not raise; a plan with one `delete` gives `refused_resources(...) == [f"destroy {address}"]`; a plan with `["delete", "create"]` holds the destroy. Add an end-to-end test with the `host`, `rulesets` and `run` fixtures: an `update` plan applies once and reports `result.counts.change == 1`, and a `delete` plan raises `TFConvergeError` naming the address with `host.tofu("apply") == []`. On the base, the new tests fail because the allow-list lacks the type.
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py` (fails before 2.2, passes after)
- [ ] 2.2 Add `"github_actions_variable"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` in `src/devops_cli/config/constants.py` in sorted order. Change no line of `src/devops_cli/tf/converge.py`; `refused_resources` keeps its delete rule.
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
  - Verification: `$ uv run ruff check src/devops_cli/config/constants.py tests/tf/test_converge.py`

## 3. Document the permission and the allowed resource type

Kind: documents. Reads: `SECURITY.md`, `docs/CLUSTER.md`, `docs/repos/onboard.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`, `src/devops_cli/config/constants.py`. Changes: `SECURITY.md`, `docs/CLUSTER.md`, `docs/repos/onboard.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.

- [ ] 3.1 Add `github_actions_variable` to the allowed resource types list in `SECURITY.md:91`. In `docs/CLUSTER.md:44` (Roadmap service), add `Variables read` to the repository permission list of the App permissions paragraph and say that the read set (the Service read token and the token of `devops-settings-reader`) and the drift set ask for it, because GitHub refuses a token with HTTP 422 when the installation does not grant the permission. In `docs/repos/onboard.md:121`, add Variables to the read permissions of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`. Add at the end of `## Status History` of `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md` the line `2026-12-16: Fact out of date: CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES includes github_actions_variable (#10350).` and leave the ADR body unchanged. Write the prose in ASD-STE100.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10350-read-and-converge-the-actions-variable/proposal.md`. Changes: none.

- [ ] 4.1 Run the targeted tests of the change together and validate the change.
  - Verification: `$ uv run pytest -n 4 tests/github/test_service_app_grant.py tests/github/test_github_app_identity.py tests/github/onboard/test_service_onboard.py tests/tf/test_converge.py tests/invariants/test_adr_records.py tests/docs/test_docs_adr_records.py`
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 10350-read-and-converge-the-actions-variable --strict`

## Workflow follow-up

- Pending an agent: after the release that contains this change is deployed, run `devops tf plan tf/github/dan-petty-private` from a clean checkout of `main` of `dan-petty/homelab`, and post in one comment on the item the exit code and that the token mint of `devops-settings-reader` gave no HTTP 422 and the plan read `github_actions_variable` with no HTTP 403. On an HTTP 422, name in the comment the installation that lacks Variables read.
- Pending an agent: after that release is deployed and dan-petty/homelab#1610 adds `tf/github/dan-petty-private` to `tf.stacks`, read the logs of the next run of CronWorkflow `devops/github-settings-drift`, and post in one comment on the item that the `plan-stack` step of the root read the variable with no HTTP 403.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
