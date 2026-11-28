## ADDED Requirements

### Requirement: Python preset exists
The toolchain registry SHALL hold a `python` preset that names `ruff` for its static check and `pytest` for its test command.

#### Scenario: The Python preset resolves
- **WHEN** a test in `tests/roadmap/test_roadmap_toolchains.py` asks `PRESETS` for `python`
- **THEN** it gets a preset whose `name` is `python`, whose `static_check` names `ruff`, and whose `test_command` names `pytest` with the `{tests}` placeholder

### Requirement: Python test selection
The `python` preset SHALL set `test_selection` true.

#### Scenario: The Python preset selects tests
- **WHEN** a test in `tests/roadmap/test_roadmap_toolchains.py` reads `test_selection` of `PRESETS['python']`
- **THEN** it is true

### Requirement: Shell preset exists
The toolchain registry SHALL hold a `shell` preset that names `shellcheck` for its static check and has no test command.

#### Scenario: The shell preset resolves
- **WHEN** a test in `tests/roadmap/test_roadmap_toolchains.py` asks `PRESETS` for `shell`
- **THEN** it gets a preset whose `name` is `shell`, whose `static_check` names `shellcheck`, and whose `test_command` is `None`

### Requirement: Shell test selection
The `shell` preset SHALL set `test_selection` false.

#### Scenario: The shell preset selects no tests
- **WHEN** a test in `tests/roadmap/test_roadmap_toolchains.py` reads `test_selection` of `PRESETS['shell']`
- **THEN** it is false

### Requirement: Preset programs are runner tools
Each program that a preset names SHALL be in `RUNNER_TOOLS` and SHALL NOT be in `NOT_IN_RUNNER`.

#### Scenario: A preset names a program
- **WHEN** a test in `tests/roadmap/test_roadmap_toolchains.py` reads the program of each preset command, after a leading `uv run` when present
- **THEN** every program is in `RUNNER_TOOLS`, and no program is in `NOT_IN_RUNNER`
