# Proposal: Count verdict exits of gh pr checks and pr check-readiness as verdict (#9658)

## Why

The `--json`/`-q`/`-t` pass-through of `devops gh pr checks` and all blockers of `devops pr check-readiness` exited via plain `typer.Exit`, inflating command error metrics with normal check verdicts instead of `status="verdict"`.

## What Changes

- Add `is_passthrough_checks_verdict` in `src/devops_cli/github/check_verdict.py` and raise `VerdictExit` from `devops pr checks` pass-through when `gh` exits 8, exits 1 with check rows on stdout, or exits 1 with `no checks reported` on stderr; keep `typer.Exit` for real read failures.
- Add `BlockerKind.READINESS_UNREAD` and `READ_FAILURE_KINDS` in `src/devops_cli/github/merge_readiness.py`, use `READINESS_UNREAD` for unread draft reads, and raise `VerdictExit(1)` from `_emit_readiness_status` when any blocker is outside `READ_FAILURE_KINDS`.
- Add unit tests in `tests/commands/test_pr_verdict_exits.py`.
