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

### Requirement: A repos workspace gets links to the skills of devops-cli
`devops devcontainer post-start` SHALL link each skill of `CONST_WORKSPACE_SKILLS` in `.claude/skills/` of a repos workspace to the clone under `repos.base_dir` whose origin is `dan-petty/devops-cli` or the repository `devops-cli` of `github.default_org`. Each link SHALL be relative. The command SHALL replace a link that resolves to nothing, and SHALL leave each other file unchanged. A workspace with no such clone SHALL get no link.

#### Scenario: A workspace with a clone of devops-cli
- **WHEN** a test runs the start with a clone of `dan-petty/devops-cli` under `repos/`
- **THEN** each skill of the table resolves to its `SKILL.md`, and `new-scaffold` has no link

#### Scenario: A clone of another owner
- **WHEN** the only clone with the name `devops-cli` has the origin `someone/devops-cli`
- **THEN** the workspace gets no link

#### Scenario: A clone that moved
- **WHEN** a skill link names the old folder of the clone
- **THEN** the next start replaces it with a link that resolves

### Requirement: Init adds the agent files to a folder that has a manifest
`devops devcontainer init --agent-files` SHALL write the missing agent files, instructions and skill links of the folder, exit 0 and leave `.devcontainer/devcontainer.json` unchanged. In a dry run it SHALL write no file.

#### Scenario: A folder with a manifest
- **WHEN** a test runs `devops devcontainer init --agent-files` in a repos workspace that has a `devcontainer.json`
- **THEN** the command exits 0, `.claude/settings.json` and `.mcp.json` exist, and the text of `devcontainer.json` is the same
