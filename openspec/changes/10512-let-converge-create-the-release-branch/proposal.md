# Proposal: #10512

## Why

`devops tf converge` cannot apply the release environment of a new repository (#10512). `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`src/devops_cli/config/constants.py:2964`) holds `github_repository_environment` only. It holds neither `github_repository_environment_deployment_policy` nor `github_actions_environment_variable`. The module `tf/modules/github-repository` of dan-petty/infra declares all 3 resources for an entry with `release`, and the counts check of converge stops the run when the plan creates the 2 missing types.

## What Changes

- Add `github_repository_environment_deployment_policy` and `github_actions_environment_variable` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` in `src/devops_cli/config/constants.py`. A `create` or an `update` of either type passes the counts check. A `delete` and a replace stay refused.
- Add tests in `tests/tf/test_converge.py` for a plan that creates each type, a plan that creates both types, a plan that deletes either type, and a plan that replaces either type.
- Name both resource types in the allowed list of `SECURITY.md` and in the spec `tf-github-agent-guard`. Add a `Status History` line to ADR 0046 for the wider allowed set and keep its body unchanged.
- The change carries a spec delta because the changes that `devops tf converge` accepts are observable behavior of the command.

This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tf-github-agent-guard`: the converge counts check allows a `create` or an `update` of `github_repository_environment_deployment_policy` and `github_actions_environment_variable`, keeps each `delete` and replace refused, and the spec and `SECURITY.md` name both types.

## Impact

- Source: `src/devops_cli/config/constants.py`. No change to `src/devops_cli/tf/converge.py`: `refused_resources` reads the constant and keeps its delete and replace rule (`src/devops_cli/tf/converge.py:295-312`).
- Tests: `tests/tf/test_converge.py`.
- Documents: `SECURITY.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.
- Spec: `openspec/specs/tf-github-agent-guard/spec.md` through the delta of this change.
- No change to `src/devops_cli/commands/` or `src/devops_cli/lang/`, so no generated document changes.
- No new dependency, setting or manifest.

## Feasibility

**Premise verdict:** holds

- `uv run python -c 'from devops_cli.config.constants import CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES as s; print(len(s), sorted(s)); print("github_repository_environment_deployment_policy" in s, "github_actions_environment_variable" in s)'` printed `5 ['github_repository', 'github_repository_environment', 'github_repository_ruleset', 'github_repository_vulnerability_alerts', 'github_workflow_repository_permissions']` and `False False` on this checkout. The set holds 5 resource types and neither of the 2 types that the issue names.
- `refused_resources` permits a `create` or an `update` only for a type in the allowed set, and it always adds every `destroy` address and every replace (`delete` with `create`) to the refusal list (`src/devops_cli/tf/converge.py:295-312`). `require_allowed_counts` raises `TFConvergeError` on a non-empty refusal list (`src/devops_cli/tf/converge.py:315-330`).
- `SECURITY.md:91` names the 5 allowed types and neither of the 2 types that the issue names. `openspec/specs/tf-github-agent-guard/spec.md:80` names the same 5 types.
- The existing test pattern for an allowed type and a refused delete is `test_counts_rule_allows_environment_and_workflow_permissions_but_refuses_delete` (`tests/tf/test_converge.py:517-542`), and the end-to-end apply pattern is `test_converge_applies_an_environment_create` (`tests/tf/test_converge.py:544-556`).
- The claim about `tf/modules/github-repository` of dan-petty/infra and `dan-petty/homelab#1601` is issue data. This workspace holds no checkout of those repositories, and the plan makes no live GitHub request. The plan does not re-measure the stopped converge run.

## Existing Tool Considered

The alternatives check in the issue body records verdict `none` and names no tool. The change edits the project's own allow-list constant, documentation and tests; no open, maintained tool holds or extends this allow-list. Cost: about 5,000 tokens to build, 1,000 tokens to keep and fix, and 20 minutes elapsed. Internal code deleted: none.
