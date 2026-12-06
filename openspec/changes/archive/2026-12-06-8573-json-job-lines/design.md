# Design

## Decisions
- Add `log_job_line(message, *, level=logging.INFO)` in `devops_cli.roadmap.job_result` backed by a `ContextVar` (`_JOB_LINES_ACTIVE`) set inside `job_lines_to_stderr`. Inside a job context it logs masked messages through `devops_cli.roadmap.job_result` so `JsonLogFormatter` writes JSON with `time` and `level`; outside a job context it falls back to `print_info` / `print_error` (`safe=True`).
- Inside `job_lines_to_stderr`, temporarily bind `logging.lastResort` to a `StreamHandler(sys.stderr)` configured with `JsonLogFormatter`, `TraceCorrelationFilter`, and `RepoContextFilter`, and restore the previous handler on exit.
- Wrap `_implement_job`, `_implement_phase`, `fix_checks_cmd`, and `fix_conflict_cmd` execution in `job_lines_to_stderr` and route the skipped-item line and error handlers through `log_job_line`.

## Rejected alternatives
- Replacing Rich console globally: affects interactive CLI formatting outside Job contexts and requires broader coupling.
- Adding custom formatters or dependencies: unnecessary when `JsonLogFormatter` and stdlib `logging.lastResort` already exist.
