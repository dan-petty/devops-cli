# Proposal: #5525

## Why

The result line of a roadmap job gives a failure class (such as `plan_defect` or `tests_lost`), which names the symptom but not the underlying cause. An operator or agent must inspect individual attempt traces by hand to learn why attempts failed. Adding an optional post-attempt evaluation step records deterministic run facts and structured decision-model answers without modifying the job result, record, issue, or branch.

## What Changes

- Add `roadmap.<job>.evaluate` (`off`, `failures`, `sample`, `all`, default `off`) and `roadmap.<job>.evaluate_sample` (default `0.1`) settings with explicit validation naming the setting and accepted modes.
- Add `src/devops_cli/roadmap/attempt_evaluation.py` with deterministic `build_run_facts`, stable attempt sampling (`should_evaluate`), per-job registered questions with normalized option probabilities summing to `1.0`, safe `ai.decision_model` invocation with `outcome=unavailable` fallback, and sanitized `roadmap job evaluation:` logging (`job`, `repo`, `item`, `attempt`, facts, and bounded names).
- Invoke optional evaluation after attempt end writes (starting with `stage` in `stage_job.py`).
- Extend `devops roadmap eval grades` (`job_grade_report.py`) to query evaluation lines from Loki and print cause shares for each job with 5 or more evaluated attempts.

## Capabilities

### New Capabilities
- `roadmap-attempt-evaluation`: Optional post-attempt evaluation emitting `roadmap job evaluation:` lines and reporting cause shares in `devops roadmap eval grades`.

## Impact

- `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`
- `src/devops_cli/roadmap/attempt_evaluation.py`, `src/devops_cli/roadmap/job_result.py`
- `src/devops_cli/roadmap/stage/stage_job.py`, `src/devops_cli/roadmap/stage/stage.py`
- `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`
- `tests/roadmap/test_attempt_evaluation.py`

## Feasibility

Verified against `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/round_log.py`, `src/devops_cli/roadmap/stage/plan_state.py`, `src/devops_cli/roadmap/job_grade_report.py`, and `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` on `origin/main`. Calibration on 30 hand-labelled attempts is split into #8496.

## Existing Tool Considered

Pydantic Evals (`https://pypi.org/project/pydantic-evals`, MIT) is in use for batch evaluation over fixed case sets (#8496), not live post-attempt telemetry.
