# gh-issues-close Specification

## Purpose
How `devops gh issue close` closes one issue of a repository with a reason, `completed` or `not planned`, posts an optional evidence comment before the close, refuses what it cannot close, and lists its requests in a dry run without sending any.

## Requirements

### Requirement: The command closes an issue with its reason
`devops gh issue close <number> [-r <reason>] [-c <text>]` SHALL delegate directly to `gh issue close` with `-r completed` (default) or `-r 'not planned'`, `-c <text>` when provided, and `-R/--repo` when specified, forwarding `gh`'s exit code, stdout, and stderr unchanged without sending a prior REST read.

#### Scenario: Close as not planned
- **WHEN** the user runs `devops gh issue close 7 -r 'not planned' -c 'Superseded by #8.' -R example/repo`
- **THEN** `gh issue close 7 -r 'not planned' -c 'Superseded by #8.' --repo example/repo` runs once with zero REST requests and exits with `gh`'s exit code

#### Scenario: Close as completed
- **WHEN** the user runs `devops gh issue close 7 -r completed -R example/repo`
- **THEN** `gh issue close 7 -r completed --repo example/repo` runs once with zero REST requests and exits with `gh`'s exit code

#### Scenario: Close with no reason
- **WHEN** the user runs `devops gh issue close 7`
- **THEN** `gh issue close 7 -r completed` runs once with zero REST requests

### Requirement: The comment comes before the close
When `-c/--comment <text>` is supplied, `devops gh issue close` SHALL forward `-c <text>` in the single `gh issue close` call so `gh` posts the comment once before closing; `--comment-file` SHALL NOT be accepted. If `gh` fails or returns a rate-limit refusal after posting the comment, `devops` SHALL exit with `gh`'s exit code and stderr without running `gh` again.

#### Scenario: The comment, then the close
- **WHEN** the user runs `devops gh issue close 7 -r 'not planned' -c 'Evidence.' -R example/repo`
- **THEN** `gh issue close 7 -r 'not planned' -c 'Evidence.' --repo example/repo` runs once with zero REST requests

#### Scenario: The close fails after the comment
- **WHEN** `gh issue close` returns a rate-limit refusal or non-zero exit after posting `-c <text>`
- **THEN** `devops gh issue close` invokes `gh` once, outputs `gh`'s stderr unchanged, and exits with `gh`'s exit code

#### Scenario: Comment file option rejected
- **WHEN** the user passes `--comment-file body.md` to `devops gh issue close 7`
- **THEN** the CLI exits with status 2 and invokes zero `gh` processes

### Requirement: The command refuses what it cannot close
`devops gh issue close` MUST refuse `-r duplicate`, `-rduplicate`, `--reason=duplicate`, and `--duplicate-of` with exit code 2 before running `gh`, and MUST forward `gh`'s stderr and exit status unchanged when `gh` refuses a pull request or warns on an already-closed issue.

#### Scenario: A pull request
- **WHEN** `gh issue close 8` refuses pull request `#8` with non-zero status
- **THEN** `devops gh issue close 8` exits with `gh`'s non-zero status and prints `gh`'s error unchanged

#### Scenario: An issue that is already closed
- **WHEN** `gh issue close 7` warns on stderr with exit 0 for an already-closed issue
- **THEN** `devops gh issue close 7` runs `gh` once and forwards the warning and exit status unchanged

#### Scenario: An unknown reason
- **WHEN** the user passes `-r wontfix`, `-r duplicate`, `-rduplicate`, `--reason=duplicate`, or `--duplicate-of 8`
- **THEN** the command exits with status 2 without running `gh`

### Requirement: A dry run sends no request
`devops gh issue close --dry-run` SHALL run zero `gh` processes and zero REST calls, and SHALL print the planned `gh issue close` argv.

#### Scenario: Dry run with a comment
- **WHEN** the user runs `devops gh issue close 7 -r 'not planned' -c 'Superseded by #2399.' --dry-run`
- **THEN** the command exits 0, sends zero requests, and prints `gh issue close 7 -r 'not planned' -c 'Superseded by #2399.'`

### Requirement: Reopen delegates to gh issue reopen
`devops gh issue reopen <number> [-c <text>] [-R <repo>] [--dry-run]` SHALL delegate to `gh issue reopen` once with zero prior REST requests and forward `gh`'s stdout, stderr, and exit code unchanged.

#### Scenario: Reopen with comment
- **WHEN** the user runs `devops gh issue reopen 7 -c 'Reopening.'`
- **THEN** `gh issue reopen 7 -c Reopening.` runs once cleanly

### Requirement: Edit delegates to gh issue edit
`devops gh issue edit <number>` SHALL pass `--title`, `--body`, `-F/--body-file`, `--milestone`, `--remove-milestone`, `--add-label`, `--remove-label`, `--add-assignee`, `--remove-assignee`, and `-R/--repo` directly to `gh issue edit` once with zero REST lookups, and MUST reject `-s/--state` and `--clear-milestone` with exit code 2.

#### Scenario: Edit passes gh flags and rejects removed flags
- **WHEN** the user runs `devops gh issue edit 7 --remove-milestone --add-label x --add-assignee octocat --remove-assignee hubot -F body.md --dry-run`
- **THEN** it prints the planned `gh issue edit` argv with zero requests, while `--state open` or `--clear-milestone` exit 2

### Requirement: Create forwards assignee and project flags
`devops gh issue create` SHALL accept repeatable `-a/--assignee` and `-p/--project` alongside existing `gh issue create` options and forward them cleanly.

#### Scenario: Create with assignee and project
- **WHEN** the user runs `devops gh issue create -t 'A title' -F body.md -a octocat -l type/bug -m v1 -p Roadmap --dry-run`
- **THEN** the printed argv includes `--assignee octocat` and `--project Roadmap` with zero requests

### Requirement: Store already-closed message names reopen
`already_closed` in `src/devops_cli/roadmap/stores/store.py` SHALL instruct callers to run `devops gh issue reopen {number}` instead of `--state open`.

#### Scenario: Already-closed store error
- **WHEN** `already_closed(7, {})` formats its error message
- **THEN** the message contains `devops gh issue reopen 7` and omits `--state open`

### Requirement: MCP write schemas omit file and interactive flags
The non-read-only MCP tools `gh_issue_create`, `gh_issue_edit`, and `gh_issue_close` SHALL remain non-read-only and SHALL omit `body_file`, `project`, `recover`, `editor`, and `web` from their published schemas; `PATH_CONFINEMENTS` MUST NOT hold `gh_issue_close` or `gh_issue_create`.

#### Scenario: MCP create refuses body_file
- **WHEN** a caller invokes MCP `gh_issue_create` with `body_file='body.md'`
- **THEN** MCP refuses the call without invoking `gh` and none of the omitted parameters appear in `gh_issue_create`, `gh_issue_edit`, or `gh_issue_close` schemas

### Requirement: GraphQL porcelain table covers issue write commands
`CONST_GH_GRAPHQL_PORCELAIN_COMMANDS` SHALL include `("issue", "edit")`, `("issue", "close")`, and `("issue", "reopen")` alongside `("issue", "create")`.

#### Scenario: Issue writes classified as GraphQL porcelain
- **WHEN** a test inspects `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS`
- **THEN** `("issue", "edit")`, `("issue", "close")`, and `("issue", "reopen")` are members
