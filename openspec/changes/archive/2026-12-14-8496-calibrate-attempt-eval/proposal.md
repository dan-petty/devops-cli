# Proposal: Calibrate the attempt evaluation questions (#8496)

## Why

Issue #5525 requires measured offline calibration on labelled failed attempts before changing `roadmap.<job>.evaluate` from `off`. No calibration command or report exists to fit probability cuts across swapped halves (ADR 0044 rule 4) or remove questions that add no information beyond failure class and run facts.

## What Changes

- Add `src/devops_cli/roadmap/attempt_calibration.py` with Pydantic models for `bar.json` and per-attempt case JSON files, stratified swapped-half splitting via `decision_fit.halves`, lowest-floor cut fitting, `pydantic_evals` agreement scoring, and failure-class / run-facts majority baselines.
- Add `devops roadmap eval calibrate --cases <folder>` (`src/devops_cli/commands/roadmap_eval_calibrate.py`) registered in `src/devops_cli/commands/roadmap_eval.py`.
- Add 12 synthetic offline calibration fixtures in `tests/fixtures/roadmap_eval/calibration/` and offline tests in `tests/roadmap/test_attempt_evaluation.py`.

## Impact

- Offline deterministic JSON report (`attempts`, `retained`, `removed`) making zero model or network requests.
- Enables the post-release 30-attempt live calibration step without further code changes.
