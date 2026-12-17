# Proposal: #10350

## Why

The private root `tf/github/dan-petty-private` of `dan-petty/homelab` declares a `github_actions_variable` resource. Two constants of devops-cli do not cover this resource type (#10350):

- `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1756`) holds no `actions_variables: read`. GitHub needs repository permission `Variables: read` (`actions_variables`) for `GET /repos/{owner}/{repo}/actions/variables/{name}`. The reader App token of agent `devops tf drift` and `devops tf plan` runs asks for the read set, and the drift check token spreads it (`src/devops_cli/config/constants.py:1778-1782`). So the plan of `github-settings-drift` cannot read the variable and fails with HTTP 403.
- `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`src/devops_cli/config/constants.py:2957`) holds no `github_actions_variable`. `devops tf converge` applies a `create` or `update` of the types of this set and refuses each other change (`src/devops_cli/tf/converge.py:295-312`). So an agent cannot change or restore the variable with the command.

The issue records that `dan-petty/homelab#1610` adds the private root to `tf.stacks` after this fix is released and deployed.

## What Changes

- Add `"actions_variables": "read"` to `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`. The drift set and the onboard set inherit the entry through `**CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, so one entry covers the drift check, the `devops-settings-reader` token and the read token of the Service App.
- Add `"github_actions_variable"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`. A `create` or `update` of the resource passes the counts check; a `delete` or replace stays refused.
- Add tests: the read and drift token sets hold `actions_variables: read`, the exact token request bodies of the drift and onboard sets include it, and the converge counts check allows an `update` of `github_actions_variable` and refuses a `delete` of it.
- Name `Variables: read` in the App permissions paragraph of `docs/CLUSTER.md` (Roadmap service) and in the drift token list of `docs/repos/onboard.md`, add `github_actions_variable` to the allowed resource types of `SECURITY.md`, and add a `Status History` line to ADR 0046 for the wider allowed set.
- The change has a spec delta because the token request body and the changes that `devops tf converge` accepts are observable behavior of the command.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-app-identity`: `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` holds `actions_variables: read`, and the drift check token request body includes it.
- `tf-github-agent-guard`: `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` holds `github_actions_variable`, so `devops tf converge` applies its `create` and `update` changes and keeps its `delete` and replace changes refused.

## Impact

- Source: `src/devops_cli/config/constants.py`.
- Tests: `tests/github/test_service_app_grant.py`, `tests/github/test_github_app_identity.py`, `tests/github/onboard/test_service_onboard.py`, `tests/tf/test_converge.py`.
- Documents: `SECURITY.md`, `docs/CLUSTER.md`, `docs/repos/onboard.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.
- No change to `src/devops_cli/tf/converge.py`: `refused_resources` reads `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` and keeps its delete rule.
- No change to `src/devops_cli/commands/` or `src/devops_cli/lang/`, so no generated document changes.
- No new dependency, setting or manifest.
- No new App grant is necessary. On 2026-12-17 the start log of the live Deployment `roadmap-service` named `actions_variables: write` under the permissions that the Service installation grants and no Service token asks for. The public records `GET /apps/devops-cli-service` and `GET /apps/devops-settings-reader` hold `actions_variables` with `write` and `read`. The record of the reader App does not prove its installation grant. The installation grant of the reader App `devops-settings-reader` stays unproven until the reader credential step of dan-petty/devops-cli#5311 is done. No caller can use the reader App today, because `tf.github_reader.*` is not set. The drift Job uses the Service App, so its run proves the acceptance criterion. `docs/CLUSTER.md` also states that the App of the owner holds read and write on each repository permission (ADR 0059).

## Feasibility

- **Premise holds.** On 2026-12-16 the GitHub documentation page "Permissions required for GitHub Apps" names the repository permission key `actions_variables` with title "Variables", and gives `read` for `GET /repos/{owner}/{repo}/actions/variables` and `GET /repos/{owner}/{repo}/actions/variables/{name}`. The provider source `github/resource_github_actions_variable.go` of `integrations/terraform-provider-github` defines `resourceGithubActionsVariable`, the resource type `github_actions_variable`.
- `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` holds 9 keys and no `actions_variables` (`src/devops_cli/config/constants.py:1756-1766`); `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` spreads it and holds 9 keys (`:1778-1782`); `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` holds 5 resource types (`:2957-2964`). The count came from `uv run python -c` over the three constants on this checkout.
- The read set reaches the drift: `prepare_tf_stack_run` returns `drift_github_env` when `service.github_app.drift_check` is true and `reader_github_env` otherwise (`src/devops_cli/tf/access.py:305-309`); `reader_github_env` mints with `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`:244`); `devops tf drift` in WorkflowTemplate `github-settings-drift` runs with `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true` (`k8s/devops/workflowtemplate-github-settings-drift.yaml:144`).
- The read set also reaches the Service App: `_service_app` asks for it when no row is named (`src/devops_cli/github/app_token.py:144-145`), and `SERVICE_PERMISSION_SETS` holds both the read set and the drift set for the start check (`src/devops_cli/github/app_installation.py:472-492`). So `check_installation_grant` also requires the permission on the Service App installation.
- `refused_resources` permits `create` and `update` only for the allowed types and always refuses a `delete` or replace (`src/devops_cli/tf/converge.py:295-312`). The exact-body tests of the drift and onboard token sets are `DRIFT_PERMISSIONS` (`tests/github/test_github_app_identity.py:66`) and `_ONBOARD_PERMISSIONS` (`tests/github/onboard/test_service_onboard.py:67`).
- The private root `tf/github/dan-petty-private` and `dan-petty/homelab#1610` are issue data. This checkout holds no homelab clone and the plan makes no live GitHub request. The plan does not re-measure the HTTP 403; the task after the release does.
- Fits one pull request; no other work is needed.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check in the issue records verdict `none` and no tool. The change edits two constants in the project's own code and adds tests; no open, maintained tool covers a token permission set or the converge allow-list of this project. Cost: about 5,000 tokens to build, 1,000 tokens to keep and fix, and 30 minutes elapsed. Internal code deleted: none.
