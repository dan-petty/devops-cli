# Design

## Context

- `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` holds 9 keys and no `actions_variables` (`src/devops_cli/config/constants.py:1756-1766`). `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` spreads it (`:1778-1782`) and `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS` spreads the drift set (`:1789-1794`). `uv run python -c` over the constants on this checkout gave 9 keys for the read set, 9 for the drift set and 10 for the onboard set.
- The read set is the token set of the agent plan and drift runs (`reader_github_env`, `src/devops_cli/tf/access.py:216-255`) and of the Service choice of `devops gh app-token` (`src/devops_cli/github/app_token.py:144-145`). The drift Job uses the drift set (`src/devops_cli/tf/access.py:305-309`).
- `SERVICE_PERMISSION_SETS` holds the read set and the drift set (`src/devops_cli/github/app_installation.py:472-492`), and `check_installation_grant` (`:620`) compares the union of the sets with the grant of each installation at Service start (`src/devops_cli/commands/serve.py:136,200`).
- `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` holds 5 resource types (`src/devops_cli/config/constants.py:2957-2964`). `refused_resources` permits a `create` or `update` only for these types and always refuses a `delete` or a replace (`src/devops_cli/tf/converge.py:295-312`).
- GitHub documentation "Permissions required for GitHub Apps" (fetched 2026-12-16) names the repository permission key `actions_variables` with title "Variables", with `read` for `GET /repos/{owner}/{repo}/actions/variables` and `GET /repos/{owner}/{repo}/actions/variables/{name}`. The provider source `github/resource_github_actions_variable.go` of `integrations/terraform-provider-github` defines `resourceGithubActionsVariable`, the resource type `github_actions_variable`.
- The exact-body tests of the drift and onboard sets are `DRIFT_PERMISSIONS` (`tests/github/test_github_app_identity.py:66-77`, asserted at `:186-196`) and `_ONBOARD_PERMISSIONS` (`tests/github/onboard/test_service_onboard.py:67-78`, asserted at `:577`). The converge allow-list test pattern is `test_counts_rule_allows_vulnerability_alerts_update_and_create_but_refuses_delete` (`tests/tf/test_converge.py:485-522`).

## Goals / Non-Goals

**Goals:**

- Add `"actions_variables": "read"` to `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, so the read set, the drift set and the onboard set ask for it.
- Add `"github_actions_variable"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`, so a `create` or `update` of the resource passes the counts check and a `delete` or replace stays refused.
- Cover both with offline tests.
- Name the permission and the resource type in the living documents.

**Non-Goals:**

- Change `refused_resources`, `require_allowed_counts` or any other code of `src/devops_cli/tf/converge.py`.
- Allow a `delete` or a replace of `github_actions_variable`.
- Change the provider, the homelab root, `k8s/` manifests or the drift workflow.
- Grant permissions on the GitHub App installations from code.

## Decisions

### D1. Add the permission to the read token set

Add `"actions_variables": "read"` to `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` between `"actions"` and `"administration"`. The read set holds 10 keys after the change, the drift set 10 and the onboard set 11.

- `reader_github_env` mints the `devops-settings-reader` token with the read set (`src/devops_cli/tf/access.py:244`), and `prepare_tf_stack_run` picks it for an agent plan or drift when `service.github_app.drift_check` is false (`:305-309`).
- `_service_app` asks for the read set when no row is named, as the init container of `roadmap-resolve` runs it (`src/devops_cli/github/app_token.py:144-145`).
- The drift set spreads the read set (`src/devops_cli/config/constants.py:1779`), so the token of the `github-settings-drift` Job (`DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `k8s/devops/workflowtemplate-github-settings-drift.yaml:144`) and of the onboard round (`constants.py:1790`) gets the permission with no second entry.
- Keep the code comment of the read set accurate: it names the permission Variables read for the Actions variables of a repository.
- `SERVICE_PERMISSION_SETS` already holds the read and drift sets, so `check_installation_grant` requires the permission from the Service App installation after this change.

### D2. Add the resource type to the converge allow-list

Add `"github_actions_variable"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` in sorted order. The set holds 6 types after the change. `refused_resources` reads the set and keeps its rule: a `create` or `update` passes and every `delete` or replace is refused (`src/devops_cli/tf/converge.py:295-312`).

- No source change in `src/devops_cli/tf/converge.py` is necessary.
- The error message of a refused count names the allowed set from the constant (`src/devops_cli/tf/converge.py:317-330`), so it names the new type with no message change.

### D3. Tests

- `tests/github/test_service_app_grant.py`: add a test that `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS["actions_variables"] == "read"` and `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS["actions_variables"] == "read"`.
- `tests/github/test_github_app_identity.py`: add `"actions_variables": "read"` to `DRIFT_PERMISSIONS` (`:66`), so `test_the_drift_check_asks_for_its_own_permissions` (`:186`) asserts the new request body.
- `tests/github/onboard/test_service_onboard.py`: add `"actions_variables": "read"` to `_ONBOARD_PERMISSIONS` (`:67`), so the onboard round body assertion (`:577`) holds.
- `tests/tf/test_converge.py`: add a test modeled on `test_counts_rule_allows_vulnerability_alerts_update_and_create_but_refuses_delete` (`:485`) for `github_actions_variable`. It asserts the type is in the constant, that one `update` gives no refusal and one allowed change, that one `delete` gives `destroy <address>`, and that a replace holds the destroy. Add one end-to-end `run()` test with a `create` or `update` plan (counts and apply) and one with a `delete` plan (`TFConvergeError`, no apply), as the existing ruleset and repository tests do.

### D4. Documents

- `SECURITY.md:91`: add `github_actions_variable` to the list of allowed resource types.
- `docs/CLUSTER.md:44` (Roadmap service): add `Variables read` to the repository permission list of the App permissions paragraph, and say that the read set and the drift set ask for it, because GitHub refuses a token with HTTP 422 when the installation does not grant a permission.
- `docs/repos/onboard.md:121`: add Variables to the read permissions of the drift set.
- `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`: add the line `2026-12-16: Fact out of date: CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES includes github_actions_variable (#10350).` at the end of `Status History`. Do not edit the body.

## Rejected alternatives

- **Add `actions_variables: read` to `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only.** `reader_github_env` mints the reader token with `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`src/devops_cli/tf/access.py:244`), and `_service_app` asks for the read set (`src/devops_cli/github/app_token.py:145`). The drift set spreads the read set at `src/devops_cli/config/constants.py:1779`, so the drift set alone leaves both tokens without the permission. One entry in the read set covers all three sets.
- **Allow a `delete` of `github_actions_variable`.** The issue acceptance criterion keeps a delete refused, and `refused_resources` refuses every delete by design (`src/devops_cli/tf/converge.py:310`). A delete stays a change that a person applies.
- **Change the message text of a refused count.** `require_allowed_counts` builds the allowed list from the constant (`src/devops_cli/tf/converge.py:315-330`), so no message edit is needed and `src/devops_cli/commands/` and `src/devops_cli/lang/` stay untouched.
- **Edit the body of ADR 0046.** The body of an accepted record does not change; its hash fails in `tests/invariants/test_adr_records.py` (`docs/adr/README.md:47-57`). The dated `Status History` line records the wider set, as `#8899` and `#7497` did (`docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md:69-72`).

## Risks / Trade-offs

- [A token mint with the read or drift set fails with HTTP 422 when an installation does not grant Variables read.] → The Service installation grants `actions_variables: write` (start log of `roadmap-service`, 2026-12-17), so its start check passes. The public record of `devops-settings-reader` holds `actions_variables: read`. The installation grant of the reader App `devops-settings-reader` stays unproven until the reader credential step of dan-petty/devops-cli#5311 is done. No caller can use the reader App today, because `tf.github_reader.*` is not set. The drift Job uses the Service App, so its run proves the acceptance criterion.
- [The offline tests prove the request body and the counts check, not the live GitHub 403.] → The `Workflow follow-up` has a `Pending an agent` bullet to read the run of CronWorkflow `devops/github-settings-drift` after the release deploy and `dan-petty/homelab#1610`. That run mints with the drift set.
- [The allowed types appear in the spec, `SECURITY.md`, the ADR 0046 `Status History` and the converge constant.] → The spec delta, the documents and the constant change in the same pull request.

## Open Questions

None.
