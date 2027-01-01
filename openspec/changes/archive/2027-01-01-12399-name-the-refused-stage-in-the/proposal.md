# Proposal

## Why

Issue #12399: the form check `unrunnable_command` of refine refuses a `pre-commit run` command
whose hook does not run in the stage that the command names, and the refusal always names the stage
`pre-commit`. The message contradicts the command, so the model cannot see which stage to correct.

The check gives the message at `src/devops_cli/roadmap/refine/proof_commands.py:236`, which passes
the hook and the choices of stage and no stage of the command. The text at
`src/devops_cli/lang/en/messages.py:3585` holds the literal `pre-commit`:

```
`pre-commit run openspec-archived`: the hook does not run in the stage pre-commit. Add `--hook-stage manual`.
```

That line came from `unrunnable_commands` over the command
`` `pre-commit run openspec-archived --hook-stage pre-push` `` with the stages of the
`.pre-commit-config.yaml` of this commit, where `openspec-archived` holds the stage `manual` only.
The command names `pre-push`, and the message names `pre-commit`.

An item whose change adds a stage to a hook cannot pass the check at all: the right proof command
names the new stage, and the configuration of this commit does not hold it. #12226 (open) is such
an item. Its hook `ast-grep-test` has the stage `pre-commit` only, and its proof command names the
stage `manual`. The refusal said `the hook does not run in the stage pre-commit. Add
`--hook-stage pre-commit`.`, which names a stage that the command did not ask for. The check
itself stays as strict as it is; only the message changes.

## What Changes

- `refine_command_hook_stage` in `src/devops_cli/lang/en/messages.py` takes the stage that the
  command requests and names it, and names the remedy for a change that adds the stage: another
  command that proves the criterion, for example the command that CI runs.
- `_precommit_findings` in `src/devops_cli/roadmap/refine/proof_commands.py` passes the stage that
  `_precommit_hook` reads (`pre-commit` when the command has no `--hook-stage`), together with the
  stages of the hook. A command in a stage that the hook does not have still fails the check.
- The proof-command test module `tests/roadmap/refine/test_roadmap_refine_proof_commands.py` gets
  three cases: a command of the stage `pre-push` of a hook of the stage `manual` only, a command
  with no `--hook-stage`, and the remedy for a change that adds the stage.
- `docs/roadmap/refine.md` describes the failure text of the check, in the same sentence that
  describes the `pre-commit run` part of `unrunnable_command`.
- This change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/proposal`: new requirement `The hook stage refusal names the stage of the command
  and the stages of the hook`. The existing requirement `A criterion names only commands that run`
  stays as it is: the check keeps its strictness.

## Impact

- `src/devops_cli/lang/en/messages.py`: the text `refine_command_hook_stage`.
- `src/devops_cli/roadmap/refine/proof_commands.py`: its one caller and the stage it passes.
- `tests/roadmap/refine/test_roadmap_refine_proof_commands.py`: three test cases of the message.
- `docs/roadmap/refine.md`: one sentence of the description of the check.
- No new dependency, no new command and no new option. The set of commands that the check refuses
  does not change.

## Feasibility

- Confirmed on `main` at bb88cc24, the commit that the issue names, with
  `sed -n 3584,3586p src/devops_cli/lang/en/messages.py`: the text holds the literal
  `the hook does not run in the stage pre-commit`.
- Confirmed with `sed -n 234,237p src/devops_cli/roadmap/refine/proof_commands.py`: the line that
  formats the text passes `hook` and `choices` only, and `_precommit_hook` returns the stage that
  the command names.
- Confirmed by the reproduction of the issue:

  ```python
  import pathlib
  from devops_cli.roadmap.refine.proof_commands import precommit_hook_stages, unrunnable_commands

  stages = precommit_hook_stages(pathlib.Path(".pre-commit-config.yaml").read_text())
  text = "`pre-commit run openspec-archived --hook-stage pre-push` passes"
  print(stages.get("openspec-archived"))
  print(unrunnable_commands(text, hook_stages=stages))
  ```

  It printed `frozenset({'manual'})` and
  ``['`pre-commit run openspec-archived`: the hook does not run in the stage pre-commit. Add `--hook-stage manual`.']``.
  The command names `pre-push` and the message names `pre-commit`.
- Confirmed with `openspec/specs/roadmap-refine/proposal/spec.md:331`: a hook of the config in a
  stage that it does not run in still fails the check, so this change corrects the message only.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives block of the issue body records verdict `none`. `pre-commit` refuses such a
command with `No hook with id ... in stage ...` only when it runs (`https://pre-commit.com`), and
refine checks the text of a plan and runs no command of it. No open, maintained library corrects
the text of a message of this repository.

The change corrects one internal text and its caller (`src/devops_cli/lang/en/messages.py:3584`
and `src/devops_cli/roadmap/refine/proof_commands.py:236`). It builds no tool and deletes no
internal code: no library covers this need.

## Open questions

None.
