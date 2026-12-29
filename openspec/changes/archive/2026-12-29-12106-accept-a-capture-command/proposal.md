# Proposal

## Why

`publish` refuses a correct plan when its capture command quotes a text that holds `tests/` (#12106). The plan of #12103 parsed the shell text `cd /work/repo && pytest -q tests/x.py` with an outside parser. The rule searched the whole command for `tests/`, so it took the command for one that reads a test of the repository. The item then waited 1 hour for its next attempt.

## What Changes

- The rule reads the words of the capture command. It refuses the command only when a word is a path under `tests/`. A quoted text with a space is no path. `shlex` finds the operators of the shell, so a redirect inside a quoted text writes no file.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: a test path inside a quoted text does not make a command a read of a test.

## Impact

- `src/devops_cli/roadmap/stage/stage_plan_checks.py` and its test.

## Feasibility

**Premise verdict:** holds. On `main`, `_is_capture` gives false for the command of #12103, and true for the same command without `tests/` in its quoted text.

## Existing Tool Considered

`shlex` of the standard library splits the command, and the module uses it already. The change adds no tool.
