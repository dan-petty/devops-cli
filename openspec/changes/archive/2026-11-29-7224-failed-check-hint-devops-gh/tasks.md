# Tasks: Use devops gh in the failed-check log hint

- [x] Add failing tests in `tests/commands/test_pr.py` checking `MESSAGES.pr.failed_check_log_hint` in both `devops pr monitor` and `devops pr check-readiness`.
- [x] Add `failed_check_log_hint` to `PrMessages` in `src/devops_cli/lang/en/messages.py`.
- [x] Use `MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>")` in `_handle_monitor_exit` and `_render_merge_readiness` in `src/devops_cli/commands/pr.py`.
- [x] Run `tests/commands/test_pr.py`, `devops ci --check`, and `devops ci fail-to-pass --base origin/main`.
