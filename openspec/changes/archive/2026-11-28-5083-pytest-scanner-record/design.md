# Design

## Decisions
- Use pytest marker `record` deselected by `_deselect_by_marker(config, items, "record")` in `tests/conftest.py` and selected explicitly with `uv run pytest -m record`.
- Put scanner fixture recording logic in `tests/support/scanner_recording.py` with explicit `output_dir` and `tree_base` parameters so unit tests exercise the real recorder in `tmp_path` using a stub scanner binary on `PATH`.
- Store findings input trees under `tests/fixtures/scanner_runs/trees/<tool>/` and sanitize temporary tree/work directories to `{tree}` and `{workdir}` across `argv`, `cwd`, `stdout`, and `stderr`.

## Rejected alternatives
- Running `uv run python -c` from docstrings: bypasses pytest HOME isolation and risks clobbering host tool binaries.
- Adding a new `pytest --record` CLI flag or environment variable: `_deselect_by_marker` already provides uniform opt-in marker selection across the suite.
