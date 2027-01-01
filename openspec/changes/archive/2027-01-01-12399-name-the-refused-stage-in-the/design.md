# Design

## Context

See proposal.md - Why. `_precommit_hook` (`src/devops_cli/roadmap/refine/proof_commands.py:192`)
returns the hook id and the stage of the command, `pre-commit` when the command has no
`--hook-stage`. `_precommit_findings` (`:212`) reads both values, and its line `:236` formats
`refine_command_hook_stage` (`src/devops_cli/lang/en/messages.py:3584`) with the hook and the
`--hook-stage` choices only. The text names the stage `pre-commit` in literal words at `:3585`.

## Goals / Non-Goals

Goals: the refusal names the stage that the command requests, names the stages that the hook runs
in, and names the way out for a change that adds the stage.

Non-Goals: the set of commands that the check refuses, which stays as it is
(`openspec/specs/roadmap-refine/proposal/spec.md:331`), the check of an unknown hook, and the
`precommit_hooks` list of the refine request.

## Decisions

- Add the placeholder `{stage}` to `refine_command_hook_stage` and pass the stage that
  `_precommit_hook` returns. That stage already holds `pre-commit` for a command with no
  `--hook-stage`, so the default case keeps its words (`proof_commands.py:196`).
- Keep `{choices}`, which `_precommit_findings` builds as `` `--hook-stage manual` `` from the
  stages of the hook (`proof_commands.py:235`), and add the sentence `or, if the change adds the
  stage, use another command that proves the criterion, for example the command that CI runs`.
  The text then gives both ways out that the issue asks for.

The text reads:

```
`pre-commit run {hook}`: the hook does not run in the stage {stage}. Add {choices} or, if the
change adds the stage, use another command that proves the criterion, for example the command
that CI runs.
```

## Rejected alternatives

- Keep the literal `pre-commit` in the text and add only the sentence of a change that adds the
  stage. Rejected: the message still contradicts the command, as the run in the proposal shows
  against the text at `src/devops_cli/lang/en/messages.py:3585`.
- Pass only the stage and keep the text `Add {choices}`. Rejected: it gives no way out for an item
  whose change adds the stage, which #12226 (open) is.
- Name the hook stages in the text with a new placeholder, in place of `{choices}`. Rejected:
  `_precommit_findings` already builds the option forms that the model copies, and the issue asks
  to name both the stage of the command and the stage of the hook.
- Fail no command of a hook of the config when the change adds the stage. Rejected: the check
  cannot read the change of the item, and a hook of the config in a stage that it does not run in
  still fails the check (`openspec/specs/roadmap-refine/proposal/spec.md:331`).

## Risks / Trade-offs

- [The text of the message grows in the repair request of the model] -> one sentence of about 25
  words, in a message that refine already sends on the failing check.
- [A test that asserts words of the message breaks on a later wording change] -> the tests assert
  the two facts that the acceptance criteria name, the requested stage and the hook stage, and the
  remedy for a change that adds the stage.
