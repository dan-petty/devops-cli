# Design

## Decisions
- **Delete `step_tokens` and `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` now**: Settings loading ignores unknown keys (`test_a_config_file_that_still_names_a_removed_stage_setting_loads_and_the_setting_is_gone`), so removing the Pydantic field and default constant now is safe even before the next live ConfigMap apply.
- **Keep limit-class registry consistent**: Move `DEFAULT_ROADMAP_STAGE_STEP_TOKENS` from `CLASSES` to `REMOVED` in `tests/roadmap/test_roadmap_limit_classes.py` (which enforces no removed constant returns) and remove the dead step-budget window assertions alongside it.

## Rejected alternatives
- **Waiting for a live cluster ConfigMap apply before deleting the code field**: Rejected because extra keys in loaded YAML are ignored, and cluster applies happen after merge.
