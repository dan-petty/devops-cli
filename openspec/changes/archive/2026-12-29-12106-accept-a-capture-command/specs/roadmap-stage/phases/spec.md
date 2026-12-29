# Spec Delta

## ADDED Requirements

### Requirement: A quoted text in a capture command is no test path
`publish` SHALL refuse a capture command that reads a test of the repository only when a word of the command is a path under `tests/`. A quoted text that holds a space SHALL be no path. A file that a redirect or `tee` writes SHALL not count.

#### Scenario: A test path inside a quoted text
- **WHEN** the line `Sample source:` holds a command of the parsed tool with the argument `'cd /work && pytest -q tests/x.py'`
- **THEN** `publish` pushes the branch of the plan

#### Scenario: A path under tests as an argument
- **WHEN** the command has the option `--file ./tests/fixtures/kilo.jsonl`
- **THEN** `publish` records `plan_defect`
