---
status: accepted
date: 2026-12-03
decision-makers: [owner]
issue: 8160
amends: ["0041"]
amended-by: ["0063"]
body-hash: 5c9e948c2200b7837c7107189a5098dc20d3941a6967ac9f0ac71b8fb758400b
---

# An agent applies the GitHub settings root after the merge

## Context and Problem Statement

[ADR 0041](0041-opentofu-holds-the-repository-settings.md) section 5 says that `devops tf apply` refuses an agent, and AGENTS.md says that only a person changes a repository setting. `devops gh api` also refuses an agent write to a ruleset. The first apply of `tf/github/dan-petty` (dan-petty/infra#243) therefore needed a shell script of four stages that the owner ran by hand: move the rules `code_quality` and `code_coverage` to a ruleset `quality`, plan, check the counts, apply, and check the drift. The owner decided on 2026-12-03 that an agent may apply this root after the owner merges the pull request that changes it. The merge is the approval.

## Decision Drivers

- A second approval at the apply repeats the approval of the merge, and it moves a step back to the owner.
- Each other apply of an agent stays refused.
- The first apply must change no setting rule.
- An open tool does each step that it can (AGENTS.md rule 3).

## Considered Options

- **One command, `devops tf converge <root>`, with fixed checks and a plan that it makes itself**: chosen.
- **`tf.stacks[].agent_access: apply` for the root**: rejected, because it opens `devops tf apply` for any plan and any caller of that stack, with no check of the counts.
- **An agent write through `devops gh api` for the move**: rejected, because it opens the ruleset routes for every agent and every repository.
- **Keep the owner script**: rejected, because each change of the root needs a person to run commands.
- **Read the merger of the last commit of `origin/main`**: rejected, because it needs one API read for each commit and the owner repository already records the person merge.
- **Delete the empty rule of `danielpetty.com` in the move**: rejected, because the plan already removes it and the rule enforces nothing.

## Decision Outcome

Chosen option: "One command, `devops tf converge <root>`, with fixed checks and a plan that it makes itself", because the merge approves the change and the command allows nothing that the merge did not approve.

### The apply of one root

This replaces the last bullet of section 5 of ADR 0041 for one root. The CI apply job of that section stays the path of the pull requests after the first apply.

- `devops tf converge <root>` runs in order: preflight, the move of the rules to `quality`, `tofu init`, `tofu plan -out`, the check of the counts, `tofu apply` of that saved plan, and the drift check. Each step is safe to run twice.
- The root is `tf/github/dan-petty` only. The checkout is dan-petty/infra on `main` at `origin/main` with a clean tree. The same checks hold for a person and for an agent. The origin is on `github.com` over https or ssh, so a clone of other code cannot take the name. `git fetch` must exit 0, so a stale `origin/main` never passes. An ignored file other than `.terraform` makes the tree not clean, because OpenTofu reads `terraform.tfvars`.
- The plan file is made in the same run, and the apply starts only after the counts check passed. The counts allow 0 deletes, 0 replaces (`delete` with `create`), and `create` or `update` changes only for resource types in `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`github_repository` and `github_repository_ruleset`). Any delete, replace, or other resource type stops the run before the apply. A text that is no plan stops the run.
- The first apply changes no setting rule. The move creates `quality` with the same branch condition, enforcement `active` and no bypass actor before it edits `main`, so each rule stays in force. An existing `quality` must hold each moved rule, be `active`, have the conditions of `main` and no bypass actor, or the run stops before it writes. The old `main` goes to `ruleset-backup` under the user data root first, outside every checkout, so it never makes the tree dirty.
- The move runs before the plan, because a plan before it would show the removal of both rules and would not be the plan to apply. A later stop (`init`, `plan`, the counts) leaves the move done, and a stop in one repository leaves the earlier ones moved. Each rule stays in force: `quality` exists before `main` loses a rule. A stop between the two writes leaves a rule in force twice, and the next run writes `main` only.
- The writes of the move use the GitHub session inside the command. `devops gh api` still refuses an agent write to a ruleset, and `devops tf apply` and `devops tf destroy` still refuse an agent. The setting `tf.stacks[].agent_access` does not change.
- AGENTS.md and SECURITY.md name this one exception to the rule that only a person changes a repository setting.

## Consequences

- Good, because an agent finishes the first apply and each later correction of the root with no person step after the merge.
- Good, because the checks are in code and tests: a dirty tree, an old `main`, another root, an add, a destroy or a change of another resource stops the run before the apply.
- Bad, because the command reads no merger. It holds only while a person merges the pull requests of dan-petty/infra. If an agent merges them, review this record.
- Bad, because the `--dry-run` of the command makes no request, as the dry-run rule says, so it shows the requests and not the plan.

## Confirmation

- `tests/tf/test_converge.py` covers each refusal, each pass condition, the order of the steps, the counts, the second run and the guards that stay.
- Follow-up in dan-petty/infra: the README of `tf/github/dan-petty` lists the owner steps. It needs the one command.

## More Information

- The design and the evidence: `openspec/changes/archive/2026-12-03-8160-let-an-agent-converge-the-github/`.

## Status History

2026-12-03: Fact out of date: AGENTS.md and SECURITY.md give each setting that a command can change to an agent, not one exception (#8243).
2026-12-07: Fact out of date: `tf/github/dan-petty-private` (dan-petty/homelab) converges in two runs gated by second-agent saved-plan SHA-256 review (#8902).
2026-12-07: Fact out of date: `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` includes `github_repository_vulnerability_alerts` (#8899).
2026-12-08: Amended by ADR 0063, section 3.
2026-12-13: Fact out of date: the CI apply job of ADR 0041 section 5 is not the path after the first apply. The owner dropped it on 2026-12-02 (#7497).
2026-12-13: Fact out of date: `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` includes `github_repository_environment` and `github_workflow_repository_permissions` (#7497).
2026-12-16: Fact out of date: `devops tf converge` also saves each updated ruleset before the apply and checks it after the apply, before the drift check (#9822).
2026-12-16: Fact out of date: `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` includes `github_actions_variable` (#10350).
2026-12-18: Fact out of date: `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` includes `github_repository_environment_deployment_policy` and `github_actions_environment_variable` (#10512).
2026-12-30: Fact out of date: an ignored file stops the tree check only inside the folder of the root (#12195).
