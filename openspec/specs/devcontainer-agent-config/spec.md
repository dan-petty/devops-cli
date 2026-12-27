# devcontainer-agent-config Specification

## Purpose
The MCP configuration file that each supported coding agent reads in a scaffolded repository, so the `devops-cli` server is available to Kilo Code as it is to the other agents.

## Requirements

### Requirement: The devcontainer scaffold writes a Kilo Code MCP configuration
`devops devcontainer init` SHALL write `kilo.jsonc` at the repository root. The file SHALL declare the server under `mcp` with `type` `local`, the command as one array and the variables as `environment`. The server SHALL start with the same command and variables as the server of `.mcp.json`.

#### Scenario: The scaffold runs in an empty directory
- **WHEN** a test runs `devops devcontainer init` in an empty directory with the name `test-project`
- **THEN** `kilo.jsonc` exists at the root
- **AND** its `mcp` object holds the one key `test-project`

#### Scenario: The Kilo server differs from the Claude server
- **WHEN** a test renders the Kilo and the Claude templates for one project name
- **THEN** the `command` array of the Kilo server is the `command` followed by the `args` of the Claude server
- **AND** its `environment` equals the `env` of the Claude server

### Requirement: The post-start sync writes a missing Kilo Code configuration
`devops devcontainer post-start` SHALL write `kilo.jsonc` in a workspace that has a `pyproject.toml` and no `kilo.jsonc`. It SHALL leave an existing file unchanged.

#### Scenario: A workspace has no Kilo configuration
- **WHEN** a test runs `devops devcontainer post-start` for a workspace with a `pyproject.toml` and no `kilo.jsonc`
- **THEN** `kilo.jsonc` exists in the workspace

### Requirement: The devcontainer scaffold writes Claude Code settings and Antigravity customizations
`devops devcontainer init` SHALL write `.claude/settings.json` with the project command allowlist, the deny rules for `--no-verify` on a push or a commit and for a bare `gh` command, and the environment variables `DO_NOT_TRACK`, `OPENSPEC_TELEMETRY`, `OPENSPEC_NO_UPDATE_CHECK` and `UV_MALWARE_CHECK`, and SHALL write `customizations.antigravity` in `.devcontainer/devcontainer.json` matching `customizations.vscode`.

#### Scenario: The scaffold runs in an empty directory
- **WHEN** a test runs `devops devcontainer init` in an empty directory
- **THEN** `.claude/settings.json` exists with `permissions.allow`, `permissions.deny`, and `env`
- **AND** `.devcontainer/devcontainer.json` defines `customizations.antigravity` matching `customizations.vscode`

#### Scenario: The environment matches the template
- **WHEN** the scaffold writes `.claude/settings.json`
- **THEN** its `env` holds `DO_NOT_TRACK`, `OPENSPEC_TELEMETRY`, `OPENSPEC_NO_UPDATE_CHECK` and `UV_MALWARE_CHECK`

#### Scenario: The deny rules match the template
- **WHEN** the scaffold writes `.claude/settings.json`
- **THEN** its `permissions.deny` refuses `--no-verify` on a push or a commit and a bare `gh` command

### Requirement: Project skills stay synchronized across all three agent skill roots
Every skill directory in `.agents/skills/`, `.claude/skills/`, and `.kilocode/skills/` (`ask-jev`, `devops-openspec-new`, `devops-pr-ci`, `devops-review`, `devops-roadmap`, and `new-scaffold`) SHALL exist in all three roots with identical `SKILL.md` content.

#### Scenario: The skill roots are compared
- **WHEN** the invariant test inspects `.agents/skills`, `.claude/skills`, and `.kilocode/skills`
- **THEN** all three directories contain the same six skill folders and identical `SKILL.md` files

### Requirement: Claude Code sessions run uv with no environment warning and no bytecode line
The `env` of `.claude/settings.json` and of its template SHALL set `VIRTUAL_ENV` to an empty value and `UV_COMPILE_BYTECODE` to `0`. Then `uv run` in a git worktree uses the `.venv` of the worktree and writes no `VIRTUAL_ENV` warning and no `Bytecode compiled` line.

#### Scenario: The scaffold writes the Claude settings
- **WHEN** `devops devcontainer init` writes `.claude/settings.json`
- **THEN** its `env` holds `VIRTUAL_ENV` with the empty value and `UV_COMPILE_BYTECODE` with the value `0`

#### Scenario: A Claude Code session runs uv in a worktree
- **WHEN** the session starts with `VIRTUAL_ENV` set to the main `.venv` and runs `uv run python` in a git worktree
- **THEN** uv writes no `VIRTUAL_ENV` warning and no `Bytecode compiled` line, and `sys.prefix` names the `.venv` of the worktree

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

### Requirement: The Claude Code settings allow the standard project commands
The `permissions.allow` list of `.claude/settings.json` and of its template SHALL allow `make`, `kubectl`, the Ansible commands, `uv sync`, `uv lock`, the git reads and the local git writes `worktree`, `add`, `commit` and `rebase`. It SHALL NOT allow `git push`, `git reset`, `git checkout`, `git switch` or `git stash`. The `permissions.deny` list SHALL refuse `--no-verify` at any argument position for `git push` and `git commit`, and keep bare `gh` refused.

#### Scenario: The scaffold writes the Claude settings
- **WHEN** a test runs `devops devcontainer init` in an empty directory
- **THEN** the `permissions.allow` list of `.claude/settings.json` is `Bash(uv run devops *)`, `Bash(uv run pytest *)`, `Bash(uv sync*)`, `Bash(uv lock*)`, `Bash(openspec *)`, `Bash(tuicr *)`, `Bash(make *)`, `Bash(kubectl *)`, `Bash(ansible *)`, `Bash(ansible-playbook *)`, `Bash(ansible-inventory *)`, `Bash(ansible-lint *)`, `Bash(git status*)`, `Bash(git diff*)`, `Bash(git log*)`, `Bash(git branch*)`, `Bash(git fetch*)`, `Bash(git show*)`, `Bash(git rev-parse*)`, `Bash(git merge-base*)`, `Bash(git worktree *)`, `Bash(git add *)`, `Bash(git commit *)` and `Bash(git rebase *)`
- **AND** the `permissions.deny` list is `Bash(git push *--no-verify*)`, `Bash(git commit *--no-verify*)` and `Bash(gh *)`

### Requirement: The deny rules refuse the no-verify forms
The deny list of `.claude/settings.json` and of its template MUST refuse `git push --no-verify ...` and `git commit --no-verify ...`, and MUST add no new kind of rule.

#### Scenario: A no-verify push and a no-verify commit each match one rule
- **WHEN** `uv run pytest tests/commands/test_devcontainer.py` runs, and the deny list holds `Bash(git push *--no-verify*)` and `Bash(git commit *--no-verify*)`
- **THEN** the test passes, and it asserts one match for `git push --no-verify origin main` and one match for `git commit --no-verify -m x`

### Requirement: The scaffolded devcontainer sets no Ollama cluster endpoint
`devops devcontainer init` SHALL write the extension `Ollama.ollama` in `customizations.vscode` and in `customizations.antigravity` of `.devcontainer/devcontainer.json`, and SHALL write neither `ollama.endpoint` nor `ollama.model` in either block.

#### Scenario: The template holds no Ollama endpoint
- **WHEN** a person runs `! grep -nE '"ollama\.(endpoint|model)"' src/devops_cli/templates/devcontainer.json.j2` in the repository root
- **THEN** the command exits 0 and prints no matching line
- **AND** `grep -c '"Ollama.ollama"' src/devops_cli/templates/devcontainer.json.j2` prints `2`

#### Scenario: The scaffolded manifest holds the extension and no endpoint
- **WHEN** a person runs `uv run devops devcontainer init <dir> --name demo` for an empty directory
- **THEN** `.devcontainer/devcontainer.json` of that directory holds `Ollama.ollama` in `customizations.vscode` and in `customizations.antigravity`
- **AND** neither block holds `ollama.endpoint` or `ollama.model`

### Requirement: A start of a clone changes no tracked file
`devops devcontainer post-start` SHALL write `.agents/mcp_config.json` with the path of the clone in which it runs. This file SHALL be ignored by Git, so a start in a clone at any path leaves `git status` empty.

#### Scenario: A start in a clone at another path
- **WHEN** a test copies the tracked agent files of the repository to another path, commits them there and runs `devops devcontainer post-start`
- **THEN** `git status --short` prints no line
- **AND** `cwd` of the server in `.agents/mcp_config.json` is the path of that clone

### Requirement: A start gives a repos workspace its Claude Code files
A repos workspace is a folder with no `pyproject.toml` that holds the folder `repos.base_dir`. `devops devcontainer post-start` SHALL write a missing `.claude/settings.json` from the template of a project and a missing `.mcp.json` in a repos workspace. The server of that `.mcp.json` SHALL start the `devops` on `PATH`. The command SHALL leave each existing file unchanged, and SHALL write no agent file in a folder that has neither `pyproject.toml` nor `repos.base_dir`.

#### Scenario: Two starts of a repos workspace
- **WHEN** a test runs `devops devcontainer post-start` two times for a folder with `repos/` and no `pyproject.toml`
- **THEN** the first run writes `.claude/settings.json` and `.mcp.json`
- **AND** the second run changes no file

#### Scenario: The server of a repos workspace
- **WHEN** a test reads the `.mcp.json` that the start wrote
- **THEN** its one server has the command `devops` and the arguments `mcp serve --transport stdio`

#### Scenario: A folder with no clones
- **WHEN** a test runs `devops devcontainer post-start` for a folder with no `pyproject.toml` and no `repos/`
- **THEN** the folder has no `.mcp.json` and no `.claude`

### Requirement: A folder that holds clones gets links to the skills of devops-cli
In a folder that holds `repos.base_dir`, also one with a `pyproject.toml`, `devops devcontainer post-start` SHALL make a relative link in `.claude/skills/` for each skill of `CONST_WORKSPACE_SKILLS`. The links SHALL name the clone under `repos.base_dir` whose origin is `dan-petty/devops-cli` or the repository `devops-cli` of `github.default_org`. A folder with no such clone SHALL get no link.

#### Scenario: A workspace with a clone of devops-cli
- **WHEN** a test runs the start with a clone of `dan-petty/devops-cli` under `repos/`
- **THEN** each skill of the table resolves to its `SKILL.md`, and `new-scaffold` has no link

#### Scenario: A clone of another owner
- **WHEN** the only clone with the name `devops-cli` has the origin `someone/devops-cli`
- **THEN** the workspace gets no link

### Requirement: A start repairs a broken skill link and keeps each other skill
`devops devcontainer post-start` SHALL replace a skill link that resolves to nothing. It SHALL leave a skill folder and a link that resolves unchanged.

#### Scenario: A clone that moved
- **WHEN** a skill link names the old folder of the clone
- **THEN** the next start replaces it with a link that resolves

#### Scenario: A Python project with a clone of devops-cli
- **WHEN** a folder with a `pyproject.toml` holds the clone, a broken skill link, a skill folder of its own and a link that resolves
- **THEN** the start replaces the broken link and makes the missing ones
- **AND** the skill folder and the link that resolves are unchanged, and the MCP server starts with `uv run`

### Requirement: A git checkout gets no skill link
`devops devcontainer post-start` SHALL make and replace no skill link in a folder of a git checkout, because git does not track the clone that the link names.

#### Scenario: A git checkout with a clone of devops-cli
- **WHEN** a folder in a git checkout holds the clone under `repos/`, which git ignores
- **THEN** the start makes no link, and `git status --short` prints no line

### Requirement: Init adds the agent files to a folder that has a manifest
`devops devcontainer init --agent-files` SHALL write the missing agent files, instructions and skill links of the folder, exit 0 and leave `.devcontainer/devcontainer.json` unchanged. In a dry run it SHALL write no file.

#### Scenario: A folder with a manifest
- **WHEN** a test runs `devops devcontainer init --agent-files` in a repos workspace that has a `devcontainer.json`
- **THEN** the command exits 0, `.claude/settings.json` and `.mcp.json` exist, and the text of `devcontainer.json` is the same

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
