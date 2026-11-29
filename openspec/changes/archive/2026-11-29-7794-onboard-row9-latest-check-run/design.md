# Design

## Decisions

- Import and call `latest_run_of_each_check` (`devops_cli.github.check_verdict`) inside `_read_checks` in `src/devops_cli/github/onboard/template_pr.py` over dict check-run entries returned by `session.paginate(...)`.
- Compute `ended`, `passed`, `successful`, `skipped`, and `failed` from the filtered latest runs, matching the semantics already used by PR merge readiness (`#5383`).

## Rejected alternatives

- Deduplicating only `failed` runs inside `template_pr.py` leaves stale entries in `successful`, `skipped`, and `ended`, and duplicates the `#5383` timestamp/app selection logic already implemented in `check_verdict.latest_run_of_each_check`.
