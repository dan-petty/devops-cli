# Proposal: #9580

## Why
The check `unrunnable_command` exempts a named `devops` command only (#9580). `_precommit_findings` in `src/devops_cli/roadmap/refine/proof_commands.py` takes no `exempt_text`, and `unrunnable_commands` gives `exempt_text` to `_devops_findings` only. `_is_exempt`, the negation words and the target mark apply on the `devops` path only. `docs/roadmap/refine.md` says that a command which the problem statement or a criterion requirement names needs no resolution, and does not limit that rule to `devops` commands. The item #7504 failed with `pre-commit run sloth-render`, a hook that the plan adds.

## What Changes
- `_is_exempt` takes the needle of the command (`devops <group>` or the id of a hook) in place of the tokens of a `devops` command, so the hook path reuses it.
- `_precommit_findings` takes `exempt_text` and skips a hook that the config does not hold when `_is_exempt` covers it: the text names the id of the hook as a whole word inside a code span, a negation stands before it, or the mark `(target)` or `(example)` follows it.
- A hook of the config keeps its stage check: a command that runs it in a stage that it does not run in still fails.
- `docs/roadmap/refine.md` says that the rule covers a hook that the config does not hold.

The change fits one pull request.

## Capabilities
- `roadmap-refine/proposal`: MODIFIED requirement "A command that a criterion adds or rejects needs no resolution".

## Impact
- A plan that adds a pre-commit hook and runs it in a criterion passes the form check when its problem statement or a requirement names the id of the hook as a whole word inside a code span. A mistyped hook that no text names still fails.

## Feasibility
- `unrunnable_commands` (`src/devops_cli/roadmap/refine/proof_commands.py`) passes `exempt_text` to `_devops_findings` only, and `refine_command_hook_unknown` in `src/devops_cli/lang/en/messages.py` is the line that a hook that the config lacks gives.
- `tests/roadmap/refine/test_roadmap_refine_proof_commands.py` runs the check with a hook table and proves the new cases.

## Existing Tool Considered
`pre-commit` itself cannot check a plan text, and the check is a part of the form check of refine. The change reuses `_is_exempt` and adds about 5 lines. Build cost: under 20k tokens. The change deletes no internal code.
