## ADDED Requirements

### Requirement: The profile names the package systems of the repository
The project profile SHALL hold the package system of each manifest at the root of the repository: PYPI for `pyproject.toml`, CARGO for `Cargo.toml`, NPM for `package.json` and GO for `go.mod`. A repository with none of these manifests SHALL hold no package system.

#### Scenario: A Rust repository
- **WHEN** `resolve_profile` resolves a repository that holds a `Cargo.toml`
- **THEN** its package systems hold CARGO and no PYPI

#### Scenario: A repository with no manifest
- **WHEN** `resolve_profile` resolves a repository with none of the four manifests
- **THEN** its package systems are empty
