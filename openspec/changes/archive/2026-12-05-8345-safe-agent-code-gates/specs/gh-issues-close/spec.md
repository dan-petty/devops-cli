## MODIFIED Requirements

### Requirement: The command refuses what it cannot close
`devops gh issue close` MUST refuse unknown reasons, `--comment-file`, `-r duplicate` without `--duplicate-of`, and `--duplicate-of` with any reason other than `duplicate` with exit code 2 before running `gh`, and MUST forward `gh`'s stderr and exit status unchanged when `gh` refuses a pull request or warns on an already-closed issue.

#### Scenario: A pull request
- **WHEN** `gh issue close 8` refuses pull request `#8` with non-zero status
- **THEN** `devops gh issue close 8` exits with `gh`'s non-zero status and prints `gh`'s error unchanged

#### Scenario: An issue that is already closed
- **WHEN** `gh issue close 7` warns on stderr with exit 0 for an already-closed issue
- **THEN** `devops gh issue close 7` runs `gh` once and forwards the warning and exit status unchanged

#### Scenario: An unknown reason
- **WHEN** the user passes `-r wontfix`, `--comment-file body.md`, `-r duplicate` without `--duplicate-of`, or `--duplicate-of 8` with `-r completed`
- **THEN** the command exits with status 2 without running `gh`

## ADDED Requirements

### Requirement: Agent duplicate close passes the limits
The close command SHALL accept `--reason duplicate --duplicate-of <m>` with `--confirm` for an agent when the duplicate close limits pass.

#### Scenario: Agent closes a valid duplicate
- **WHEN** An agent runs `devops gh issue close 42 --reason duplicate --duplicate-of 41 --confirm`, issue 42 has no open pull request and no open child, and issue 41 is another open or completed-closed issue of the same repository
- **THEN** the forwarded `gh` argv holds `issue close 42 --reason duplicate`, `--duplicate-of 41`, and a comment naming `#41`

### Requirement: Duplicate close requires a different issue of the same repository
The close command MUST refuse a duplicate close with exit code 1 when the target is the same issue, a pull request, closed as not planned or duplicate, or an issue of another repository.

#### Scenario: Duplicate target is the same issue
- **WHEN** An agent runs `devops gh issue close 42 --reason duplicate --duplicate-of 42 --confirm`
- **THEN** the command exits 1 with no `gh issue close` call

### Requirement: Duplicate close stops on open work
The close command MUST refuse a duplicate close with exit code 1 when the issue being closed has an open pull request, has an open child, was flagged by intake in the same run, or lacks a comment naming the duplicate target.

#### Scenario: The issue has an open child
- **WHEN** Issue 42 has an open child and an agent runs `devops gh issue close 42 --reason duplicate --duplicate-of 41 --confirm`
- **THEN** the command exits 1 with no `gh issue close` call

### Requirement: Duplicate close run limit
The close command MUST refuse a duplicate close with exit code 1 after 20 duplicate closes in one run.

#### Scenario: The run reaches 20 closes
- **WHEN** An agent run has closed 20 duplicates and tries the next duplicate close
- **THEN** the command exits 1 with no `gh issue close` call

### Requirement: Duplicate close option is declared
`devops gh issue close` SHALL declare `--duplicate-of` and `--confirm`, and accept `duplicate` as a value of `--reason`.

#### Scenario: Help shows the duplicate path
- **WHEN** A person runs `devops gh issue close --help`
- **THEN** the help names `--duplicate-of`, `--confirm`, and `duplicate`
