## MODIFIED Requirements

### Requirement: Every pin of the repository has a Renovate manager
No rule SHALL turn off a manager. Each pinned file SHALL match a file pattern of its manager. `.github/renovate.json` SHALL define no custom manager: the built-in managers read `.python-version` and the `python` images. No manager SHALL write a version into a Python file under `src/`. Pins of one tool in several files SHALL share one group of every update type.

#### Scenario: The managers are read against the tracked files
- **WHEN** a person reads the detected dependencies of the Dependency Dashboard of devops-cli
- **THEN** it lists each pinned file under its manager
- **AND** the coupled groups `uv`, `node`, `python runtime`, `ruff`, `actionlint`, `openspec` and `devtools` set no update type
- **AND** the group `devtools` holds the devtools image of both Dockerfiles

#### Scenario: The configuration is valid with no custom manager
- **WHEN** `npx --yes --package renovate renovate-config-validator --strict .github/renovate.json` and `jq -e '.customManagers == null' .github/renovate.json` run
- **THEN** both exit 0

#### Scenario: A uv or Node update changes no runtime code
- **WHEN** Renovate opens a pull request in the group `uv` or `node`
- **THEN** its diff holds no file under `src/devops_cli/`, and no `Fail-to-Pass Check` runs on it
