# Tasks: #9518

## 1. rumdl paths (behavior)

- [x] 1.1 Add the failing test: the rumdl call of a clone with no Markdown config holds `--no-config --enable MD038,MD051,MD057` and no `--config`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [x] 1.2 Replace the fallback config with the rumdl options, and delete `_DEFAULT_RUMDL_TOML`, its file write and the `work_dir` argument of `_run_rumdl`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
