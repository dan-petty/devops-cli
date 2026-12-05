## ADDED Requirements

### Requirement: Branch infers missing issue in pr describe
`devops pr describe` SHALL infer `<issue>` from the active git branch via `issue_of_branch` when `<issue>` is omitted and the branch matches `<type>/<issue>-<slug>`, printing `Issue: #<issue> (from the branch name)` to stderr. An explicit `<issue>` argument SHALL take precedence with no branch-name stderr line, and any other branch SHALL exit 2 with `Missing argument`.

#### Scenario: Branch infers issue and explicit issue overrides
- **WHEN** `devops pr describe --summary "x" --dry-run` runs on `fix/123-some-slug` without `<issue>` and again with explicit `456`
- **THEN** the omitted run uses issue `123` with `Issue: #123 (from the branch name)` on stderr, the explicit run uses issue `456` without that stderr line, and branch `wip-123` with omitted `<issue>` exits 2 containing `Missing argument`

### Requirement: pr describe supports JSON and plain formats with documented layout
`devops pr describe` SHALL expose `--format` (`DescribeFormat`: `plain` default, `json`), writing `{"title": ..., "body": ...}` under `--format json`, keeping plain output unchanged (`<title>\n\n<body>`), and documenting `"Line 1 is the title. Line 2 is empty. The body starts on line 3."` in `HELP.pr.describe`.

#### Scenario: JSON format and help layout validate
- **WHEN** `devops pr describe 1 --summary "x" --format json` and `devops pr describe --help` run
- **THEN** `--format json` emits JSON with exact keys `title` and `body`, plain output keeps zero field labels, and `--help` contains `"Line 1 is the title. Line 2 is empty. The body starts on line 3."`

### Requirement: pr describe rejects pull request numbers
`describe_pull` SHALL raise `ValidationError` naming the issue form when `store.item(issue)` is `None` and `store.pull_title(issue)` reports a pull request number, causing `devops pr describe` to exit 1 cleanly.

#### Scenario: Pull request number exits 1 with issue hint
- **WHEN** `devops pr describe` receives a pull request number
- **THEN** the command exits 1 and writes an error message to stderr naming pull request vs issue number form
