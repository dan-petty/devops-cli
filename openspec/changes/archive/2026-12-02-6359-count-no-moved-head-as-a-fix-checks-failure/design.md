# Design

## Decisions

1. **Subclass exception at checkout boundary (`HeadMovedError`)**: `open_checkout` continues to raise `RoadmapImplementError` directly for unit tests that validate checkout invariants (`test_the_checkout_refuses_a_missing_head_branch_or_another_head`), using `HeadMovedError(RoadmapImplementError)` specifically when `clone.lease` is non-empty and differs from `status.head_sha`. `prepare_round` catches `HeadMovedError` and returns `FixChecksReport(result=SKIPPED, reason="Head has moved")` without mutating store marks or starting agent work; both `prepare_phase` and `repair_round` return that report cleanly so the CLI exits 0.
2. **Outcome metadata in `fix_checks_row._report`**: Extract an internal `_OutcomeEntry(outcome, tokens, reason)` from pod result JSON so `_report` suppresses `log_job_result` whenever `outcome == "skipped"` and `reason.startswith("Head has moved")` (covering both `"Head has moved"` and `"Head has moved: the lease refused the push"`). The Job annotation, unit record, and `devops_cli_service_fix_checks_jobs_total{result="skipped"}` counter still update so the Job is not reported twice and the unit does not retry.
3. **Pull request head re-read before fix-checks Job start**: Enable `check_head=True` on `_FixSpec` for `run_fix_checks_round` (leaving `fix-conflict` untouched). Right before `unit_builder` and `queue.start`, query `get_pull_status(repo, pull)` via `get_github_session().client` (injectable via optional `head_of` for isolated Kubernetes-only tests). Skip creation when the pull request is closed/missing or its live `head_sha != unit_due.head`.

## Rejected alternatives

- **Returning `skipped` directly from `open_checkout`**: Would change the `Repair.checkout` return contract (`PullCheckout`), duplicate report construction inside the git helper, and break callers/tests expecting `open_checkout` to raise on mismatched remote tips.
- **Omitting `log_job_result` for all `skipped` results regardless of reason**: Other skip reasons (such as `No failed check on head` or `ready_only` skips) follow existing reporting expectations; scoping suppression to `Head has moved` skips keeps behavior explicit and minimal.
- **Re-reading pull requests in `watch_row` only**: Checking inside `fix_checks_row._run_fix_round` covers both direct `run_fix_checks_round` calls and `watch_round` as close to Job creation as possible.
