## MODIFIED Requirements

### Requirement: Failed repository isolation
A failed repository SHALL log one ERROR record naming the repository, the head and the error, with a traceback except for `ConfigurationError`, and the pass MUST continue with the next repository and exit 1 with a message that names every failed repository and the reason of each failure. The pass MUST run the work of each repository inside `repo_scope` of that repository, so that a GitHub App with several owners selects the installation of the owner of that repository.

#### Scenario: One repository fails
- **WHEN** The first of two configured repositories fails with the reason "network down" and the second is valid
- **THEN** One ERROR names the first repository with a traceback, the second repository is indexed, and the command exits 1 with a message that holds "owner/bad: network down"

#### Scenario: Each repository is in scope
- **WHEN** The pass runs for the repositories `owner/one` and `other/two`
- **THEN** each GitHub and git call of a repository runs while that repository is the current repository
