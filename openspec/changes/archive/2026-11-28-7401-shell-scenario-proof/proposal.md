# Proposal: #7401

## Why
The stage plan reader validates proof commands in scenario code spans against `_SCENARIO_COMMAND_WORDS` (`src/devops_cli/roadmap/stage/stage_change.py:1157`), which lists project tools but omits shells (`zsh`, `bash`, `sh`). Non-Python repositories such as `dan-petty/dotfiles` prove shell aliases with live checks like `zsh -i -c 'alias ll'`, which `check_proposal` refuses unless paired with a workaround `git grep`.

## What Changes
- Add `"zsh"`, `"bash"`, and `"sh"` to `_SCENARIO_COMMAND_WORDS` in `src/devops_cli/roadmap/stage/stage_change.py` while keeping `len(words) > 1` in `_is_scenario_command` so lone shell words are still rejected.
- Add stage-reader tests in `tests/roadmap/stage/test_roadmap_stage_scenario_evidence.py` covering live shell checks (`zsh`, `bash`, `sh`), `git grep`, lone shell word rejection, and two scenarios each naming a live shell check.

## Capabilities

### Modified Capabilities
- `roadmap-stage/spec-delta`: Accept multi-word `zsh`, `bash`, and `sh` live-check commands as valid proof commands for changed config/manifest files while still rejecting lone shell words.

## Impact
- `src/devops_cli/roadmap/stage/stage_change.py`
- `tests/roadmap/stage/test_roadmap_stage_scenario_evidence.py`
- `openspec/specs/roadmap-stage/spec-delta/spec.md`

## Feasibility
Verified against `src/devops_cli/roadmap/stage/stage_change.py` (`_SCENARIO_COMMAND_WORDS` at line 1157 and `_is_scenario_command` at line 1179) and `tests/roadmap/stage/test_roadmap_stage_scenario_evidence.py`.

## Existing Tool Considered
The alternatives check on `#7401` recorded verdict `none`: code-span proof validation is the stage reader's own heuristic over Markdown spans; adding three entries to `_SCENARIO_COMMAND_WORDS` takes ~3 lines plus unit tests with no new parser dependency.
