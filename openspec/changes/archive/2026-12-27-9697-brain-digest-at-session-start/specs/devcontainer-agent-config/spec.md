## ADDED Requirements

### Requirement: The project files hold the brain digest hooks
`devops devcontainer init` and a container start SHALL give a project the file `.agents/hooks.json` with one SessionStart hook with a limit of 5 seconds, and a `.claude/settings.json` whose second SessionStart group prints the brain digest with a limit of 3 seconds. The files SHALL hold no host name and no credential, and SHALL be the ones of this repository. A file that is there SHALL stay as it is.

#### Scenario: New project
- **WHEN** `devops devcontainer init --agent-files` runs in a project
- **THEN** `.agents/hooks.json` and the hooks of `.claude/settings.json` are those of this repository

### Requirement: The machine copy of the MCP file is no new file in git
A container start SHALL write `.agents/mcp_config.json`, which holds paths of the machine, only where git ignores it, where the project is in no git repository, or where the copy is there already.

#### Scenario: Project with no ignore rule
- **WHEN** a container starts in a project with a committed `.agents/hooks.json` and no ignore rule for the copy
- **THEN** `git status` stays empty and the copy does not exist

#### Scenario: Ignored copy
- **WHEN** the `.gitignore` of the project names `mcp_config.json`
- **THEN** the start writes the copy

## MODIFIED Requirements

### Requirement: Remote agent sessions install the git hooks
The first SessionStart hook of `.claude/settings.json` and its template SHALL run `uv run pre-commit install` in the project directory when `CLAUDE_CODE_REMOTE` is `true` and `uv` and `.pre-commit-config.yaml` exist. Else it SHALL exit 0 and install no hook. The Copilot setup steps SHALL install the hooks.

#### Scenario: The scaffold writes the Claude settings
- **WHEN** `devops devcontainer init` writes `.claude/settings.json`
- **THEN** `hooks.SessionStart` holds two groups with one `command` hook each: the git hooks with the matcher `startup|resume`, and the brain digest with the matcher `startup|resume|clear|compact`

#### Scenario: A cloud session starts
- **WHEN** the hook command runs in a clone with `CLAUDE_CODE_REMOTE` set to `true`
- **THEN** `.git/hooks/pre-commit` and `.git/hooks/pre-push` exist, and the exit code is 0

#### Scenario: A local session starts
- **WHEN** the hook command runs in a clone with no `CLAUDE_CODE_REMOTE`
- **THEN** the clone has no installed hook, and the exit code is 0
