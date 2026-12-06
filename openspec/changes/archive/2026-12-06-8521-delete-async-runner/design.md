# Design

## Decisions
- Delete the async process runner path rather than porting it to `anyio`, since #8042 removed its sole product caller and `anyio` `Process.aclose` would still require custom group-stop logic.
- Configure `"audit-command"` in `[tool.uv] preview-features` in `pyproject.toml` so `uv audit`, `uv check`, and malware checks read preview settings directly without per-invocation flag injection glue.
- Keep `DEFAULT_SHELL_STOP_POLL_SECONDS` because synchronous `_wait_for_children_to_end` uses it (#8514).
- Add `"uv"` to `LIVE_ALLOWLIST` in `tests/support/live_marks.py` so the `test_uv_flag_contract` contract test complies with the `@pytest.mark.live` collection ratchet (#5250).

## Rejected alternatives
- Porting `run_subprocess_async` to `anyio`: adds maintenance cost and a dependency surface with zero product callers.
- Passing `--preview-features audit-command` in `.pre-commit-config.yaml`: duplicates repository configuration already held in `pyproject.toml`.
