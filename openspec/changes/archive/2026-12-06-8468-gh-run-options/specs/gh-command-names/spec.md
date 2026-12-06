## ADDED Requirements

### Requirement: gh run list passes gh options unchanged
`devops gh run list` SHALL declare `-L/--limit`, `-b/--branch`, `-w/--workflow`, `-s/--status`, `--json`, `-q/--jq`, and `-R/--repo` with no `-n` or `-f/--format` option, SHALL forward only caller-supplied options to `gh run list`, and SHALL print `gh` output and exit code verbatim.

#### Scenario: Dry run prints gh run list argv
- **WHEN** `devops gh run list -L 5 -w ci.yml -s failure --json databaseId,status --jq .[0].status --dry-run` runs
- **THEN** it exits 0, prints the planned `gh run list` argv with all flags, and makes no process call

#### Scenario: Live output and exit code pass through
- **WHEN** `devops gh run list -L 5` runs and `gh` returns `[]` with exit code 3
- **THEN** the command prints `[]` and exits 3, while `-n` and `-f` exit 2

### Requirement: gh run view passes gh options unchanged
`devops gh run view <run_id>` SHALL declare `--log`, `--log-failed`, `-j/--job`, `--json`, `-q/--jq`, `-a/--attempt`, `--exit-status`, and `-R/--repo` and pass them through to `gh run view` with `DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS`.

#### Scenario: Dry run and JSON query on run view
- **WHEN** `devops gh run view 1 --json status --attempt 2 --exit-status --dry-run` runs
- **THEN** it exits 0 and prints the planned `gh run view 1 --json status --attempt 2 --exit-status` argv

### Requirement: gh run download passes gh options unchanged
`devops gh run download [<run_id>]` SHALL declare `-n/--name`, `-p/--pattern`, `-D/--dir`, and `-R/--repo` and pass them through to `gh run download` with `--dry-run` support.

#### Scenario: Dry run prints gh run download argv
- **WHEN** `devops gh run download 1 -n artifact -p *.log -D out --dry-run` runs
- **THEN** it exits 0 and prints the planned `gh run download 1 --name artifact --pattern *.log --dir out` argv

### Requirement: Usage hints guide removed run list options
`src/devops_cli/core/usage_hints.yaml` SHALL define hints on `gh run list` mapping `-n` to `-L` and `--format` to `--json`.

#### Scenario: Hint lookup returns replacement flags
- **WHEN** tests read hints for `("gh run list", "-n")` and `("gh run list", "--format")`
- **THEN** the hints name `-L` and `--json`
