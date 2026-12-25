## ADDED Requirements

### Requirement: The work tree of the server is the nearest checkout or project
The work tree that confines a path of an MCP tool SHALL be the nearest folder, from the working directory of the server process upward, that holds `.git` or `pyproject.toml`. A clone under the `repos/` folder of a workspace, a linked worktree of such a clone, and a submodule SHALL each be their own work tree. With no such folder, the working directory SHALL be the work tree.

#### Scenario: A relative path in a clone of a workspace
- **WHEN** the server runs in a clone under `repos/` of a workspace, both hold a `pyproject.toml`, and a caller gives `pyproject.toml` to `target_path` of `ai_read`
- **THEN** the command gets the absolute path of the `pyproject.toml` of the clone

#### Scenario: A path of the workspace around a worktree
- **WHEN** the server runs in a linked worktree of the clone, and a caller gives the absolute path of a file of the workspace or of the clone
- **THEN** the tool raises a validation error that names the option, and no command starts

#### Scenario: A server in a workspace folder without git
- **WHEN** the server runs in a workspace folder that holds a `pyproject.toml` and no `.git`
- **THEN** a relative path resolves under the workspace folder

#### Scenario: A project without git below a Git repository
- **WHEN** the server runs in a folder that holds a `pyproject.toml` and no `.git`, below a home folder that is a Git repository, and a caller gives the absolute path of a file of the home folder
- **THEN** the tool raises a validation error that names the option, and no command starts
