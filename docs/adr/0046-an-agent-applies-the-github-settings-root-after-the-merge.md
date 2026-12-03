---
status: proposed
date: 2026-12-03
decision-makers: [owner]
issue: 8160
amends: ["0041"]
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
- The root is `tf/github/dan-petty` only. The checkout is dan-petty/infra on `main` at `origin/main` with a clean tree. The same checks hold for a person and for an agent. The origin is a URL on `github.com` over https or ssh, and no other host, scheme or local path, so a clone of other code cannot take the name. The command runs `git fetch` first and stops when it fails, so a stale `origin/main` never passes. The tree is clean only when `git status --ignored` lists nothing but the folder `.terraform`, because OpenTofu reads an ignored `terraform.tfvars` or `*.auto.tfvars` and it changes the plan.
- The plan file is made in the same run, and the apply starts only after the counts check passed. The counts are 0 to add, 0 to destroy, and one change: the removal of the empty rule of required status checks from the ruleset `main` of `danielpetty.com` (dan-petty/infra#382). The command compares `before` and `after` of that change. A change of `enforcement`, `conditions`, `bypass_actors`, another rule, or a rule with a check stops the run, as does any other count. Fields that the provider fills after the apply (`after_unknown`) are not compared. A text that is no plan (no `format_version`, and no `resource_changes` or `planned_values`) stops the run and counts as nothing.
- The first apply changes no setting rule. The move creates `quality` with the same branch condition, enforcement `active` and no bypass actor before it edits `main`, so each rule stays in force. An existing `quality` must hold each moved rule with the same parameters, have enforcement `active`, the same conditions as `main` and no bypass actor. Otherwise the run stops before it writes, because the removal of the rules from `main` would leave the branch with less protection. The old `main` goes to the folder `ruleset-backup` under the user data root first. That folder lies outside every checkout, so it never makes the tree of dan-petty/infra dirty, which does not ignore `.data`.
- The move runs before the plan, on purpose. The provider cannot hold `code_quality` and `code_coverage`, so a plan before the move would show the removal of both rules, and it would not be the plan to apply. A stop after the move (a failed `init`, a failed `plan`, a refused count) therefore leaves the move done, and a stop in one repository leaves the earlier repositories moved. This does not break the rule that each rule stays in force: `quality` exists before `main` loses a rule. A stop between the creation of `quality` and the edit of `main` leaves each rule in force twice. Each step is safe to run again: a run that finds `quality` and a `main` with no moved rule writes no ruleset, and the run that finds `quality` and an old `main` writes `main` only. The refusal of the counts says that the state is unchanged and the move stays done.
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
