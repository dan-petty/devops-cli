# Proposal: #9748

## Why

`devops tf drift` reports drift on each `github_repository_ruleset` when a new GitHub token reads it, also when the ruleset did not change on GitHub (#9748). Thus the daily run of WorkflowTemplate `github-settings-drift` fails each day with "8 drifted, 40 in sync". The normal `tofu plan` of the same run says "No changes".

The probable cause is in the provider integrations/github v6.13.0. It keeps the HTTP `ETag` response header in the computed attribute `etag` of `github_repository_ruleset`, with no `DiffSuppressOnRefresh`. GitHub gives each installation token its own ETag (integrations/terraform-provider-github#3694).

Each run gets a new token, so the refresh writes a new `etag` for each ruleset. `tofu plan -refresh-only -detailed-exitcode` then exits 2. The provider fix (integrations/terraform-provider-github#3693, with `legacy_client = false`) is on the main branch of the provider, but no release holds it.

devops-cli cannot show the cause. It counts each `resource_drift` entry and does not compare the attributes (`src/devops_cli/tf/analysis.py:494`). The table shows only "attribute changed" (`src/devops_cli/commands/tf.py:654`). The exit code is 2 when the plan exits 2, also with no counted entry (`src/devops_cli/commands/tf.py:672`). Step 6 of `devops tf converge` uses the same rule (`src/devops_cli/tf/converge.py:706`).

## What Changes

- For each `resource_drift` entry, drift detection names the top-level attributes whose values differ between `change.before` and `change.after`. The table and the JSON report (`changed_attributes`) show these names. They show no attribute value.
- A new constant `CONST_TF_DRIFT_IGNORED_ATTRIBUTES` holds the ignore rule: for the providers `registry.opentofu.org/integrations/github` and `registry.terraform.io/integrations/github`, the attribute `etag` can change alone. An entry of such a provider whose only changed attribute is `etag` does not count as drift. The report lists it in `ignored`, with its address, its changed attributes and the reason. The table summary counts the ignored entries apart from the drifted entries. Each other entry counts, also an `etag`-only entry of a different provider. The comment of the constant names integrations/terraform-provider-github#3694 and integrations/terraform-provider-github#3693, and the removal condition.
- The JSON report names the root outputs whose change is not `no-op` (`output_changes`).
- One function, `drift_exit_code`, gives the exit code of a refresh-only plan. It gives 1 for a plan error or a failed or unknown check. It gives 2 for a counted entry or an output change, else 0. The exit code 2 of `tofu plan` alone is no drift. `devops tf drift` and the drift check of `devops tf converge` use this function.
- A saved plan whose `tofu show -json` output is no JSON object is a plan error (exit 1). The exit code now comes from the saved plan.
- The help of `devops tf drift` describes the rule, and `devops docs generate` writes it to `docs/CLI_REFERENCE.md` and `docs/commands/tf.md`.
- The change alters the output and the exit code of a command, so it carries spec deltas for `terraform-state-drift`, `tf-drift` and `tf-github-agent-guard`.

## Capabilities

- `terraform-state-drift`: MODIFIED requirement "Drift detection reads live changes through tofu plan -refresh-only -json"; ADDED requirement "Drift detection ignores an etag-only entry of integrations/github".
- `tf-drift`: MODIFIED requirements "Exit 2 on drift" and "Exit 0 on a clean stack". ADDED requirement "Exit 1 on a saved plan that is no JSON object".
- `tf-github-agent-guard`: ADDED requirement "Converge drift check counts drift by the rule of tf drift".

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/models/tf.py`, `src/devops_cli/tf/analysis.py`, `src/devops_cli/commands/tf.py`, `src/devops_cli/tf/converge.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/errors.py`.
- Tests: `tests/tf/test_tf_analysis.py`, `tests/tf/test_converge.py`.
- Documents: `docs/CLI_REFERENCE.md` and `docs/commands/tf.md`, through `devops docs generate`.
- The JSON report of `devops tf drift` gets the fields `changed_attributes`, `ignored` and `output_changes`. A plan exit code 2 with no counted entry and no output change now gives exit 0.
- The change fits one pull request, with #9738 and #9739, which change the same files.

## Feasibility

- Provider integrations/github v6.13.0, `github/resource_github_repository_ruleset.go`: line 679 declares `etag` as `TypeString` and Computed only, with no `DiffSuppressFunc` and no `DiffSuppressOnRefresh`. Read (lines 728-791) sets `etag` from the response header (line 788). `github_repository` sets `DiffSuppressOnRefresh` on its `etag` (lines 442-450), which agrees with "8 drifted, 40 in sync".
- GitHub API: the `Vary` header of a ruleset response is "Accept, Authorization, Cookie, X-GitHub-OTP, Accept-Encoding, X-Requested-With". With one token, the ETag of one ruleset stayed the same for about 6 minutes. With the same body, it changed when only `Accept`, `Cookie` or `X-GitHub-OTP` changed. integrations/terraform-provider-github#3694 measured a different ETag for each of 2 installation tokens.
- OpenTofu v1.11 source: `internal/plans/plan.go` `CanApply` returns true for a refresh-only plan when `PriorState.ManagedResourcesEqual(PrevRunState)` is false. `command/plan.go` returns 2 with `-detailed-exitcode` when the plan is not empty. A change of `etag` alone thus makes the refresh-only plan exit 2.
- Local reproduction at `origin/main` c753ca1c1: `parse_plan_drift` on a `resource_drift` entry where only `etag` differs returns that address as drifted.
- The cause is probable, not measured: no run could show the changed attributes. The first `github-settings-drift` run after the release confirms it (see the workflow follow-up of `tasks.md`).

## Existing Tool Considered

The OpenTofu plan JSON already holds `change.before` and `change.after` for each `resource_drift` entry. A set comparison of the top-level keys gives the changed attribute names, so no diff library is necessary. deepdiff, jsonpatch and dictdiffer compare nested paths, which this change does not need, and none of them is a dependency. `relevant_attributes` cannot select the attributes: only planned changes that are not no-op add to it, so a refresh-only plan has none. The provider fix (integrations/terraform-provider-github#3693) is the source fix, but no release holds it. Build cost: about 400,000 tokens to build, keep and fix, and about 3 hours elapsed.

Internal code that the change deletes: `_drift_exit_code` of `src/devops_cli/commands/tf.py` and the `plan_returncode == 2` rule of `require_no_drift`, which `drift_exit_code` replaces.
