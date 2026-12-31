# Proposal: #12247

## Why

Each `devops gh` call loads the code of the agents before it sends its request. On a busy computer with 16 cores, the import of `devops_cli.commands.gh` used 37.5 s of processor time and loaded 3,139 modules. Many agents call this command, so its start also slows each other process of the computer.

`commands/gh.py` imports `devops_cli.github.metrics`, which only the command `metrics` uses. That module loads `roadmap.explain` and `roadmap.dependencies`, and these load `pydantic_ai`, `fastmcp`, `logfire` and `pydantic_ai_harness`.

## What Changes

- `commands/gh.py` loads `devops_cli.github.metrics` with a lazy import, at the first use of one of its names.
- The test of the start of `gh` and `pr` also refuses `pydantic_ai` and `fastmcp`. It fails on the code before this change.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gate-rows`: the modules that a GitHub command does not load at its start.

## Impact

- Changed: `src/devops_cli/commands/gh.py` and its test.
- On the same busy computer, the import now uses 7.6 s to 8.1 s of processor time and loads 1,144 modules.
- The commands, their output and their options stay. The first use of `devops gh metrics` loads the module, as before.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- `python -X importtime -c "import devops_cli.commands.gh"` gives 62 % of the time to `devops_cli.github.metrics`. py-spy shows running calls in the import of `pydantic_ai` below that line.

## Existing Tool Considered

Python 3.15 has lazy imports (PEP 810), and `commands/config.py` uses them. The change adds no tool.
