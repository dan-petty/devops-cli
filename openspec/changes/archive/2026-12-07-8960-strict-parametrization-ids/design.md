# Design

## Decisions
- Use `dict.fromkeys(...)` in `test_subprocess_env_file_write.py` so lowercase entries remain deduplicated while preserving insertion order.
- Format `test_dry_run_classifications` IDs as `<module>.<callback_name>` so functions sharing a name across modules stay distinct and readable in test reports.
- Label the 5 lambdas in `test_roadmap_stage_title.py` via `pytest.param(..., id=...)` rather than extracting trivial helper functions solely for names.
- Enable `strict_parametrization_ids = true` in `pyproject.toml` with a reference comment to `#8960`.

## Rejected alternatives
- Writing a custom uniqueness check in each test module (duplicates built-in pytest functionality).
- Setting `strict = true` in `pyproject.toml` (also enables `strict_config`, `strict_markers`, and `strict_xfail`, which is broader than needed).
