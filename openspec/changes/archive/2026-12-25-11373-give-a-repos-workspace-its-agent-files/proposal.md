# Proposal: #11373

## Why

A workspace folder that holds clones under `repos/` got no Claude Code setup (#11373). `devops devcontainer post-start` wrote the agent files only in a folder with a `pyproject.toml`. `devops devcontainer init` stopped when the folder had a `devcontainer.json`, and `--force` replaced that file too. An agent session in the workspace then had no project skill, no plugin and no `devops-cli` MCP server, until a person wrote the files.

## What Changes

- `post-start` and `post-create` find a repos workspace: a folder with no `pyproject.toml` that holds `repos.base_dir`. They write a missing `.claude/settings.json` from the present template and a missing `.mcp.json`, which starts the `devops` on `PATH`.
- They link the 11 skills that apply to more than one repository from the clone of devops-cli to `.claude/skills/`. They replace a link that resolves to nothing. This depends on the clones only, so a folder with a `pyproject.toml` gets the links also. A git checkout gets none.
- `devops devcontainer init --agent-files` writes only the missing agent files. It leaves `devcontainer.json` unchanged.
- `init` and `post-start` write the agent files with one function. So `init` in a repos workspace also gives the server that starts there, and writes neither `.vscode/mcp.json` nor `kilo.jsonc`, whose servers need a Python project.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `devcontainer-agent-config`: the agent files of a repos workspace, the skill links of a folder that holds clones and the option `--agent-files`.

## Impact

- Source: the new module `src/devops_cli/devcontainer/agent_files.py`, the template `claude_workspace_mcp.json.j2` and `src/devops_cli/commands/devcontainer.py`, which loses its two copies of the scaffold.
- A project folder gets the same files as before.

## Feasibility

**Premise verdict:** holds

- On `origin/main` `d5f4360cf`, `devops devcontainer post-start` in a folder with `repos/` and no `pyproject.toml` writes neither `.mcp.json` nor `.claude/`.
- In a test workspace with its own home folder, `post-start` wrote the 2 files and 11 links, and a second run changed nothing. The server of its `.mcp.json`, with the `devops` of the published image on `PATH`, answered `tools/list` with 36 tools.

## Existing Tool Considered

Claude Code reads the project settings of the folder where a session starts, and `~/.claude` applies to each folder. Settings in `~/.claude` would load the plugins and the skills in unrelated folders also. The scaffold and its templates exist, so the cost is one rule, one table of skills and their tests: about 80 lines of source.
