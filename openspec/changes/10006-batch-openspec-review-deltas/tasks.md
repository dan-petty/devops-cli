# Tasks: 10006-batch-openspec-review-deltas

- [x] Add `BIN_NODE` to `src/devops_cli/config/commands.py`.
- [x] Implement single-process `@fission-ai/openspec` `JsonConverter` batch reading with CLI fallback in `src/devops_cli/roadmap/project_review/openspec_read.py`.
- [x] Add unit tests in `tests/roadmap/project_review/test_review_openspec.py` for batch parsing, unread reporting, and CLI fallback.
- [x] Verify parity and runtime on real `2026-W46` and `2026-W50` archived changes, and pass `ruff`, `mypy`, `ty`, `ast-grep`, and `pytest`.
