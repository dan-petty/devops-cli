# python-minor-source Specification

## Purpose

Where the Python minor of devops-cli and of a reviewed project comes from: one helper that reads the requires-python of the project, the installed distribution or the running interpreter, and one function for the default container image, so that no source file copies a minor.

## Requirements

### Requirement: One helper gives the Python minor
`get_project_python_version` SHALL return the `major.minor` of the lowest bound of the `requires-python` of the project file, else of the `Requires-Python` of the installed devops-cli distribution, else of the running interpreter, read at call time. A specifier of `>=3.13`, `~=3.13`, `<4,>=3.13` or `>=3.13.1` SHALL give `3.13`.

#### Scenario: A reviewed project
- **WHEN** `uv run pytest tests/config/test_metadata.py` gives the helper a `pyproject.toml` with `requires-python` of `>=3.13`, `~=3.13`, `<4,>=3.13` or `>=3.13.1`
- **THEN** the helper returns `3.13`

#### Scenario: The distribution and the interpreter
- **WHEN** the project file gives no usable value and the distribution says `Requires-Python: >=3.13`, or no source answers and `sys.version_info` is 3.13
- **THEN** the helper returns `3.13`

### Requirement: One function gives the default image
`default_python_image` SHALL return `python:<major>.<minor>-slim` from `sys.version_info`, and the default of each sandbox, docker, test and gateway tune image SHALL call it.

#### Scenario: A patched interpreter
- **WHEN** the test patches `sys.version_info` to 3.13 and calls `default_python_image`
- **THEN** the function returns `python:3.13-slim`

### Requirement: The review floor follows the helper
The analysis environment SHALL build its `py<major><minor>` floor from the project file of the reviewed project, and `DEFAULT_ANALYSIS_PYTHON_FLOOR` SHALL not exist.

#### Scenario: A project on 3.13
- **WHEN** `uv run pytest tests/review/test_review_group_analysis.py` builds the environment of a project with `requires-python = ">=3.13"`
- **THEN** the language floor is `py313`

### Requirement: No source file copies a Python minor
The Python files under `src/` SHALL hold no `DEFAULT_PYTHON_VERSION`, `DEFAULT_ANALYSIS_PYTHON_FLOOR`, `"py314"`, `"3.14"`, `">=3.14"`, `(3, 14)` or `python:3.14-slim` literal.

#### Scenario: The literal scan
- **WHEN** `git grep -nE 'DEFAULT_PYTHON_VERSION|DEFAULT_ANALYSIS_PYTHON_FLOOR|"py314"|"3\.14"|">=3\.14"|\(3, 14\)|python:3\.14-slim' -- 'src/**/*.py'` runs
- **THEN** it prints nothing
