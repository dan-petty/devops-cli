# Proposal: #8987

## Why

The stage job previously built evaluation facts with no agent traces (`build_run_facts()`), dropped repeated reads/searches and tool errors to zero, and wrote `0` when counts were unavailable. It also lacked `"grep"` and `"list_files"` in `_SEARCH_TOOLS`, which caused repeated stock Coder searches to read as `0`.

## What Changes

- Add `"grep"` and `"list_files"` to `_SEARCH_TOOLS` in `attempt_evaluation.py`.
- Allow `int | None` counts on `RunFacts`, keep missing counts as `None`, and write `unknown` in `format_evaluation_line`.
- Build `RunFacts` from captured Coder messages (`RunTrace.absorb`) inside `run_stage_agent`, store them on `StageOutcome.facts`, and pass them through `StageAttempt.facts`, `check_in`, and `deadline_end` into attempt evaluation.

## Capabilities

### Modified Capabilities

- `roadmap-attempt-evaluation`: extract stage evaluation facts from captured Coder tool traces and write `unknown` for missing counts instead of `0`.

## Impact

- `src/devops_cli/roadmap/attempt_evaluation.py`
- `src/devops_cli/roadmap/stage/stage_job_phases.py`
- `src/devops_cli/roadmap/stage/stage.py`
- `src/devops_cli/roadmap/stage/stage_job.py`
- `tests/roadmap/test_attempt_evaluation.py`

## Feasibility

Verified that stock `Coder` exposes `FILE_TOOL_NAMES` (`read_file`, `write_file`, `edit_file`, `list_files`, `grep`) and `SHELL_TOOL_NAMES`, `RunTrace.absorb` extracts tool outcomes and `first_request_input_tokens`, and `capture_run_messages()` captures partial traces before failures.

## Existing Tool Considered

Reuse the repository's existing `RunTrace`, `RunTrace.absorb`, `build_run_facts`, and `pydantic_ai.capture_run_messages()` rather than introducing a new trace parser.
