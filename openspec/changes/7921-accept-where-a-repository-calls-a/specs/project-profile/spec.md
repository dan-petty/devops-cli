## ADDED Requirements

### Requirement: The profile holds the pull request rules of the repository
`ProjectProfile` SHALL hold a `pull_request` table with the fact `refuse_breaking`, a boolean that is false by default and that `.devops/project.toml` sets. A resolved profile SHALL record the source of the fact when a layer gives it, under the key `pull_request.refuse_breaking`.

#### Scenario: A repository with no project file
- **WHEN** `resolve_profile` resolves a repository with no project file
- **THEN** `profile.pull_request.refuse_breaking` is false, and `sources` holds no `pull_request.refuse_breaking`

#### Scenario: A project file asks for the refusal
- **WHEN** a project file of a repository sets `[pull_request] refuse_breaking = true`, and `resolve_profile` resolves that repository
- **THEN** `profile.pull_request.refuse_breaking` is true, and its source is that project file

#### Scenario: A key under pull_request that the profile does not hold
- **WHEN** a project file of a repository sets `[pull_request] refuse_breaking_everywhere = true`
- **THEN** `resolve_profile` raises `ConfigurationError` that names that project file
