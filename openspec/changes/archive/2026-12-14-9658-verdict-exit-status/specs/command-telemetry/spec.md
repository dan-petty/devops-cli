## ADDED Requirements

### Requirement: Check verdicts of gh pr checks pass-through and pr check-readiness exit as verdict
The pass-through path of `devops pr checks` (`--json`, `-q`, `-t`) SHALL raise `VerdictExit` with `gh`'s exit code when `gh` exits 8, exits 1 with at least one check row on stdout, or exits 1 with `no checks reported` on stderr, keeping `typer.Exit` for read failures. `devops pr check-readiness` SHALL raise `VerdictExit(1)` when any blocker is outside `READ_FAILURE_KINDS` (`CHECKS_UNREAD`, `THREADS_UNREAD`, `READINESS_UNREAD`), keeping `typer.Exit(1)` otherwise.

#### Scenario: Verdicts record status verdict and read errors stay status error
- **WHEN** `uv run pytest -n 4 tests/commands/test_pr_verdict_exits.py` runs
- **THEN** pending/failed/no-checks-reported pass-through runs and non-read-failure readiness blockers record `status="verdict"` on `devops_cli_command_total`, while auth/read failures record `status="error"`
