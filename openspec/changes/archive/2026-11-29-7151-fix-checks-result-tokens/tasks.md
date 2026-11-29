# Tasks: Log tokens on fix-checks result lines

- [x] Add failing tests in `tests/roadmap/steps/test_roadmap_step_fix_checks.py`, `tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`, and `tests/roadmap/test_roadmap_fix_checks_row.py`.
- [x] Add `tokens` to `FixChecksReport`, `Fixed`, and `FixRound.report` in `src/devops_cli/roadmap/steps/fix_checks.py` and populate it in `model_fix` and `fix_checks_phases.py`.
- [x] Extract `"tokens"` from the job result line in `src/devops_cli/roadmap/fix_checks_row.py` and pass it to `log_job_result`.
- [x] Update `openspec/specs/roadmap-fix-checks/spec.md` and run `devops ci --check` and `devops ci fail-to-pass --base origin/main`.
