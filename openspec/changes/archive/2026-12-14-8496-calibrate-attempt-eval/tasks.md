## Tasks

- [x] 1. Add `src/devops_cli/roadmap/attempt_calibration.py` implementing loader, swapped-half floor fitting, baselines, and `pydantic_evals` scoring.
- [x] 2. Add `src/devops_cli/commands/roadmap_eval_calibrate.py`, register `calibrate` in `roadmap_eval.py`, and add help strings in `lang/en/help.py`.
- [x] 3. Add `tests/fixtures/roadmap_eval/calibration/` (`bar.json` and 12 labelled JSON cases) and offline tests in `tests/roadmap/test_attempt_evaluation.py`.
- [x] 4. Regenerate CLI docs, verify ruff/bandit/mypy/pytest/docs-check, and archive the OpenSpec change.
