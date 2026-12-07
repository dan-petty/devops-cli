# Spec Delta

## MODIFIED Requirements

### Requirement: Every pin of the repository has a Renovate manager
No rule SHALL turn off a manager. Each pinned file SHALL match a file pattern of its manager. Custom managers SHALL read the pins that no built-in manager reads: the Python minor. No custom manager SHALL write a tool version into a file under `src/`. Pins of one tool in several files SHALL share one group of every update type.

#### Scenario: The managers are read against the tracked files
- **WHEN** a person reads the detected dependencies of the Dependency Dashboard of devops-cli
- **THEN** it lists each pinned file under its manager
- **AND** the coupled groups `uv`, `node`, `python runtime`, `ruff`, `actionlint`, `openspec` and `devtools` set no update type
- **AND** the group `devtools` holds the devtools image of both Dockerfiles

#### Scenario: A uv or Node update changes no runtime code
- **WHEN** Renovate opens a pull request in the group `uv` or `node`
- **THEN** its diff holds no file under `src/devops_cli/`, and no `Fail-to-Pass Check` runs on it
