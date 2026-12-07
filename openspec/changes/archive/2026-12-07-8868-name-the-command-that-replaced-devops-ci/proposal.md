# Name the command that replaced devops ci in two living specs

## Why

Closes #8868. #8578 deleted the `devops ci` command. Two living specs still name it: `openspec/specs/agent-instructions/spec.md:221` (the rule detail that moved out of the `AGENTS.md` template, `devops ci fail-to-pass`) and `openspec/specs/tag-gateway-budgets/spec.md:27` (the scenario command `uv run devops ci --check --only docs`). A reader who follows the scenario runs a command that the CLI does not hold.

## What Changes

- `agent-instructions`: `devops ci fail-to-pass` becomes `devops test fail-to-pass`, the command that `.github/workflows/fail-to-pass.yml` runs.
- `tag-gateway-budgets`: the scenario command becomes `uv run devops docs check`, the docs check that replaced it.

## Capabilities

None. The change edits two lines of text, so it carries no spec delta (`skip_specs`). The pull request edits living specs by hand, with the archived folder of this issue, as the grounding check requires.

## Impact

No behavior changes.

## Feasibility

`uv run devops test fail-to-pass --help` and `uv run devops docs check` both run on `main`, and `git grep -n "devops ci" -- openspec/specs` finds no other line after the change.

## Existing Tool Considered

None is necessary: the change edits two lines. `git grep` finds the lines.
