# Spec Delta

## ADDED Requirements

### Requirement: A re-read of an issue that is no item names the reason

When the implement run re-reads an issue that is no item, it SHALL raise `RoadmapImplementError` with the first reason that the issue is no item: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label.

#### Scenario: The run re-reads an onboarding issue

- **WHEN** a test in `tests/roadmap/implement/test_roadmap_implement_phases.py` re-reads an onboarding issue
- **THEN** the raised error gives the onboarding reason, and `uv run pytest tests/roadmap/implement/test_roadmap_implement_phases.py -q` passes
