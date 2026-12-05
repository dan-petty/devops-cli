# Proposal: #5177

## Why

A single setting (`ai.tasks.<task>.model`) routes every attempt of a workflow to one model. A wrong move drops the grade of the whole workflow and nothing reverts it (`#5164`). The Service needs a model trial mechanism that tests a candidate model safely before any person proposes a ConfigMap change.

## What Changes

- Add `roadmap.model_trials` settings (`ModelTrialConfig`: `task`, `candidate`, `mode`, `share`, `min_attempts`, `max_days`, `reason`, optional `name`) with an empty default list.
- Add `scipy==1.18.1` as a declared project dependency in `pyproject.toml`.
- Add `src/devops_cli/roadmap/model_trials.py` with:
  - Stable SHA-256 item-number share routing (`is_candidate_item`, `resolve_task_model_choice`).
  - Statistical trial evaluation (`evaluate_trial`) using `statsmodels` (`test_proportions_2indep`, Wilson lower bound via `measure_grade`) and `scipy.stats.mannwhitneyu` with the `move`, `revert` (6-hour zero-success window and `p < 0.05` degradation), and local grade-80 / 25% efficiency rules.
  - Record formatting (`TrialDecision.format_record`) holding `trial=<name>`, `outcome=<outcome>`, p-value, and Wilson interval.
- Extend `get_task_model` with optional `item` and `trial` keywords so `stage`, `implement`, and `fix_checks` route share trials stably without changing loaded settings, and record `trial` and `model` into `AttemptContext`.
- Extend `AttemptContext` / `log_job_result` to emit `trial=` (and `model=` when routed) on result lines.
- Support `shadow` model trials in `DecisionRecord` / `ResolverChain`, recording both the current band and the candidate band while applying only the current model band.

## Capabilities

### New Capabilities

- `roadmap-model-trials`: Configure, route, record, and statistically evaluate `share` and `shadow` model tier trials for roadmap workflows without mutating task settings.

## Impact

- Affected modules: `pyproject.toml`, `src/devops_cli/config/settings.py`, `src/devops_cli/ai/client/factory.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/decision_point.py`, `src/devops_cli/roadmap/model_trials.py`, and call sites in `stage`, `implement`, and `fix_checks`.
- Default `roadmap.model_trials` stays empty, so existing behavior does not change until a person merges a trial configuration.

## Feasibility

Verified on `origin/main`:
- Dependency `#5176` (`model=` and `route=` on result lines and `job_grade_report.py`) and `#5173` (`grade_check.py`) are merged and closed.
- `statsmodels==0.15.0` is already in `pyproject.toml`, `scipy==1.18.1` is already in `uv.lock`, and `measure_grade` in `src/devops_cli/roadmap/job_grade.py` already computes Wilson intervals via `proportion_confint`.
- Fix-plan was deleted by `#8280`, so share routing wires `stage`, `implement`, and `fix_checks` per the issue comment.

## Existing Tool Considered

Considered `BerriAI/litellm` (already in use by the repository): LiteLLM splits traffic by weight between deployments of one model group, but sees no item identity, no recorded shadow answer, and no two-proportion / rank-sum / 6-hour revert rule. Built trial logic atop `statsmodels` and `scipy` instead (estimate: 0.4M tokens, ~10 hours elapsed).
