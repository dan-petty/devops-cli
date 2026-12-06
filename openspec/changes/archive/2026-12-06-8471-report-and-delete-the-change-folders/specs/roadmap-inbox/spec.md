## ADDED Requirements

### Requirement: The inbox lists each active change folder whose issue is not an open item
`read_inbox` SHALL return one line of the class `stale_change` for each folder directly under `openspec/changes/` of the default branch whose name is `<issue>-<slug>` and whose issue is not an open item. The line SHALL name the folder and the issue, SHALL show `-` as its age, and SHALL come after the class `queue` and before the class `digest`. A repository with no `openspec/changes/` SHALL give no line.

#### Scenario: A folder of a closed issue and a folder of an open item
- **WHEN** A fake store holds the active change folder of an issue that is not an open item and the active change folder of an open item
- **THEN** The inbox holds one line of the class `stale_change`, and its subject names the folder of the closed issue and its number

#### Scenario: A folder of an open item
- **WHEN** The active change folder belongs to an open item of the repository
- **THEN** The inbox holds no line of the class `stale_change`

#### Scenario: A repository that does not use OpenSpec
- **WHEN** The repository of the inbox holds no `openspec/changes/`
- **THEN** The inbox holds no line of the class `stale_change`, and the lines of the other classes are the same as without this read

#### Scenario: The order of the class
- **WHEN** The inbox holds a line of the class `queue`, a line of the class `stale_change` and a line of the class `digest`
- **THEN** The `stale_change` line comes after the line of the class `queue` and before the line of the class `digest`

### Requirement: The stale-change line names the read of the issue and both clearing steps
The `stale_change` line SHALL name the read of its issue with `devops gh issue view` and the repository. It SHALL name `devops openspec archive` with the folder for an issue that closed as completed, and the delete of the folder in a pull request for every other issue that is not open.

#### Scenario: A folder of an issue closed as completed
- **WHEN** The inbox builds a `stale_change` line for the folder of an issue that closed as completed
- **THEN** The line names `devops gh issue view`, `devops openspec archive` with the folder, and the delete of the folder in a pull request

#### Scenario: A folder of an issue closed as not planned
- **WHEN** The inbox builds a `stale_change` line for the folder of an issue that closed as not planned
- **THEN** The line names `devops gh issue view`, `devops openspec archive` with the folder, and the delete of the folder in a pull request

#### Scenario: A line of the class has the follow command
- **WHEN** The inbox holds a `stale_change` line for the folder `openspec/changes/7-work`
- **THEN** The line shows `#7` and the follow command of the issue

### Requirement: The stale-change read sends one request for each repository
The stale-change read SHALL send at most one GitHub request for each repository in addition to the reads that the inbox sends now, and MUST call no model. It SHALL read the entries of `openspec/changes/` of the default branch, and SHALL send no request for each folder.

#### Scenario: One run with the read and one run without it
- **WHEN** A test reads the inbox of one fake repository with the stale-change read, and then reads it again with the stale-change read skipped
- **THEN** The first run sends at most one request more than the second, and the model fake records no call

#### Scenario: A dry run
- **WHEN** `devops roadmap inbox --dry-run` runs for one repository
- **THEN** The reads that it lists hold one read of the entries of `openspec/changes/`, and it lists no write
