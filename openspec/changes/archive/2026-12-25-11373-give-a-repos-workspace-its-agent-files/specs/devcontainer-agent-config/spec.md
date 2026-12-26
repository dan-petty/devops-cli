## ADDED Requirements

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
