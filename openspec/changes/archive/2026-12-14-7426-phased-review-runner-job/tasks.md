# Tasks: Phased review runner Job (#7426)

- [x] Add failing tests for phased review CLI options, `prepare`/`agent`/`publish` isolation, stop outside a runner, Job args/credentials, mode handling, 409 conflict handling, and `plan` mode ledger guard.
- [x] Add `ServiceRow.REVIEW`, `ROW_TOKEN_PERMISSIONS[ServiceRow.REVIEW]`, `REVIEW_COMPONENT`, and `job_probe` unit.
- [x] Implement `src/devops_cli/roadmap/steps/review_phases.py` and update `src/devops_cli/commands/roadmap_step_review.py` and help text.
- [x] Implement `src/devops_cli/roadmap/review_row.py` and wire `watch_row.py` ledger guard and launcher round.
- [x] Run tests, `ruff`, `mypy`, `devops docs generate`, `devops docs check`, and archive the OpenSpec change.
