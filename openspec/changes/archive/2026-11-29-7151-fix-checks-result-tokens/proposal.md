# Proposal: Log tokens on fix-checks result lines

## Issue

Closes #7151.

## Why

The `fix_checks` model repair runs in the `agent` container while `fix_checks_row._report` runs later in the `service` container and logs `roadmap job result:` without `tokens=`, leaving `devops roadmap eval grades` with no efficiency metrics for `fix_checks`.

## What Changes

- Add optional `tokens: int | None = None` to `Fixed`, `FixChecksReport`, and `FixRound.report` in `src/devops_cli/roadmap/steps/fix_checks.py`, serializing `"tokens"` in `FixChecksReport.to_json()` only when set.
- Propagate `outcome.input_tokens + outcome.output_tokens` into `Fixed.tokens` from `model_fix` (`src/devops_cli/roadmap/steps/fix_checks_repair.py`).
- Persist `counts={"tokens": model.tokens}` in `AgentOutcome` during `agent_phase` and read `outcome.counts.get("tokens")` in `publish_round` (`src/devops_cli/roadmap/steps/fix_checks_phases.py`).
- Parse optional `"tokens"` from the Job result line in `src/devops_cli/roadmap/fix_checks_row.py` and pass it in `counts` to `log_job_result`.
- Add unit tests covering `FixChecksReport.to_json`, phased propagation, `_report` logging, `model_fix`, and `grade_report`.

## Capabilities

### Modified Capabilities

- `roadmap-fix-checks`: Carry optional model repair token counts from `model_fix` through `AgentOutcome` and `FixChecksReport` to `fix_checks_row._report` and `eval grades`.

## Impact

- `src/devops_cli/roadmap/steps/fix_checks.py`
- `src/devops_cli/roadmap/steps/fix_checks_repair.py`
- `src/devops_cli/roadmap/steps/fix_checks_phases.py`
- `src/devops_cli/roadmap/fix_checks_row.py`
- `tests/roadmap/steps/test_roadmap_step_fix_checks.py`
- `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`
- `tests/roadmap/test_roadmap_fix_checks_row.py`
- `openspec/specs/roadmap-fix-checks/spec.md`
