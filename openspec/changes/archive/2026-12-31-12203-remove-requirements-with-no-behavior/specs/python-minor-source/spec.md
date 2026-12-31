# Spec Delta

## MODIFIED Requirements

### Requirement: The review floor follows the helper
The analysis environment SHALL build its `py<major><minor>` floor from the project file of the reviewed project.

#### Scenario: A project on 3.13
- **WHEN** `uv run pytest tests/review/test_review_group_analysis.py` builds the environment of a project with `requires-python = ">=3.13"`
- **THEN** the language floor is `py313`

### Requirement: No source file copies a Python minor
The Python files under `src/` SHALL hold no `"py314"`, `"3.14"`, `">=3.14"`, `(3, 14)` or `python:3.14-slim` literal.

#### Scenario: The literal scan
- **WHEN** `git grep -nE '"py314"|"3\.14"|">=3\.14"|\(3, 14\)|python:3\.14-slim' -- 'src/**/*.py'` runs
- **THEN** it prints nothing
