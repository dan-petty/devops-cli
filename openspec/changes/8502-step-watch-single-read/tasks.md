# Tasks

## 1. One read of the step

Kind: behavior.

- [x] 1.1 Add `test_watch_reads_once_and_returns_pending` to `tests/roadmap/steps/test_roadmap_step_watch.py` and `test_watch_cmd_refuses_poll_options` to `tests/commands/test_roadmap_step_watch.py`, with the `clock` fixture and the `github_api_and_gh` fake.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_watch.py tests/commands/test_roadmap_step_watch.py`
- [x] 1.2 Delete the block loop of `watch`, `_MAX_CONSECUTIVE_READ_FAILURES` and the imports that become unused. Remove `--block/--no-block`, `--timeout` and `--interval` from the command and their help fields. Delete the three step tests that patch `_read_watch_state` and the clock, and move the two command tests that patched `watch` to the `github_api_and_gh` fake.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_watch.py tests/commands/test_roadmap_step_watch.py tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py`

## 2. Documents

Kind: documents.

- [x] 2.1 Rewrite the help text `step_watch` and the docstrings of the step and the command, and regenerate `docs/commands/roadmap.md`.
  - Verification: `$ uv run devops docs generate --check`

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
