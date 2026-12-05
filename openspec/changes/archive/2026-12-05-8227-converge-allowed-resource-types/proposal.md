# Proposal: #8227

## Why
`devops tf converge` currently restricts resource changes to one hardcoded resource address (`CONST_TF_CONVERGE_ALLOWED_CHANGES`, holding `module.repository["danielpetty.com"].github_repository_ruleset.main`) and only empty-rule removal. As a result, merged ruleset updates for other repositories or new `github_repository` creations in `tf/github/dan-petty` still require manual operator steps instead of running after the merge.

## What Changes
- Replace `CONST_TF_CONVERGE_ALLOWED_CHANGES` in `src/devops_cli/config/constants.py` with `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES = frozenset({"github_repository", "github_repository_ruleset"})`.
- Record each planned change's resource type in `parse_plan_counts`, update `refused_resources` and `require_allowed_counts` in `src/devops_cli/tf/converge.py` to permit `create` and `update` changes only for `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` while continuing to refuse any `delete`, `replace` (`["delete", "create"]`), or disallowed resource type, and update `ERRORS.tf.converge_counts_refused`.
- Update `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md` to record the widened resource-type allowlist (`github_repository`, `github_repository_ruleset`), no-delete and no-replace limits, `status: accepted`, and its `body-hash`, regenerate the ADR index, and update the `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment.
- Update `tests/tf/test_converge.py` and `openspec/specs/tf-github-agent-guard/spec.md`.

## Capabilities
- `tf-github-agent-guard`: Permit `create` and `update` changes on `github_repository` and `github_repository_ruleset` via `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`, keeping deletes, replaces, and other resource types refused.

## Impact
- `src/devops_cli/config/constants.py`
- `src/devops_cli/tf/converge.py`
- `src/devops_cli/lang/en/errors.py`
- `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`
- `docs/adr/README.md`
- `tests/tf/test_converge.py`
- `openspec/specs/tf-github-agent-guard/spec.md`

## Feasibility
Confirmed in `src/devops_cli/config/constants.py:2752` (`CONST_TF_CONVERGE_ALLOWED_CHANGES`), `src/devops_cli/tf/converge.py:270-305`, and `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`.

## Existing Tool Considered
Reuses the existing in-process plan gate in `src/devops_cli/tf/converge.py`. External policy tools such as `conftest` only validate exported plan JSON against Rego policies and would add extra steps while leaving `tofu apply` orchestration in `converge.py`.
