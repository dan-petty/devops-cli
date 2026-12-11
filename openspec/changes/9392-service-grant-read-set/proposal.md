# Proposal: The Service grant check covers the read token of the resolve pod

## Why

Issue #9392. Since #8884, the init container `app-token` of the `roadmap-resolve` pod runs `devops gh app-token --app service`. The Service App then mints a token with `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`src/devops_cli/github/app_token.py:127` and `:144`). `SERVICE_PERMISSION_SETS` (`src/devops_cli/github/app_installation.py:459-467`) does not hold this set. Thus the start check of the Service, `check_installation_grant`, does not compare the read set with the installation grant. The comment of the tuple and the test `test_permission_sets_hold_seven_mappings_without_reader_set` say that only the reader App of the tf/github stacks uses the set.

The defect is latent. The read set is a subset of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, which the tuple holds. Thus the union of the required permissions does not change, and nothing fails today.

The review of #8884 found three small problems in the same code and documents:

- No test covers the `roadmap-split` scenario of `--limit 1` over two repositories.
- `resolve_cmd` lists and clones one more repository after the shared `SpendCap` has no room left.
- Two paragraphs of `docs/CLUSTER.md` have sentences of 28 to 48 words.

The change fixes all four in one pull request, because they come from the same review and touch few files.

## What Changes

- `SERVICE_PERMISSION_SETS` holds `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, after the metrics set. Its comment names the init container of the `roadmap-resolve` pod. The start check names the read set as a source of a permission that the grant does not give.
- `resolve_cmd` stops before the next repository of `service.repos` when the cap has no room for one more model call. It lists no item and clones nothing there, and the plan names the stop `spend_cap`.
- A new test covers the `--limit 1` scenario of `roadmap-split`. The spec of `roadmap-split` already holds that scenario, so the change has no delta for it.
- `docs/CLUSTER.md` splits the long sentences of the section "Question resolver". ADR 0059 gets a `Status History` line for the read token of the resolve pod.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-app-identity`: the start check covers each set that the Service App mints.
- `roadmap-resolve`: a cap with no room left stops the run before the next repository.

## Impact

- `src/devops_cli/github/app_installation.py`: one entry of the tuple and its comment.
- `src/devops_cli/commands/roadmap_jobs.py`: one guard in the loop of `resolve_cmd`.
- Tests: `tests/github/test_service_app_grant.py`, `tests/roadmap/test_roadmap_resolve.py` and `tests/roadmap/split/test_roadmap_split.py`.
- Documents: `docs/CLUSTER.md` and `docs/adr/0059-github-app-token-sets-and-write-guards.md`.
- The Service start asks for no new permission, so no grant and no manifest changes. No command, option or message text changes, so the generated pages do not change.
- The change fits one pull request.

## Feasibility

Confirmed on main at `74a87cfb4` (release 0.327.0, which holds #8884 as `c45f953b2`):

- `k8s/devops/workflowtemplate-roadmap-resolve.yaml:71` runs `gh app-token --app service --write /token/github-token` in the init container `app-token`, and `_service_app` in `src/devops_cli/github/app_token.py` asks for `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`.
- `SERVICE_PERMISSION_SETS` holds 7 mappings, and none is the read set. `tests/github/test_service_app_grant.py:78` asserts this.
- `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1718-1722`) is the read set with `administration` and `contents` at `write`. A probe of `required_installation_permissions()` with and without the read set printed `union grows: False`.
- `tests/roadmap/test_roadmap_resolve.py:502` asserts `opened == [_ONE, _TWO]`: after the first repository spends the cap of 0.10 USD, the run still opens the store of the second repository and clones it.
- Line 322 of `docs/CLUSTER.md` has sentences of 31 and 28 words, and line 324 has a sentence of 48 words (a split of each line at the end of a sentence, and a count of the words between spaces). `src/devops_cli/ai/tasks/style_ste100.md` sets a limit of 25 words for a description.

## Existing Tool Considered

No open tool covers a union of the permission sets of one App. The change adds one entry to a tuple that `check_installation_grant` already reads, and one guard that `SpendCap.allows` already supports. The written cost is about 3,000 tokens and 30 minutes.

The change deletes no internal code.
