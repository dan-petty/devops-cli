## ADDED Requirements

### Requirement: The repair scope holds only a plan span that is a path
The repair scope of a fix turn SHALL hold a code span of the plan only when the span is a path. A span with a space SHALL be a command and no path. A span with no space SHALL be a path when it holds a slash, when its suffix is a known file suffix, or when the checkout root holds a file at that span. The outside-plan check of a fix step SHALL keep its own rule and SHALL NOT use this rule.

#### Scenario: An identifier span is no scope path
- **WHEN** `repair_scope` runs on a task group that names `in_runner` and `src/devops_cli/roadmap/step_files.py`, and the checkout root holds that source file
- **THEN** the scope holds `src/devops_cli/roadmap/step_files.py` and no identifier

#### Scenario: A command span is no scope path
- **WHEN** `repair_scope` runs on a task group that names `uv run pytest`, and the checkout root holds no such file
- **THEN** the scope holds no path

#### Scenario: A document span at the checkout root
- **WHEN** `repair_scope` runs on a task group that names `CONTEXT.md`, and the checkout root holds no such file
- **THEN** the scope holds `CONTEXT.md`

#### Scenario: A file with no suffix at the checkout root
- **WHEN** `repair_scope` runs on a task group that names `Makefile`, and the checkout root holds that file
- **THEN** the scope holds `Makefile`

#### Scenario: A dotted name is no scope path
- **WHEN** `repair_scope` runs on a task group that names `os.path`, and the checkout root holds no file named `os.path`
- **THEN** the scope holds no path

#### Scenario: A log that names only an identifier is out of scope
- **WHEN** the scope holds `src/devops_cli/roadmap/step_files.py`, and the log names only the identifier `in_runner`
- **THEN** `RepairScope.names` returns `False`

#### Scenario: A log that names a path of the scope is in scope
- **WHEN** the log names a path of the scope inside a longer path
- **THEN** `RepairScope.names` returns `True`

#### Scenario: The outside-plan check keeps the plan code spans
- **WHEN** a fix step checks a changed identifier that a plan group names in a code span
- **THEN** the check allows the identifier, because the plan names it
