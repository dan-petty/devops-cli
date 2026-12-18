# Design

## Context

See `proposal.md` - Why. The counts check of `devops tf converge` reads `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` and refuses each `delete`, each replace, and each `create` or `update` of a type outside the set (`src/devops_cli/tf/converge.py:295-330`). The set holds 5 types (`src/devops_cli/config/constants.py:2964-2972`) and lacks the 2 release environment types of the issue.

The active change `10350-read-and-converge-the-actions-variable` modifies the existing requirement `Converge command applies only a checked plan with allowed resource types` in `openspec/specs/tf-github-agent-guard/spec.md`. It also edits `SECURITY.md:91` and the `Status History` of ADR 0046 for `github_actions_variable`.

## Goals / Non-Goals

**Goals:**

- Add `github_repository_environment_deployment_policy` and `github_actions_environment_variable` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`.
- Cover create, delete and replace of each type with offline tests in `tests/tf/test_converge.py`.
- Name both types in `SECURITY.md` and in the `tf-github-agent-guard` spec.
- Record the wider allowed set in the `Status History` of ADR 0046.

**Non-Goals:**

- Change `refused_resources`, `require_allowed_counts` or any other code of `src/devops_cli/tf/converge.py`.
- Allow a `delete` or a replace of either resource type.
- Change `tf/modules/github-repository` of dan-petty/infra, the root `tf/github/dan-petty`, `k8s/` manifests or the provider.
- Edit the body of ADR 0046 or the existing requirement of `tf-github-agent-guard`.

## Decisions

### D1. Add both types to the constant

Add `"github_actions_environment_variable"` and `"github_repository_environment_deployment_policy"` to `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` in sorted order (`src/devops_cli/config/constants.py:2964-2972`). The set holds 7 types after the change. `refused_resources` reads the set and keeps its rule: a `create` or an `update` passes, and every `delete` or replace is refused (`src/devops_cli/tf/converge.py:295-312`). No line of `src/devops_cli/tf/converge.py` changes. The error message of a refused count builds the allowed list from the constant (`src/devops_cli/tf/converge.py:315-330`), so it names the new types with no message change.

### D2. Add new requirements to the spec delta

The delta adds a requirement for the 2 release resource types and a requirement for the documentation. It adds no `MODIFIED` requirement: active change `10350-read-and-converge-the-actions-variable` already modifies `Converge command applies only a checked plan with allowed resource types`, and two active changes never modify one requirement. The new requirement states that the constant holds both types and that create and update pass while delete and replace stay refused.

### D3. Tests

In `tests/tf/test_converge.py`:

- Add a parametrized test over the 2 types and their addresses `'module.repository["devops-cli"].github_repository_environment_deployment_policy.release'` and `'module.repository["devops-cli"].github_actions_environment_variable.release_client_id'`. It asserts that the type is in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`, that a `create` and an `update` give `refused_resources(...) == []`, that a `delete` gives `[f"destroy {address}"]`, and that a replace holds `destroy {address}`. It is modeled on `test_counts_rule_allows_environment_and_workflow_permissions_but_refuses_delete` (`tests/tf/test_converge.py:517-542`).
- Add a test with a plan that creates both types together and asserts `require_allowed_counts` does not raise and `counts.add == 2`.
- Add end-to-end tests with the `host`, `rulesets` and `run` fixtures, modeled on `test_converge_applies_an_environment_create` (`tests/tf/test_converge.py:544-556`): a plan that creates both types runs `tofu apply` once, and a plan that deletes each type raises `TFConvergeError` naming the address with `host.tofu("apply") == []`.

On the base, the new tests fail because the constant lacks both types. They pass after D1.

### D4. Documents

- `SECURITY.md:91`: add `github_repository_environment_deployment_policy` and `github_actions_environment_variable` to the allowed resource types list of the `devops tf converge` paragraph.
- `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`: add the line `2026-12-18: Fact out of date: CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES includes github_repository_environment_deployment_policy and github_actions_environment_variable (#10512).` at the end of `## Status History`. Do not edit the body, because `tests/invariants/test_adr_records.py` checks its `body-hash`.
- `openspec/changes/10512-let-converge-create-the-release-branch/specs/tf-github-agent-guard/spec.md`: the delta requirement names both types. Archive copies it into `openspec/specs/tf-github-agent-guard/spec.md`.

## Rejected alternatives

- **Allow a `delete` or a replace of either type.** The issue acceptance criteria keep a delete refused, and `refused_resources` always adds every `destroy` address to the refusal list (`src/devops_cli/tf/converge.py:310`). A delete or replace stays a change that a person applies.
- **Add a special case for the 2 types in `src/devops_cli/tf/converge.py`.** `refused_resources` already reads `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`src/devops_cli/tf/converge.py:298`), and the comment at `src/devops_cli/config/constants.py:2962-2963` names the constant as the one owner of the allowed set. A second list in the module would split the rule.
- **Modify the existing spec requirement `Converge command applies only a checked plan with allowed resource types`.** Active change `10350-read-and-converge-the-actions-variable` modifies that requirement, and the OpenSpec rules of `openspec/config.yaml` refuse two active changes that modify one requirement. A new requirement carries the release types without an archive conflict.
- **Edit the body of ADR 0046.** The body of an accepted record does not change; its `body-hash` fails in `tests/invariants/test_adr_records.py`. A dated `Status History` line records the wider set, as `#8899` and `#7497` did (`docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md:69-72`).

## Risks / Trade-offs

- [The active change `10350-read-and-converge-the-actions-variable` also edits `SECURITY.md:91` and the `Status History` of ADR 0046.] -> Both changes add different type names and a different issue number to the same list or history. The text merges with no semantic conflict; if the lines meet, keep both entries.
- [The offline tests prove the counts check, not the plan of dan-petty/homelab#1601.] -> The `Workflow follow-up` has a `Pending an agent` bullet to run `tests/tf/test_converge.py` after the merge. The live converge run of the root stays with the owner.
- [The allowed types appear in the spec, `SECURITY.md` and the ADR 0046 `Status History`.] -> The spec delta, the documents and the constant change in the same pull request.

## Open Questions

None.
