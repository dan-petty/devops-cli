# Spec Delta

## ADDED Requirements

### Requirement: The stage job names the reason that a named issue is no item

When `--job-item` names an issue that is no item, the stage selection SHALL give the first reason that the issue is no item: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label.

#### Scenario: A named onboarding issue

- **WHEN** a test in `tests/roadmap/stage/test_roadmap_stage_selection.py` selects an onboarding issue by number
- **THEN** the stage verdict gives the onboarding reason, and `uv run pytest tests/roadmap/stage/test_roadmap_stage_selection.py -q` passes

#### Scenario: A named issue of a skipped author

- **WHEN** a test in the same file selects an issue by number whose author is in `roadmap.skip_authors`
- **THEN** the stage verdict gives the skipped-author reason, and `uv run pytest tests/roadmap/stage/test_roadmap_stage_selection.py -q` passes
