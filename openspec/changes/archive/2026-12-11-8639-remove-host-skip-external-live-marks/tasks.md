# Tasks: Remove the host skip and move the external live marks (#8639)

- [x] Empty `LIVE_EXTERNAL_ALLOWLIST` and admit opt-in suite markers (`record`, `k8s`, `browser`) in `tests/support/live_marks.py`.
- [x] Remove `_missing_live_binary` and its loop from `tests/conftest.py` and add `_deselect_by_marker` for `browser`.
- [x] Register `browser` in `pyproject.toml`, add `make test-browser` and extend `make test-openspec` in `Makefile`, and update `.github/workflows/ci.yml`.
- [x] Migrate all 15 external live marks across test files and update `src/devops_cli/roadmap/runner_tools.py`.
- [x] Update `tests/roadmap/test_live_allowlist.py`, `tests/invariants/test_hermetic_floor.py`, `docs/TESTING.md`, and ADR 0056 Status History.
- [x] Run pytest verification suites, `ruff`, `mypy`, `actionlint`, `zizmor`, and `docs-check`.
