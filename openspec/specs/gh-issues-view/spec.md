# gh-issues-view Specification

## Purpose
How `devops gh issue view` reads one issue of a repository through the GitHub session and prints all of it as plain text, and how it refuses a number that names no issue or names a pull request.

## Requirements

### Requirement: The command prints the whole issue
`devops gh issue view <number>` SHALL read the issue `<number>` of the repository with one request to `GET /repos/{repo}/issues/{number}`. It SHALL print the number, title, state, web URL, milestone, labels, assignees, created date and updated date, an empty line, and the full body. It SHALL NOT cut the title or the body. `--repo` and `-R` SHALL name the repository, and the default SHALL be the origin of the checkout.

#### Scenario: An issue that exists
- **WHEN** the user runs `view 9999 -R octo/repo` and the issue has a title of more than 50 characters, a milestone, two labels, one assignee and a body of several lines
- **THEN** the command exits 0
- **AND** the output holds the whole title, the state, the milestone, both labels, the assignee, the web URL (not the API address) and every line of the body

#### Scenario: Fields that are empty
- **WHEN** the issue has no milestone, no label, no assignee and no body
- **THEN** the command exits 0 and the output shows a dash for each empty field

#### Scenario: Markup in the text
- **WHEN** the title is `fix [bold]x[/bold]`
- **THEN** the output holds `fix [bold]x[/bold]` as written

### Requirement: An issue that does not exist is an error
The command SHALL exit with status 1 and print an error that names the number and the repository when GitHub answers 404. It SHALL NOT print an empty issue.

#### Scenario: Missing issue
- **WHEN** the user runs `view 9999 -R octo/repo` and GitHub answers 404
- **THEN** the command exits 1 and the error holds `octo/repo` and `9999`

#### Scenario: GitHub gives no readable answer
- **WHEN** GitHub answers with a 5xx that outlasts the retries
- **THEN** the command exits 1 and prints the error, and no issue

### Requirement: View delegates to gh
`devops gh issue view` SHALL pass its `number`, `--comments`/`-c`, `--json`, `--jq`/`-q`, `--template`/`-t`, and `--repo`/`-R` arguments to `gh issue view` and SHALL print `gh`'s stdout, stderr, and exit code unchanged.

#### Scenario: View with comments
- **WHEN** a stub `gh` records its argv, prints `alice: looks good`, and exits 0 for `devops gh issue view 42 --comments`
- **THEN** the command prints `alice: looks good`, exits 0, and the recorded argv holds `gh issue view 42 --comments`

#### Scenario: JSON, jq, and template go to gh
- **WHEN** a stub `gh` records its argv and prints `x` for `devops gh issue view 42 --json title --jq .title`
- **THEN** the command prints `x`, exits 0, and the recorded argv holds `--json title --jq .title` with no local JSON parsing or filter

#### Scenario: Unknown JSON field
- **WHEN** `gh issue view` exits non-zero with `Unknown JSON field: "nosuchfield"` and the valid field list
- **THEN** the command exits with `gh`'s exit code and prints `gh`'s error text unchanged

### Requirement: List search and status pass-through
`devops gh issue list` SHALL pass `--search`/`-S`, `--state`, `--milestone`, `--label`, `--json`, `--jq`/`-q`, `--template`/`-t`, `-L`/`--limit`, and `--repo`/`-R` to `gh issue list`, and `devops gh issue status` SHALL run `gh issue status` forwarding `--json`, `--jq`/`-q`, `--template`/`-t`, and `--repo`/`-R`; both SHALL print `gh`'s stdout, stderr, and exit code unchanged.

#### Scenario: List search with JSON
- **WHEN** a stub `gh` prints `[{"number":7}]` for `devops gh issue list --search 'label:type/bug' --json number`
- **THEN** the command prints the array, exits 0, and the recorded argv holds `--search label:type/bug`

#### Scenario: Status pass-through
- **WHEN** a stub `gh` prints the viewer's issue list for `devops gh issue status`
- **THEN** the command prints that text, exits 0, and the recorded argv holds `gh issue status`

### Requirement: Create body file
`devops gh issue create` SHALL pass `--body-file`/`-F` and its other arguments to `gh issue create` and SHALL print `gh`'s stdout, stderr, and exit code unchanged.

#### Scenario: Create with body file
- **WHEN** a stub `gh` records argv and prints a URL for `devops gh issue create --title T --body-file f.md`
- **THEN** the command prints the URL, exits 0, and the recorded argv holds `--body-file` followed by `f.md`

### Requirement: Triage keeps the counts and MCP triage surface
`devops gh issue triage` SHALL print the open-issue counts by priority, type, and milestone alongside the taxonomy audit, the MCP resource `resource://gh/issue/triage` SHALL run `devops gh issue triage`, and the roadmap tool registry SHALL name `gh_issue_triage` in place of `gh_issue_status`.

#### Scenario: Job roles and resource use triage
- **WHEN** a test inspects `tool_names` for each job role and reads `resource://gh/issue/triage`
- **THEN** each role holds `gh_issue_triage` and no `gh_issue_status`, and the resource returns the counts

### Requirement: MCP tools read only and dry-run prints argv
The MCP tools `gh_issue_view` and `gh_issue_list` SHALL publish read flags only, SHALL refuse `--web`/`-w`, and `gh_issue_list` SHALL refuse `-L`/`--limit` above 100 without starting `gh`; `--dry-run` on `view`, `list`, `status`, and `create` SHALL print the planned `gh` argv without invoking REST helpers or subprocesses.

#### Scenario: Web flag and oversized limit refused in MCP
- **WHEN** a caller passes `web` to `gh_issue_view` or `limit=200` to `gh_issue_list`
- **THEN** MCP refuses the call, names the allowed parameters, and runs zero processes

### Requirement: Triage reads one roadmap store
`devops gh issue triage` SHALL read the taxonomy audit and the open-issue counts from one roadmap store, because each store lists every issue of the repository.

#### Scenario: One store open
- **WHEN** `uv run pytest -q tests/commands/test_gh_cmd.py -k store_once` runs `devops gh issue triage` over the in-memory store
- **THEN** the command exits 0 and opens the store one time.

#### Scenario: Two calls next to each other
- **WHEN** an agent calls `gh_issue_view` on `/planning/mcp` of the released server, alone and then next to a `k8s_status` call
- **THEN** the call next to `k8s_status` takes less than 1.5 times the call alone.
