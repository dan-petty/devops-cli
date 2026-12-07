## MODIFIED Requirements

### Requirement: Drift exit codes
The command SHALL exit `0` with no drift or with drift unless `--detailed-exitcode` is passed, SHALL exit `2` with drift when `--detailed-exitcode` is passed, and SHALL exit `1` when a plan or clone fails.

#### Scenario: One host drifts
- **WHEN** a test runs `devops infra drift` on recorded plan events where one host has a changed task
- **THEN** the command exits `0` without `--detailed-exitcode`, exits `2` with `--detailed-exitcode`, and prints the host name and changed task

## ADDED Requirements

### Requirement: Shallow clone on missing checkout in drift --all
When an eligible `infra.repos` entry has no checkout directory, `devops infra drift --all` SHALL shallow-clone `https://github.com/<owner>/<name>.git` with `git clone --depth 1` inside `repo_scope(repo)`, and on clone failure SHALL print the repo and git error, check remaining repos, and exit `1`.

#### Scenario: Missing checkout is shallow-cloned before plan
- **WHEN** `devops infra drift --all` runs with one `plan` repo whose checkout folder is absent
- **THEN** `git clone --depth 1` runs once into its checkout path and the drift plan executes

#### Scenario: Failed clone continues to next repository
- **WHEN** `devops infra drift --all` runs with two eligible repos and the first clone fails
- **THEN** the second repo drift still runs, output includes the first repo and error, and the command exits `1`
