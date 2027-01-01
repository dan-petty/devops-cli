## ADDED Requirements

### Requirement: The ast-grep rule tests run in the manual stage
The hook `ast-grep-test` of `.pre-commit-config.yaml` SHALL declare `stages: [pre-commit, manual]`, so that the stage `manual` of `make lint` and the `Static Analysis` check of CI run `ast-grep test --skip-snapshot-tests`.

#### Scenario: The stage manual runs the rule tests
- **WHEN** `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` runs
- **THEN** pre-commit runs the hook `ast-grep-test` and exits 0, and the rule tests report no failure

#### Scenario: A rule with a wrong pattern fails the hook
- **WHEN** a rule of `.ast-grep/rules/` holds a pattern that its case in `.ast-grep/rule-tests/` does not match, and `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` runs
- **THEN** the hook `ast-grep-test` fails and pre-commit exits 1
