# Proposal

## Why

The owner changes the GitHub settings of `tf/github/dan-petty` with a shell script of four stages (`move`, `empty`, `plan`, `apply`), because `devops tf apply` refuses an agent on a `tf/github` stack (`src/devops_cli/tf/access.py:require_agent_access`), and `devops gh api` refuses an agent write to a ruleset (`CONST_GH_API_PROTECTED_ROUTES`). ADR 0041 section 5 and AGENTS.md say that only a person changes a repository setting. Each such change needs a person to run fix commands (#8160).

The owner decided on 2026-12-03 that an agent may apply the GitHub settings root after the owner merges the pull request. The merge is the approval.

## What Changes

- Add `devops tf converge <root>` in `src/devops_cli/tf/converge.py` and `src/devops_cli/commands/tf.py`. It runs in order: preflight, the move of `code_quality` and `code_coverage` from the ruleset `main` to the ruleset `quality` of each repository of the root, `tofu init`, `tofu plan -out`, a check of the plan counts, `tofu apply` of the saved plan, and a drift check. Each step is safe to run twice.
- The command runs only on `tf/github/dan-petty`, from a checkout of dan-petty/infra on `main` at `origin/main` with a clean tree. This holds for a person and for an agent. The origin is a URL on `github.com` over https or ssh. The command runs `git fetch` and stops when it fails. An ignored file other than `.terraform` makes the tree not clean, because OpenTofu reads `terraform.tfvars` and `*.auto.tfvars`.
- The plan counts come from `tofu show -json` of the saved plan. The command stops unless the plan holds 0 to add, 0 to destroy, and one change: the removal of the empty rule of required status checks from the ruleset `main` of `danielpetty.com`. It compares `before` and `after` of that change. A text with no `format_version` and no `resource_changes` or `planned_values` is no plan and stops the run.
- An existing ruleset `quality` must be in force (`enforcement` `active`), have the conditions of `main`, hold each moved rule with the same parameters and have no bypass actor. Else the move stops before it writes.
- The move runs before the plan, because the provider cannot hold the moved rules, so a plan made before it is not the plan to apply. A stop after the move leaves it done, and the messages and ADR 0046 say so. The old `main` goes to the folder `ruleset-backup` of the user data root, outside every checkout.
- AGENTS.md names the exception in the closing sentence of its rules, with the smallest wording that fits `CONST_AGENTS_MD_MAX_CHARS` (4,500 characters); no other sentence of AGENTS.md changes.
- The REST calls of the move go through the GitHub session of the process, inside `converge.py`. `devops gh api` and `devops tf apply` keep their refusal for an agent.
- `read_plan_drift` takes an optional `env`, so the drift check of the command gets the token and the backend settings.
- Add ADR 0046, which amends ADR 0041 (the body of ADR 0041 already holds 999 of the 1,000 words that a record may hold, so the amendment is a record of its own), and amend AGENTS.md, SECURITY.md, and the generated `docs/commands/tf.md`, `docs/CLI_REFERENCE.md` and `docs/ERRORS.md`.
- Deviation from the request: `--dry-run` makes no request, as the dry-run rule of the project says (#412). It checks the checkout with local git reads and prints the requests of a run. It does not read GitHub, the cluster or the plan.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tf-github-agent-guard`: adds the requirement of the converge command.

## Impact

- Code: `src/devops_cli/tf/converge.py`, `src/devops_cli/tf/analysis.py`, `src/devops_cli/commands/tf.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/exceptions/tf.py`, `src/devops_cli/lang/en/`.
- Tests: `tests/tf/test_converge.py`.
- Documents: `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`, `docs/adr/0041-opentofu-holds-the-repository-settings.md`, `docs/adr/README.md`, `AGENTS.md`, `SECURITY.md`, `docs/commands/tf.md`, `docs/CLI_REFERENCE.md`, `docs/ERRORS.md`.
- Follow-up outside this repository: the README of `tf/github/dan-petty` in dan-petty/infra lists the owner steps. It needs the one command.

## Feasibility

- The refusal of `devops tf apply` is `src/devops_cli/tf/access.py:require_agent_access`, called from `src/devops_cli/commands/tf.py:_prepare_tf_stack_run` with `action="apply"`. It reads `tf.stacks[].agent_access`, which defaults to `plan` for each `tf/github` stack.
- The refusal of `devops gh api` is `src/devops_cli/github/api_guard.py:require_gh_api_access` with the route `("rulesets", CONST_GH_MUTATION_HTTP_METHODS, "repos/{owner}/{repo}/rulesets/**")` in `src/devops_cli/config/constants.py`.
- The converge command calls neither guard: `GitHubSession.rest` of `src/devops_cli/github/session.py` is not behind the `gh api` guard, and the command starts `tofu apply` with `run_subprocess`, not with `devops tf apply`. Both guards stay as they are, and `tests/tf/test_converge.py` proves it.
- The reference behavior is `.data/agent/243-owner-steps.sh`, which the tests follow: `quality` is created first with the branch condition of `main`, enforcement `active` and no bypass actor, then `main` is written back without the two rules.
- The live address of the one allowed change is `module.repository["danielpetty.com"].github_repository_ruleset.main` (`tf/modules/github-repository/main.tf` and `tf/github/dan-petty/main.tf` of dan-petty/infra, and its README "The first plan of the owner").

## Existing Tool Considered

OpenTofu plans, applies and finds drift, and the command calls it: `tofu init`, `tofu plan -out`, `tofu show -json`, `tofu apply`. The ruleset move has no open tool: the provider cannot hold `code_quality` and `code_coverage` (integrations/terraform-provider-github#3664), and `gh api` is the guarded path. The command uses the typed REST session that `devops gh` uses, so it adds no dependency. Cost of the build: about 550 lines of code and 100 tests, one session.

## Dependencies

None.
