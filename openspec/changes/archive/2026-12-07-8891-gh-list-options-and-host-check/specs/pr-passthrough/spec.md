## MODIFIED Requirements

### Requirement: PR list forwards JSON, jq, search, head, and base options
`devops pr list` and `devops gh pr list` SHALL declare `-L/--limit` (no `-n`), `-A/--author`, `-a/--assignee`, repeatable `-l/--label`, `-d/--draft`, `--app`, `-S/--search`, `-H/--head`, `-B/--base`, `--json`, `-q/--jq`, `-t/--template`, and `-R/--repo`. Without `--json`, `--jq`, or `--template`, it renders the PR table; with any set, it prints raw `gh` output or exits with `gh`'s error. `-n` exits 2 with a `-L` hint.

#### Scenario: PR list forwards head and JSON raw output
- **WHEN** a test invokes `devops pr list --head feature --json number` with a `gh` stub returning a JSON array
- **THEN** the stub receives `--head feature` and `--json number`, and stdout prints the raw JSON array without table formatting

#### Scenario: PR list forwards search and base in table mode
- **WHEN** a test invokes `devops pr list --search is:draft --base main` with a `gh` stub returning PR JSON
- **THEN** the stub receives `--search is:draft` and `--base main` alongside default JSON fields and renders the formatted PR table

#### Scenario: PR list forwards gh filter options under dry-run
- **WHEN** a test invokes `devops gh pr list -L 5 -A octocat -l bug --draft --dry-run`
- **THEN** it exits 0, plans `gh pr list` carrying each flag and value, and starts zero subprocesses

#### Scenario: PR list refuses -n with -L hint
- **WHEN** a test invokes `devops gh pr list -n 5`
- **THEN** it exits 2 and prints a hint naming `-L`

#### Scenario: Raw output failure prints gh error and no table
- **WHEN** a test invokes `devops pr list --json number` and `gh` exits 1 with a rate-limit error
- **THEN** the command prints `gh`'s error, exits 1, and invokes no table fallback

### Requirement: Dry run prints planned gh arguments
`devops pr view`, `devops pr list`, `devops pr status`, `devops pr diff`, and `devops pr checks` under `--dry-run` SHALL include all forwarded options in the planned `gh` argv and execute zero subprocesses.

#### Scenario: Dry run prints planned argv for new flags and status
- **WHEN** tests run `devops pr view 12 --json title --dry-run`, `devops pr list --head feat --search is:draft --dry-run`, `devops pr status --json number --dry-run`, `devops pr diff 1 --name-only --dry-run`, and `devops pr checks 1 --json name,state -q '.[].state' --required --dry-run`
- **THEN** each output prints the planned `gh` argv holding those flags and executes zero external processes

## ADDED Requirements

### Requirement: PR diff forwards gh diff options and refuses escape sequences
`devops pr diff` and `devops gh pr diff` SHALL declare `--name-only`, `--patch`, repeatable `-e/--exclude`, `--color`, and `-R/--repo` and SHALL forward them to `gh pr diff`. `--allow-escape-sequences` SHALL exit 2 with a refusal hint.

#### Scenario: PR diff forwards --name-only under dry-run
- **WHEN** a test invokes `devops gh pr diff 1 --name-only --dry-run`
- **THEN** it exits 0 and prints a `gh pr diff 1 --name-only` plan

#### Scenario: PR diff refuses --allow-escape-sequences
- **WHEN** a test invokes `devops gh pr diff 1 --allow-escape-sequences`
- **THEN** it exits 2 and sends no request

### Requirement: PR checks forwards query options and redirects live watch flags
`devops pr checks` and `devops gh pr checks` SHALL declare `--json`, `-q/--jq`, `-t/--template`, `--required`, and `-R/--repo`. When `--json`, `-q/--jq`, or `-t/--template` is set, the command SHALL forward them to `gh pr checks` and print raw output; otherwise it SHALL render the check verdict table. `--watch`, `--fail-fast`, and `-i/--interval` SHALL exit 2 and print a hint naming `devops pr monitor <number>`.

#### Scenario: PR checks forwards --json, -q, and --required under dry-run
- **WHEN** a test invokes `devops gh pr checks 1 --json name,state -q '.[].state' --required --dry-run`
- **THEN** it exits 0 and prints a `gh pr checks` plan with those flags

#### Scenario: PR checks refuses --watch with devops pr monitor hint
- **WHEN** a test invokes `devops gh pr checks 1 --watch`
- **THEN** it exits 2 and its message names `devops pr monitor 1`

### Requirement: PR create accepts the draft flag
`devops pr create` SHALL accept `-d/--draft` while keeping its behavior of always opening a draft pull request.

#### Scenario: PR create accepts --draft under dry-run
- **WHEN** a test invokes `devops pr create --title "feat(cli): example" --draft --dry-run`
- **THEN** it exits 0 and plans `gh pr create --draft ...`
