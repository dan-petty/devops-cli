# Spec Delta

## REMOVED Requirements

### Requirement: git-workspace-no-external-request
**Reason**: It demanded the absence of the `--dry-run` option on three commands. Click refuses each unknown option, so that check finds no fault of the product.
**Migration**: The requirement "git-workspace-dry-run" keeps the behavior.

## MODIFIED Requirements

### Requirement: scan-no-external-request
Seven local scan commands SHALL carry the `no-external-request` dry-run class: `scan aibom`, `scan complexity`, `scan injection`, `scan sarif`, `scan sbom`, `scan secrets`, and `scan workflows`.
Under `devops --dry-run`, each command SHALL execute locally without external network requests.

#### Scenario: Dry run on scan complexity
- **WHEN** user executes `devops --dry-run scan complexity`
- **THEN** the command renders local complexity analysis without echo-only preview

#### Scenario: Dry run on scan workflows
- **WHEN** user executes `devops --dry-run scan workflows`
- **THEN** the command executes local workflow audit without external requests

## ADDED Requirements

### Requirement: git-workspace-dry-run
The five commands `branches clean`, `branches jira`, `branches list`, `repos list` and `repos worktrees status` SHALL carry the `no-external-request` dry-run class. `branches list`, `repos list` and `repos worktrees status` SHALL run normally under `devops --dry-run`. `branches clean` and `branches jira` SHALL preview under `--dry-run` and change nothing.

#### Scenario: Dry run on branches list
- **WHEN** user executes `devops --dry-run branches list --base-dir <dir>`
- **THEN** the command lists the branches of each repository and starts only git commands that read

#### Scenario: Dry run on repos list
- **WHEN** user executes `devops --dry-run repos list`
- **THEN** the command lists the cloned repositories and prints no JSON preview

#### Scenario: Dry run on repos worktrees status
- **WHEN** user executes `devops --dry-run repos worktrees status`
- **THEN** the command lists the worktrees and starts only git commands that read

#### Scenario: Dry run on branches clean
- **WHEN** user executes `devops --dry-run branches clean --base-dir <dir>` for a repository with a merged branch
- **THEN** the output says that it would delete the branch and no branch is deleted

#### Scenario: Dry run on branches jira with a bad ticket
- **WHEN** user executes `devops branches jira bad --dry-run`
- **THEN** the command exits with status 1, as a run does

#### Scenario: Dry run on branches jira
- **WHEN** user executes `devops --dry-run branches jira PROJ-1 --repo <repo>`
- **THEN** the output says that it would create the branch `feature/PROJ-1` and no `git checkout` runs
