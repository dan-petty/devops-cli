# Change: Add read-only `devops pr merge-check` command (#9737)

## Why
`devops pr check-readiness` reports draft, check, thread, grounding, and readiness blockers, but it does not refuse a branch behind `main`, an active cluster Job for the item, or a pull request title over 72 characters. Agents need one read-only command that prints each criterion with `PASS` or `FAIL` and exits 0 only when every criterion holds.

## What Changes
- Add `src/devops_cli/github/merge_check.py` evaluating seven read-only criteria: `open_not_draft`, `merge_state`, `checks`, `threads`, `readiness`, `active_jobs`, and `title_length`.
- Extract `_evaluate_pr_readiness` in `src/devops_cli/commands/pr.py` so `devops pr check-readiness` and `devops pr merge-check` share the exact same readiness verdict.
- Add `devops pr merge-check` (`@dry_run_class("request-plan")`) printing one `PASS`/`FAIL` line per criterion and exiting 0 only when every criterion passes.
- Defer review-record criteria (distinct lenses and uncleared defect verdicts) to `#9793`.
- Regenerate CLI reference documentation (`docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md`).
- Add tests in `tests/commands/test_pr_merge_check.py` and register `pr merge-check` in `tests/commands/test_pr_dry_run.py`.

## Impact
- Affected specs: `pr-merge-readiness`
- Affected code: `src/devops_cli/github/merge_check.py`, `src/devops_cli/commands/pr.py`
- Affected docs: `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md`
- Affected tests: `tests/commands/test_pr_merge_check.py`, `tests/commands/test_pr_dry_run.py`
