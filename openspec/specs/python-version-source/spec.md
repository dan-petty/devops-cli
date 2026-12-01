# python-version-source Specification

## Purpose

Where devops-cli takes a Python version, so that an update of Python changes `.python-version` and the base images, and no source file.

## Requirements

### Requirement: Single Python minor helper
`get_project_python_version` SHALL return the `major.minor` of the lowest `>=` or `~=` bound of the `requires-python` of the project that it reads.

#### Scenario: Reviewed project floor
- **WHEN** a test writes `requires-python = ">=3.13.2"` to a temporary `pyproject.toml` and calls the helper on it
- **THEN** the helper returns `3.13`

### Requirement: Installed package fallback
The helper SHALL use the `Requires-Python` of the installed devops-cli distribution when the project that it reads gives no lower bound.

#### Scenario: Package metadata fallback
- **WHEN** the project file is invalid and `importlib.metadata.metadata` returns `Requires-Python: >=3.13`
- **THEN** the helper returns `3.13`

### Requirement: Running interpreter fallback
The helper MUST read `sys.version_info` at call time and use it when the project and the distribution give no lower bound.

#### Scenario: Interpreter fallback
- **WHEN** both sources give no lower bound and `sys.version_info` has major 3 and minor 13
- **THEN** the helper returns `3.13`

### Requirement: One container image default
`default_python_image` SHALL return `python:<major>.<minor>-slim` of the running interpreter, and each command and function that starts a Python container with no named image SHALL use that image.

#### Scenario: Image default from the interpreter
- **WHEN** `sys.version_info` has major 3 and minor 13 and `default_python_image` runs
- **THEN** the function returns `python:3.13-slim`

#### Scenario: A sandbox deploy with no image
- **WHEN** `devops sandbox deploy --dry-run` runs with no `--image`
- **THEN** the plan names `DEFAULT_PYTHON_IMAGE` in the image lookup

### Requirement: No Python version in the image options
The `--image` options of `devops docker sandbox`, `devops sandbox deploy`, `devops test sandbox` and `devops ai gateway tune` MUST have no default value.

#### Scenario: The tool listing names no version
- **WHEN** `tests/ai/mcp/test_mcp_tool_listing.py` compares the MCP tool listing with its snapshot
- **THEN** the `image` parameter of each sandbox tool has the default `null`

### Requirement: Review floor from the helper
`default_environment_facts` SHALL build its `py<major><minor>` language floor from `get_project_python_version` of the `pyproject.toml` that it gets.

#### Scenario: Review floor for a project on 3.13
- **WHEN** a test gives `default_environment_facts` a project with `requires-python = ">=3.13"`
- **THEN** the language floor is `py313`

### Requirement: Typecheck option removed
The type check command MUST NOT pass `--python-version` to mypy.

#### Scenario: Typecheck command
- **WHEN** a test reads the command of the row `typecheck`
- **THEN** it is `uv run mypy --strict src`

### Requirement: The images take the Python of the version file
The `runner` and `uv-seed` stages of the `Dockerfile` SHALL take the Python minor of `.python-version`.

#### Scenario: The seed records the version of the file
- **WHEN** CI builds the target `uv-seed-smoke` of `smoke.Dockerfile`
- **THEN** the `python` of `seed.json` equals the minor of `.python-version`

### Requirement: The version file names the minor only
`.python-version` SHALL hold a `major.minor` version with no patch, so that a new patch of Python needs no edit and no newer uv.

#### Scenario: The file holds no patch
- **WHEN** a person reads `.python-version`
- **THEN** it holds `3.14` and not `3.14.10`
