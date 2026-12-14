## Context

Only `plan`, `apply`, `destroy`, and `converge` called `_prepare_tf_stack_run`, and `require_agent_access` only checked `apply` and `destroy`. `AGENTS.md` requires that only a person sees a secret value and that `tf/github` stacks remain read-only for agents at `plan` access.

## Goals / Non-Goals

- **Goals:** Route every `devops tf` mirror verb and `output` through one shared guard (`prepare_tf_stack_run`), allowlist safe read actions at `plan` level, block sensitive-read flags/subcommands for agents on every stack, and redact sensitive outputs for agents.
- **Non-Goals:** Changing GitHub core budget floor or reader token scoping (still applies only to `plan` on `tf/github`).

## Decisions

- Build canonical action strings (`state:<subcommand>`, `show+json`, `<action>+sensitive`) via `tf_guard_action` in `src/devops_cli/tf/access.py` so one guard holds all policy decisions.
- Inspect `tofu output -json` for agent callers in `devops tf output`, redacting sensitive entries through `src/devops_cli/tf/output.py` and refusing `--raw` on sensitive outputs before starting `tofu output -raw`.
- Keep person callers completely unaffected.

## Risks / Trade-offs

- Existing CLI tests running inside an agent shell need `person_caller` when testing person-only pass-through such as `show -json` or unredacted `output --raw`.
