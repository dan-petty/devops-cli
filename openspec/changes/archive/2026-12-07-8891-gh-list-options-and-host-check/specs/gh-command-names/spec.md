## ADDED Requirements

### Requirement: gh issue list passes gh filter options unchanged
`devops gh issue list` SHALL declare `-A/--author`, `-a/--assignee`, `--mention`, `--app`, `--type`, repeatable `-l/--label`, `-m/--milestone`, `-S/--search`, `-s/--state`, `--json`, `-q/--jq`, `-t/--template`, `-L/--limit`, and `-R/--repo`, SHALL pass them unchanged to `gh issue list`, and SHALL be registered in `REGISTRY` and MCP allowlists with `limit` capped at `DEFAULT_GH_REST_PER_PAGE`.

#### Scenario: gh issue list forwards multiple filters and labels under dry-run
- **WHEN** `devops gh issue list -A octocat -a octocat --mention octocat --type Bug -l bug -l docs --dry-run` runs
- **THEN** it exits 0 and prints a `gh issue list` plan containing each option and both `-l` values

### Requirement: gh and pr commands refuse non-github.com hosts in -R/--repo
Every `-R/--repo` option across the `devops gh` and `devops pr` command trees SHALL validate `OWNER/REPO` syntax (one slash, no scheme, no host) and SHALL exit 2 before sending a request when given a host or URL such as `evil.example.com/o/r` or `https://evil.example.com/o/r`. MCP tool calls carrying an invalid `repo` value SHALL raise `ValidationError` before dispatching a subprocess.

#### Scenario: Invalid repo values exit 2 before requests
- **WHEN** tests run `devops gh run list -R evil.example.com/o/r`, `devops gh run list -R https://evil.example.com/o/r`, `devops gh pr list -R evil.example.com/o/r`, `devops gh issue view 1 -R evil.example.com/o/r`, and `devops pr view 1 -R evil.example.com/o/r`
- **THEN** each exits 2 and runs zero external commands

#### Scenario: MCP tool rejects host-qualified repo
- **WHEN** a caller invokes `gh_run_list` with `repo="evil.example.com/o/r"`
- **THEN** it raises a tool error before starting a subprocess

### Requirement: Usage hints guide removed pr list, pr diff, pr checks, and issue list options
`src/devops_cli/core/usage_hints.yaml` SHALL define hints on `gh pr list` / `pr list` (`-n` to `-L`, `--format` to `--json`), `gh issue list` (`--format` to `--json`), `gh pr diff` / `pr diff` (`--allow-escape-sequences` refused), and `gh pr checks` / `pr checks` (`--watch`, `--fail-fast`, `-i`, `--interval` pointing to `devops pr monitor <number>`).

#### Scenario: PR checks watch hint substitutes PR number
- **WHEN** a user invokes `devops gh pr checks 1 --watch`
- **THEN** the error hint names `devops pr monitor 1`
